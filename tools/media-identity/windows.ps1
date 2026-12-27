param([Parameter(Mandatory)][int]$DiskNumber)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)

function Probe([scriptblock]$Query) {
    try { @{ values = @(& $Query); reason = $null } }
    catch {
        $reason = switch ($_.CategoryInfo.Category.ToString()) {
            'PermissionDenied' { 'ACCESS_DENIED' }
            'ObjectNotFound' { 'NOT_FOUND' }
            default { 'QUERY_FAILED' }
        }
        @{ values = @(); reason = $reason }
    }
}

function Read-Disk {
    Get-Disk -Number $DiskNumber | Select-Object Number,FriendlyName,Manufacturer,Model,
        SerialNumber,UniqueId,UniqueIdFormat,Guid,Signature,Size,NumberOfPartitions,
        @{n='Bus';e={$_.BusType.ToString()}},@{n='Style';e={$_.PartitionStyle.ToString()}}
}

$disk = Probe { Read-Disk }
$parts = Probe { Get-Partition -DiskNumber $DiskNumber | Sort-Object Offset | ForEach-Object {
    $part = $_
    $volume = Probe { Get-Volume -Partition $part | Select-Object UniqueId,FileSystem }
    $fs = Probe {
        if ($part.DriveLetter -match '^[A-Z]$') {
            Get-CimInstance Win32_LogicalDisk -Filter "DeviceID='$($part.DriveLetter):'" |
                Select-Object VolumeSerialNumber,FileSystem
        }
    }
    @{ number = $part.PartitionNumber; offset = $part.Offset; size = $part.Size
       guid = $part.Guid; volume = $volume; filesystem = $fs }
} }
$cim = Probe {
    Get-CimInstance Win32_DiskDrive -Filter "Index=$DiskNumber" |
        Select-Object Model,Manufacturer,SerialNumber,Size,InterfaceType,PNPDeviceID
}
$path = Probe {
    if ($cim.values.Count -eq 1 -and $cim.values[0].PNPDeviceID) {
        # Follow parent links to the USB device. Do not derive a serial from an instance ID.
        $current = $cim.values[0].PNPDeviceID
        for ($i=0; $i -lt 12 -and $current; $i++) {
            if ($current -match '^USB\\VID_[0-9A-F]{4}&PID_[0-9A-F]{4}\\') {
                (Get-PnpDeviceProperty -InstanceId $current -KeyName DEVPKEY_Device_LocationPaths).Data |
                    Sort-Object -Unique
                break
            }
            $current = (Get-PnpDeviceProperty -InstanceId $current -KeyName DEVPKEY_Device_Parent).Data
        }
    }
}

# A changed or absent disk invalidates this multi-query acquisition.
$final = Probe { Read-Disk }
$stable = $disk.values.Count -eq 1 -and $final.values.Count -eq 1 -and
    (($disk.values[0] | ConvertTo-Json -Compress) -ceq ($final.values[0] | ConvertTo-Json -Compress))
$partitionStable = $false
if ($stable -and !$parts.reason) {
    $partFinal = Probe { Get-Partition -DiskNumber $DiskNumber | Sort-Object Offset |
        ForEach-Object { "$($_.PartitionNumber)|$($_.Offset)|$($_.Size)|$($_.Guid)" } }
    $partFirst = @($parts.values | ForEach-Object { "$($_.number)|$($_.offset)|$($_.size)|$($_.guid)" })
    $partitionStable = !$partFinal.reason -and $partFirst.Count -eq $disk.values[0].NumberOfPartitions -and
        ($partFirst -join ';') -ceq ($partFinal.values -join ';')
}

$legacy = $null
$legacyReason = 'SINGLE_PARTITION_REQUIRED'
if ($partitionStable -and $parts.values.Count -eq 1) {
    $d = $disk.values[0]
    $p = $parts.values[0]
    if ($p.volume.values.Count -eq 1 -and ![string]::IsNullOrWhiteSpace($d.FriendlyName) -and
        ![string]::IsNullOrWhiteSpace($d.Bus) -and ![string]::IsNullOrWhiteSpace($d.SerialNumber) -and
        ![string]::IsNullOrWhiteSpace($d.UniqueId) -and ![string]::IsNullOrWhiteSpace($p.volume.values[0].UniqueId) -and
        $null -ne $p.offset -and $p.size -gt 0) {
        $inputs = @($d.FriendlyName,$d.Bus,$d.SerialNumber.Trim(),$d.UniqueId.Trim(),
            $p.volume.values[0].UniqueId.ToUpperInvariant(),$p.offset,$p.size)
        if (@($inputs | Where-Object { [string]$_ -like '*|*' }).Count -eq 0) {
            $hasher = [Security.Cryptography.SHA256]::Create()
            try { $legacy = [BitConverter]::ToString($hasher.ComputeHash(
                [Text.Encoding]::UTF8.GetBytes(($inputs -join '|')))).Replace('-','').ToLowerInvariant() }
            finally { $hasher.Dispose() }
            $legacyReason = $null
        } else { $legacyReason = 'AMBIGUOUS_LEGACY_DELIMITER' }
    } else { $legacyReason = 'LEGACY_INPUT_MISSING' }
}
$admin = $null
try {
    $principal = [Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
    $admin = $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
} catch { }
@{ disk=$disk; parts=$parts; cim=$cim; path=$path; stable=$stable; partition_stable=$partitionStable;
   legacy=$legacy; legacy_reason=$legacyReason; ps=$PSVersionTable.PSVersion.ToString(); admin=$admin } |
    ConvertTo-Json -Depth 12 -Compress
