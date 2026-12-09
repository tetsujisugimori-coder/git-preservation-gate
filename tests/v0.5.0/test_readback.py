import hashlib
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.preservation.readback import CHUNK_SIZE, compare_copy


class ReadbackTest(unittest.TestCase):
    def test_raw_bytes_and_anchor(self):
        for original, downloaded, anchor, status in [
            (b"", b"", b"", "PASS"),
            (b"a" * CHUNK_SIZE + b"z", b"a" * CHUNK_SIZE + b"z", b"a" * CHUNK_SIZE + b"z", "PASS"),
            (b"a" * CHUNK_SIZE + b"x", b"a" * CHUNK_SIZE + b"y", b"a" * CHUNK_SIZE + b"x", "FAIL"),
            (b"xy", b"x", b"xy", "FAIL"),
            (b"xy", b"xy", b"xz", "FAIL"),
        ]:
            with self.subTest(size=len(original), status=status), tempfile.TemporaryDirectory() as directory:
                source = Path(directory) / "source"
                target = Path(directory) / "target"
                source.write_bytes(original)
                target.write_bytes(downloaded)
                result = compare_copy(source, target, len(anchor), hashlib.sha256(anchor).hexdigest())
                self.assertEqual(result["status"], status)
                self.assertEqual(target.read_bytes(), downloaded)

    def test_no_raw_bytes(self):
        sha = hashlib.sha256(b"x").hexdigest()
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source"
            source.write_bytes(b"x")
            self.assertEqual(compare_copy(source, None, 1, sha)["status"], "NOT_TESTED")
            self.assertEqual(compare_copy(source, source, 1, sha)["status"], "NOT_TESTED")
            self.assertEqual(compare_copy(source, source.with_name("absent"), 1, sha)["status"], "UNKNOWN")

    @unittest.skipUnless(hasattr(os, "mkfifo"), "FIFO is a POSIX facility")
    def test_fifo_is_rejected_without_reading(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source"
            fifo = Path(directory) / "pipe"
            source.write_bytes(b"x")
            os.mkfifo(fifo)
            result = compare_copy(source, fifo, 1, hashlib.sha256(b"x").hexdigest())
            self.assertEqual(result["status"], "UNKNOWN")

    @unittest.skipUnless(Path("/dev/zero").exists(), "requires a device file")
    def test_device_is_rejected_without_reading(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source"
            source.write_bytes(b"x")
            result = compare_copy(source, Path("/dev/zero"), 1, hashlib.sha256(b"x").hexdigest())
            self.assertEqual(result["status"], "UNKNOWN")

    @unittest.skipUnless(Path("/proc/self/status").exists(), "requires Linux procfs")
    def test_reported_size_does_not_prove_eof(self):
        expected = hashlib.sha256(b"").hexdigest()
        result = compare_copy(Path("/proc/self/status"), Path("/proc/self/stat"), 0, expected)
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["reason"], "unexpected_data_after_expected_size")

    def test_invalid_anchor(self):
        with self.assertRaises(ValueError):
            compare_copy(None, None, -1, hashlib.sha256(b"x").hexdigest())
        with self.assertRaises(ValueError):
            compare_copy(None, None, 0, "invalid")


if __name__ == "__main__":
    unittest.main(verbosity=2)
