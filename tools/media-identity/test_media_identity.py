import contextlib
import copy
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import acquire
import media_identity as media


def linux_fixture(serial="SYNTHETIC-A", uuid="12AB-34CD", path="/synthetic/usb-a"):
    disk = {"name": "/dev/synthetic", "vendor": "SYNTHETIC", "model": "Model A", "serial": serial,
            "tran": "usb", "size": 2000398934016, "pttype": "gpt",
            "ptuuid": "5fa27052-832a-4d45-a90a-fb9da3390916",
            "children": [{"type": "part", "start": 32768, "size": 2000382066688,
                          "partuuid": "d3e52666-ecbf-463f-a461-82526d12302c", "fstype": "exfat", "uuid": uuid}]}
    env = {"os": "Linux", "os_release": "synthetic", "host": "synthetic-linux", "adapter": acquire.LINUX, "subtool_version": "synthetic",
           "privileged": False, "python": "3.10"}
    return media.ticket(acquire.linux_fields(disk, path, serial, "NOT_REPORTED"), env, reason="WINDOWS_LEGACY_ONLY")


def windows_fixture():
    def probe(values, reason=None):
        return {"values": values, "reason": reason}
    disk = {"Number": 3, "FriendlyName": "Model A", "Manufacturer": "SYNTHETIC", "SerialNumber": " SYNTHETIC-A ",
            "UniqueId": "SYNTHETIC-DISK", "UniqueIdFormat": 1, "Guid": "{5FA27052-832A-4D45-A90A-FB9DA3390916}",
            "Size": 2000398934016, "Bus": "USB", "Style": "GPT"}
    data = {"stable": True, "partition_stable": True, "disk": probe([disk]), "cim": probe([], "ACCESS_DENIED"),
            "path": probe(["USBROOT(0)#USB(3)"]), "parts": probe([
                {"offset": 16777216, "size": 2000382066688, "guid": "{D3E52666-ECBF-463F-A461-82526D12302C}",
                 "volume": probe([{"UniqueId": "SYNTHETIC-VOLUME", "FileSystem": "exFAT"}]),
                 "filesystem": probe([{"VolumeSerialNumber": "12AB34CD", "FileSystem": "exFAT"}])}])}
    env = {"os": "Windows", "os_release": "synthetic", "host": "synthetic-windows", "adapter": acquire.WINDOWS, "subtool_version": "synthetic",
           "privileged": False, "python": "3.10"}
    return media.ticket(acquire.windows_fields(data), env, "a" * 64)


class MediaIdentityTests(unittest.TestCase):
    def test_same_media_and_path_two_tickets(self):
        report = media.compare(linux_fixture(), linux_fixture())
        self.assertEqual(report["assessment"]["logical_configuration"], "MATCH_OBSERVED_CONFIGURATION")
        self.assertEqual(report["assessment"]["physical_identity"], "UNKNOWN")
        self.assertEqual(report["assessment"]["connection"], "MATCH_OBSERVED_PATH")
        self.assertFalse(report["same_ticket"])
        self.assertEqual(report["layer_snapshot_equality"]["physical"], "MATCH")

    def test_same_media_usb_path_change(self):
        report = media.compare(linux_fixture(), linux_fixture(path="/synthetic/usb-b"))
        self.assertEqual(report["assessment"]["connection"], "PATH_OR_BUS_CHANGED")
        self.assertEqual(report["assessment"]["logical_configuration"], "MATCH_OBSERVED_CONFIGURATION")

    def test_same_media_os_change(self):
        report = media.compare(windows_fixture(), linux_fixture())
        self.assertEqual(report["assessment"]["connection"], "OS_CHANGED")
        for name in ["logical.part.1.offset_bytes", "logical.part.1.filesystem_id", "logical.table_id"]:
            self.assertEqual(report["fields"][name]["status"], "MATCH")
        self.assertEqual(report["fields"]["physical.os_serial"]["status"], "NOT_COMPARABLE")
        self.assertEqual(report["fields"]["physical.os_serial_secondary"]["left_reason"], "ACCESS_DENIED")
        self.assertEqual(report["legacy"]["status"], "UNKNOWN")

    def test_missing_data(self):
        left = linux_fixture(serial="", uuid=None)
        report = media.compare(left, linux_fixture())
        self.assertEqual(report["fields"]["physical.os_serial"]["left_reason"], "NOT_REPORTED")
        self.assertEqual(report["assessment"]["logical_configuration"], "UNKNOWN")

    def test_logical_id_only(self):
        report = media.compare(linux_fixture(), linux_fixture(uuid="1234-5678"))
        self.assertEqual(report["assessment"]["logical_configuration"], "MISMATCH")
        self.assertEqual(report["assessment"]["physical_identity"], "UNKNOWN")
        self.assertEqual(report["layer_snapshot_equality"]["physical"], "MATCH")

    def test_different_media(self):
        report = media.compare(linux_fixture(), linux_fixture(serial="SYNTHETIC-B", uuid="1234-5678", path="/synthetic/usb-b"))
        self.assertEqual(report["fields"]["physical.os_serial"]["status"], "MISMATCH")
        self.assertEqual(report["fields"]["logical.part.1.filesystem_id"]["status"], "MISMATCH")
        self.assertEqual(report["assessment"]["separate_failure_domains"], "UNKNOWN")

    def test_same_model_capacity_different_reported_serial(self):
        report = media.compare(linux_fixture(), linux_fixture(serial="SYNTHETIC-B"))
        for key in ["physical.model", "physical.capacity_bytes"]:
            self.assertEqual(report["fields"][key]["status"], "MATCH")
        self.assertEqual(report["fields"]["physical.os_serial"]["status"], "MISMATCH")
        self.assertEqual(report["assessment"]["physical_identity"], "UNKNOWN")

    def test_legacy_match_mismatch_and_no_individual_values(self):
        env = dict.fromkeys(media.fresh_environment())
        for value, expected in [("a" * 64, "MATCH"), ("b" * 64, "MISMATCH")]:
            with self.subTest(expected=expected):
                baseline = media.ticket({}, env, value, kind="legacy-reference")
                report = media.compare(baseline, windows_fixture())
                self.assertEqual(report["legacy"]["status"], expected)
                self.assertEqual(report["fields"]["physical.os_serial"]["left_reason"], "FIELD_UNAVAILABLE")

    def test_duplicate_corrupted_unknown_version_and_false_checksum(self):
        with tempfile.TemporaryDirectory() as directory:
            dest = Path(directory) / "malformed.json"
            base = linux_fixture()
            for bad in ['{"schema":1,"schema":2}', '{', '[]']:
                dest.write_text(bad, encoding="utf-8")
                with self.assertRaises(media.InvalidTicket):
                    media.load(dest)
            for key, value in [("schema", "invalid"), ("record_sha256", "f" * 64), ("evidence", {"recovery": "PASS"})]:
                bad = copy.deepcopy(base)
                bad[key] = value
                dest.write_text(json.dumps(bad), encoding="utf-8")
                with self.assertRaises(media.InvalidTicket):
                    media.load(dest)

    def test_tool_error_writes_failure_ticket_and_filters_stderr(self):
        with tempfile.TemporaryDirectory() as directory:
            dest = Path(directory) / "failed.json"
            failure = subprocess.CompletedProcess(["lsblk"], 17, b"", b"private synthetic marker")
            with patch.object(acquire.subprocess, "run", return_value=failure):
                with self.assertRaisesRegex(acquire.AcquisitionError, "^TOOL_EXIT_NONZERO$"):
                    acquire.run(["lsblk"])
            with patch.object(media, "capture", side_effect=acquire.AcquisitionError("TOOL_EXIT_NONZERO")):
                with contextlib.redirect_stderr(io.StringIO()) as stderr:
                    self.assertEqual(media.main(["capture", "--target", "3", "--output", str(dest)]), 3)
                self.assertNotIn("private synthetic marker", stderr.getvalue())
                result = media.load(dest)
                self.assertEqual(result["capture_status"], "TOOL_EXIT_NONZERO")
                self.assertEqual(result["fields"], {})

    def test_public_export_and_existing_output(self):
        left, right = windows_fixture(), linux_fixture()
        output = json.dumps(media.public_summary(media.compare(left, right)))
        for private in ("SYNTHETIC", left["ticket_id"], left["record_sha256"], "a" * 64, "usb_path", "ACCESS_DENIED"):
            self.assertNotIn(private, output)
        with tempfile.TemporaryDirectory() as directory:
            dest = Path(directory) / "test.json"
            media.save(dest, left)
            with self.assertRaises(FileExistsError):
                media.save(dest, right)
            self.assertEqual(media.load(dest)["ticket_id"], left["ticket_id"])

    def test_repeating_the_same_ticket_is_visible(self):
        sample = linux_fixture()
        report = media.compare(sample, sample)
        self.assertTrue(report["same_ticket"])
        self.assertEqual(report["assessment"]["logical_configuration"], "UNKNOWN")
        self.assertEqual(report["assessment"]["connection"], "UNKNOWN")

    def test_malformed_fat_uuid_and_unknown_filesystem(self):
        malformed = linux_fixture(uuid="5fa27052-832a-4d45-a90a-fb9da3390916")
        self.assertEqual(malformed["fields"]["logical.part.1.filesystem_id"]["reason"], "INVALID_VALUE")
        self.assertEqual(media.compare(malformed, linux_fixture())["assessment"]["logical_configuration"], "UNKNOWN")
        unknown = acquire.observation("Unknown", "Get-Volume.FileSystem", "filesystem-type", norm=acquire.filesystem_type)
        self.assertIsNone(unknown["value"])
        self.assertEqual(unknown["reason"], "NOT_REPORTED")

    def test_rejects_checksummed_invalid_partition_count_and_id(self):
        specimen = linux_fixture()
        for name, changes in [
            ("logical.part.2.offset_bytes", {"value": 0, "source": "synthetic", "namespace": "bytes", "reason": None, "raw": 0}),
            ("logical.part.1.filesystem_id", {**specimen["fields"]["logical.part.1.filesystem_id"], "value": "invalid"}),
        ]:
            with self.subTest(field=name):
                fields = {**specimen["fields"], name: changes}
                with self.assertRaises(media.InvalidTicket):
                    media.ticket(fields, specimen["environment"], reason="WINDOWS_LEGACY_ONLY")

    def test_same_usb_path_description_on_different_hosts(self):
        a = linux_fixture()
        b = media.ticket(a["fields"], {**a["environment"], "host": "different-synthetic-host"}, reason="WINDOWS_LEGACY_ONLY")
        self.assertEqual(media.compare(a, b)["assessment"]["connection"], "REPORTED_HOST_CHANGED")

    def test_rejects_out_of_bounds_or_overlapping_partitions(self):
        specimen = linux_fixture()
        fields = specimen["fields"]
        start = fields["logical.part.1.offset_bytes"]
        beyond_disk = {**fields, "logical.part.1.offset_bytes": {**start, "value": fields["physical.capacity_bytes"]["value"] + 1}}
        overlapping = {**fields, "logical.partition_count": {**fields["logical.partition_count"], "value": 2}}
        overlapping.update({key.replace(".part.1.", ".part.2."): row for key, row in fields.items() if ".part.1." in key})
        for invalid in (beyond_disk, overlapping):
            with self.assertRaises(media.InvalidTicket):
                media.ticket(invalid, specimen["environment"], reason="WINDOWS_LEGACY_ONLY")

    def test_failed_os_capture_does_not_mean_connection_changed(self):
        env = linux_fixture()["environment"]
        failed = media.ticket({}, env, reason="ACQUISITION_UNAVAILABLE", capture_status="TOOL_NOT_FOUND")
        result = media.compare(windows_fixture(), failed)
        self.assertEqual(result["fields"]["environment.runtime.os"]["status"], "MISMATCH")
        self.assertEqual(result["assessment"]["connection"], "UNKNOWN")


if __name__ == "__main__":
    unittest.main()
