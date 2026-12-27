"""Read-only adapters. Command output can contain private identifiers."""

import json
import os
import platform
import re
import subprocess
import uuid
from pathlib import Path

WINDOWS = "windows-storage/1"
LINUX = "linux-udev/1"


class AcquisitionError(Exception):
    pass


def run(argv):
    try:
        proc = subprocess.run(argv, capture_output=True, timeout=30, check=False)
    except FileNotFoundError:
        raise AcquisitionError("TOOL_NOT_FOUND") from None
    except PermissionError:
        raise AcquisitionError("ACCESS_DENIED") from None
    except subprocess.TimeoutExpired:
        raise AcquisitionError("TOOL_TIMEOUT") from None
    except OSError:
        raise AcquisitionError("TOOL_START_FAILED") from None
    if proc.returncode:
        raise AcquisitionError("TOOL_EXIT_NONZERO")
    try:
        return proc.stdout.decode("utf-8-sig", errors="strict")
    except UnicodeError:
        raise AcquisitionError("TOOL_OUTPUT_INVALID") from None


def read_json(argv):
    try:
        data = json.loads(run(argv))
    except (ValueError, RecursionError):
        raise AcquisitionError("TOOL_OUTPUT_INVALID") from None
    if not isinstance(data, dict):
        raise AcquisitionError("TOOL_OUTPUT_INVALID")
    return data


def observation(value, source, namespace, reason="NOT_REPORTED", norm=None):
    # Serial/opaque IDs are never case folded. Keep their source text in the private ticket.
    raw = value
    if isinstance(value, str):
        value = value.strip()
        if value == "":
            value = None
    if value is not None and norm:
        try:
            value = norm(value)
        except (ValueError, TypeError, AttributeError, OverflowError):
            value = None
            reason = "INVALID_VALUE"
    return {"source": source, "namespace": namespace, "value": value,
            "raw": raw, "reason": reason if value is None else None}


def number(value):
    if type(value) is int and 0 <= value <= (2**64 - 1):
        return value
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,20}", value):
        return number(int(value))
    raise ValueError("invalid bytes")


def guid(value):
    parsed = uuid.UUID(value)
    if not parsed.int:
        raise ValueError("zero GUID")
    return str(parsed)


def mbr_signature(value):
    if type(value) is int and 0 <= value <= 0xFFFFFFFF:
        return f"{value:08x}"
    if isinstance(value, str) and re.fullmatch(r"(?:0[xX])?[0-9a-fA-F]{8}", value):
        return value[-8:].lower()
    raise ValueError("invalid MBR signature")


def fs_id(value, filesystem):
    if filesystem in {"exfat", "fat"}:
        if re.fullmatch(r"[0-9a-fA-F]{4}-?[0-9a-fA-F]{4}", value):
            return value.replace("-", "").lower()
        raise ValueError("invalid FAT/exFAT identifier")
    if filesystem == "ntfs":
        if re.fullmatch(r"[0-9a-fA-F]{16}", value):
            return value.lower()
        raise ValueError("invalid NTFS identifier")
    return guid(value)


def win_fs_id(value, filesystem):
    # Win32_LogicalDisk exposes a DWORD, which is not the full NTFS volume serial.
    return fs_id(value, filesystem) if filesystem in {"exfat", "fat"} else value.upper()


def filesystem_type(value):
    name = value.lower()
    if name in {"unknown", "?"}:
        return None
    return "fat" if name in {"vfat", "fat", "fat12", "fat16", "fat32"} else name


def table_style(value):
    return {"dos": "mbr"}.get(value.lower(), value.lower())


def key_at(data, *keys):
    for key in keys:
        data = data.get(key) if isinstance(data, dict) else None
    return data


def only(probe):
    values = probe["values"]
    return values[0] if len(values) == 1 else {}


def win_obs(value, source, namespace, probe, norm=None):
    reason = probe.get("reason") or ("AMBIGUOUS" if len(probe["values"]) > 1 else "NOT_REPORTED")
    return observation(value, source, namespace, reason, norm)


def windows_fields(data):
    disk = only(data["disk"])
    if not data["stable"]:
        raise AcquisitionError(data["disk"]["reason"] or "TARGET_ABSENT_OR_CHANGED")
    if not data["partition_stable"]:
        raise AcquisitionError(data["parts"]["reason"] or "TARGET_LAYOUT_CHANGED_OR_INCOMPLETE")
    cim = only(data["cim"])
    style = table_style(disk["Style"])
    path = data["path"]
    fields = {
        "physical.model": observation(disk["FriendlyName"], "Get-Disk.FriendlyName", "win.friendly"),
        "physical.model_secondary": win_obs(cim.get("Model"), "Win32_DiskDrive.Model", "win.cim-model", data["cim"]),
        "physical.vendor": observation(disk.get("Manufacturer"), "Get-Disk.Manufacturer", "win.vendor"),
        "physical.vendor_secondary": win_obs(cim.get("Manufacturer"), "Win32_DiskDrive.Manufacturer", "win.cim-vendor", data["cim"]),
        "physical.os_serial": observation(disk["SerialNumber"], "Get-Disk.SerialNumber", "win.storage-serial"),
        "physical.os_serial_secondary": win_obs(cim.get("SerialNumber"), "Win32_DiskDrive.SerialNumber", "win.cim-serial", data["cim"]),
        "physical.capacity_bytes": observation(disk["Size"], "Get-Disk.Size", "bytes", norm=number),
        "physical.capacity_secondary_bytes": win_obs(cim.get("Size"), "Win32_DiskDrive.Size", "win.cim-size", data["cim"], number),
        "logical.table": observation(disk["Style"], "Get-Disk.PartitionStyle", "partition-table", norm=table_style),
        "logical.table_id": observation(disk.get("Guid") if style == "gpt" else disk.get("Signature") if style == "mbr" else None,
                                        "Get-Disk.Guid/Signature", f"disk.{style}", "NOT_APPLICABLE" if style == "raw" else "NOT_REPORTED",
                                        guid if style == "gpt" else mbr_signature),
        "logical.partition_count": observation(len(data["parts"]["values"]), "Get-Partition", "count", norm=number),
        "environment.bus": observation(disk["Bus"], "Get-Disk.BusType", "storage-transport", norm=str.lower),
        "environment.bus_secondary": win_obs(cim.get("InterfaceType"), "Win32_DiskDrive.InterfaceType", "win.cim-interface", data["cim"]),
        "environment.usb_path": observation(path["values"] or None, "PnP USB ancestor.LocationPaths", "win.location-path",
                                            path["reason"] or "NOT_REPORTED"),
        "environment.storage_id": observation(disk["UniqueId"], "Get-Disk.UniqueId",
                                              f"win.storage-id.{disk['UniqueIdFormat']}"),
        "environment.storage_id_format": observation(disk["UniqueIdFormat"], "Get-Disk.UniqueIdFormat", "win.storage-id-format"),
        "environment.disk_locator": observation(disk["Number"], "Get-Disk.Number", "win.disk-number", norm=number),
        "environment.pnp_instance": win_obs(cim.get("PNPDeviceID"), "Win32_DiskDrive.PNPDeviceID", "win.pnp-instance", data["cim"]),
    }
    for seq, part in enumerate(data["parts"]["values"], 1):
        base = f"logical.part.{seq}"
        vol, fs = only(part["volume"]), only(part["filesystem"])
        fs_kind = vol.get("FileSystem")
        kind = (filesystem_type(fs_kind) or "unknown") if fs_kind else "unknown"
        cross_fs_id = kind in {"fat", "exfat"} and fs.get("FileSystem") and filesystem_type(fs["FileSystem"]) == kind
        fields.update({
            f"{base}.offset_bytes": observation(part["offset"], "Get-Partition.Offset", "bytes", norm=number),
            f"{base}.size_bytes": observation(part["size"], "Get-Partition.Size", "bytes", norm=number),
            f"{base}.partition_id": observation(part["guid"] if style == "gpt" else None, "Get-Partition.Guid", f"partition.{style}",
                                                "NOT_APPLICABLE" if style != "gpt" else "NOT_REPORTED", guid),
            f"{base}.filesystem": win_obs(fs_kind, "Get-Volume.FileSystem", "filesystem-type", part["volume"], filesystem_type),
            f"{base}.filesystem_id": win_obs(fs.get("VolumeSerialNumber"), "Win32_LogicalDisk.VolumeSerialNumber",
                                             f"filesystem.{kind}" if cross_fs_id else "win.logicaldisk-serial", part["filesystem"],
                                             lambda v: win_fs_id(v, kind) if cross_fs_id else v.upper()),
            f"{base}.os_volume_id": win_obs(vol.get("UniqueId"), "Get-Volume.UniqueId", "win.volume-guid", part["volume"], str.upper),
        })
    return fields


def capture_windows(target):
    if not re.fullmatch(r"[0-9]{1,9}", target):
        raise AcquisitionError("INVALID_TARGET")
    script = Path(__file__).resolve().with_name("windows.ps1")
    environ = Path(os.environ.get("SystemRoot", r"C:\Windows"))
    shell = environ / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    data = read_json([str(shell), "-NoProfile", "-NonInteractive", "-File", str(script), "-DiskNumber", target])
    fields = windows_fields(data)
    return fields, {"adapter": WINDOWS, "subtool_version": data["ps"], "privileged": data["admin"]}, data["legacy"], data["legacy_reason"]


def linux_snapshot(target):
    node = Path(target).resolve(strict=True)
    if node.parent != Path("/dev") or not node.is_block_device():
        raise AcquisitionError("INVALID_TARGET")
    sysnode = (Path("/sys/class/block") / node.name).resolve(strict=True)
    if (sysnode / "partition").exists():
        raise AcquisitionError("WHOLE_DISK_REQUIRED")
    argv = ["lsblk", "--json", "--bytes", "--tree", "--paths", "--properties-by", "udev,none",
            "--output", "NAME,TYPE,MAJ:MIN,VENDOR,MODEL,SERIAL,WWN,TRAN,SIZE,START,PTTYPE,PTUUID,PARTUUID,FSTYPE,UUID", "--", str(node)]
    data = read_json(argv)["blockdevices"]
    if len(data) != 1 or data[0]["type"] != "disk" or data[0]["name"] != str(node):
        raise AcquisitionError("WHOLE_DISK_REQUIRED")
    if data[0]["maj:min"] != (sysnode / "dev").read_text(encoding="ascii").strip():
        raise AcquisitionError("TARGET_ABSENT_OR_CHANGED")
    usb = next((parent for parent in sysnode.parents if (parent / "idVendor").is_file() and (parent / "idProduct").is_file()), None)
    usb_serial = None
    usb_reason = "NOT_APPLICABLE" if usb is None else "NOT_REPORTED"
    if usb is not None:
        try:
            usb_serial = (usb / "serial").read_text(encoding="utf-8").rstrip("\n")
        except PermissionError:
            usb_reason = "ACCESS_DENIED"
        except FileNotFoundError:
            pass
    return data[0], str(usb) if usb else None, usb_serial, usb_reason, str(sysnode)


def linux_fields(disk, usb_path, usb_serial, usb_reason):
    style = table_style(disk.get("pttype") or "unknown")
    parts = [child for child in disk.get("children", []) if child["type"] == "part"]
    parts.sort(key=lambda part: number(part["start"]))
    def read(field, namespace, norm=None):
        return observation(disk.get(field), f"lsblk.{field.upper()}", namespace, norm=norm)

    fields = {
        "physical.model": read("model", "linux.model"),
        "physical.vendor": read("vendor", "linux.vendor"),
        "physical.os_serial": read("serial", "linux.udev-serial"),
        "physical.usb_serial": observation(usb_serial, "sysfs USB device.serial", "usb.descriptor-serial", usb_reason),
        "physical.wwn": read("wwn", "linux.wwn"),
        "physical.capacity_bytes": read("size", "bytes", number),
        "logical.table": read("pttype", "partition-table", table_style),
        "logical.table_id": read("ptuuid", f"disk.{style}", guid if style == "gpt" else mbr_signature),
        "logical.partition_count": observation(len(parts), "lsblk.TYPE=part", "count", norm=number),
        "environment.bus": read("tran", "storage-transport", str.lower),
        "environment.usb_path": observation(usb_path, "sysfs USB ancestor", "linux.usb-syspath", usb_reason),
        "environment.disk_locator": read("name", "linux.node"),
    }
    for seq, part in enumerate(parts, 1):
        base = f"logical.part.{seq}"
        kind = (filesystem_type(part["fstype"]) or "unknown") if part.get("fstype") else "unknown"
        fields.update({
            f"{base}.offset_bytes": observation(part["start"], "lsblk.START (512-byte sectors)", "bytes", norm=lambda v: number(number(v) * 512)),
            f"{base}.size_bytes": observation(part["size"], "lsblk.SIZE (--bytes)", "bytes", norm=number),
            f"{base}.partition_id": observation(part.get("partuuid"), "lsblk.PARTUUID", f"partition.{style}", norm=guid if style == "gpt" else str.lower),
            f"{base}.filesystem": observation(part.get("fstype"), "lsblk.FSTYPE (udev)", "filesystem-type", norm=filesystem_type),
            f"{base}.filesystem_id": observation(part.get("uuid") if kind != "unknown" else None,
                                                "lsblk.UUID (udev)", f"filesystem.{kind}",
                                                "FILESYSTEM_TYPE_UNAVAILABLE" if kind == "unknown" else "NOT_REPORTED",
                                                lambda v: fs_id(v, kind)),
        })
    return fields


def capture_linux(target):
    try:
        first = linux_snapshot(target)
        if first != linux_snapshot(target):
            raise AcquisitionError("TARGET_ABSENT_OR_CHANGED")
        fields = linux_fields(*first[:4])
    except FileNotFoundError:
        raise AcquisitionError("TARGET_OR_SYSFS_NOT_FOUND") from None
    except PermissionError:
        raise AcquisitionError("ACCESS_DENIED") from None
    return fields, {"adapter": LINUX, "subtool_version": run(["lsblk", "--version"]).strip(),
                    "privileged": os.geteuid() == 0}, None, "WINDOWS_LEGACY_ONLY"


def capture(target):
    system = platform.system()
    if system == "Windows":
        return capture_windows(target)
    if system == "Linux":
        return capture_linux(target)
    raise AcquisitionError("UNSUPPORTED_OS")
