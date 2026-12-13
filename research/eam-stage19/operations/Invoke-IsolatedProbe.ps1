# Test kit only. Never run against the live archive root or a live ledger.
[CmdletBinding(DefaultParameterSetName='Verify')]
param(
  [Parameter(Mandatory=$true)][string]$ApprovedTestFolder,
  [Parameter(Mandatory=$true,ParameterSetName='Save')][switch]$Save,
  [Parameter(Mandatory=$true,ParameterSetName='Verify')][switch]$Verify
)
$ErrorActionPreference = 'Stop'
$folder = Get-Item -LiteralPath $ApprovedTestFolder
if (-not $folder.PSIsContainer -or $folder.Name -notmatch '^EAM-19-Test-[a-zA-Z0-9_-]+$') { throw 'Use a separately approved EAM-19-Test-<ID> folder; roots are rejected.' }
$check = $folder
while ($null -ne $check) {
  if ($check.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Reparse path rejected.' }
  $check = $check.Parent
}
if ($folder.FullName.StartsWith('\\') -or $folder.PSDrive.Provider.Name -ne 'FileSystem') { throw 'Use a local approved test folder, not a network path.' }
$source = Join-Path $PSScriptRoot 'EAM-19-SYNTHETIC.zip'
$name = 'EAM-19-SYNTHETIC.zip'
$target = Join-Path $folder.FullName $name
$expected = (Get-Content -LiteralPath (Join-Path $PSScriptRoot 'probe-checksum.txt') -Raw).Trim().ToLowerInvariant()
$ref = [IO.File]::ReadAllBytes($source)
if ((Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expected -or $ref.Length -gt 4096) { throw 'Fixture identity/size check failed.' }
if ($Save) {
  $f = [IO.File]::Open($target, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::None)
  try { $f.Write($ref, 0, $ref.Length); $f.Flush($true) } finally { $f.Dispose() }
}
$targetItem = Get-Item -LiteralPath $target
if ($targetItem.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Target alias rejected.' }
if ($targetItem.Length -ne $ref.Length) { throw 'Unexpected probe length.' }
$got = [IO.File]::ReadAllBytes($target)
if ($got.Length -ne $ref.Length) { throw 'Length mismatch.' }
for($i=0;$i -lt $ref.Length;$i++) { if($ref[$i] -ne $got[$i]) { throw "Byte mismatch at offset $i" } }
if ((Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expected) { throw 'Hash mismatch.' }
[pscustomobject]@{ synthetic=$true; utc=[DateTimeOffset]::UtcNow.ToString('o'); mode=$PSCmdlet.ParameterSetName; name=$name; size=$got.Length; sha256=$expected; bytes='PASS'; zip='identical to validated fixture'; sessionOrReboot='record independently'; permissionOrRetention='not certified' } | ConvertTo-Json
