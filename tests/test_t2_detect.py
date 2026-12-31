"""Exercise T2 model detection without reading the test machine's DMI."""

import io
import os
import runpy
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock


TOOL = Path(__file__).resolve().parents[1] / "t2/detect.py"


class DetectTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dmi = Path(tmp.name, "private data")
        self.dmi.mkdir()
        self.vendor = self.dmi / "sys_vendor"
        self.model = self.dmi / "product_name"
        self.vendor.write_bytes(b"Apple Inc.\n")
        self.model.write_bytes(b"MacBookPro16,1\n")

    def cli(self, *args, status=0):
        result = subprocess.run([sys.executable, TOOL, *args], capture_output=True, timeout=5)
        self.assertEqual(result.returncode, status, result.stderr)
        self.assertEqual(result.stdout if status == 2 else result.stderr, b"")
        return (result.stderr if status == 2 else result.stdout).decode("ascii")

    def test_default_reads_only_the_two_public_dmi_fields(self):
        main = runpy.run_path(str(TOOL))["main"]
        fields = {Path("/sys/class/dmi/id/sys_vendor"): "Apple Inc.\n",
                  Path("/sys/class/dmi/id/product_name"): "MacBookPro16,4\n"}

        def read_field(path, mode="r", **kwargs):
            self.assertEqual(mode, "r")
            return io.StringIO(fields[path])

        output = io.StringIO()
        with mock.patch.object(Path, "is_file", return_value=True), redirect_stdout(output):
            with mock.patch.object(Path, "open", autospec=True, side_effect=read_field):
                self.assertEqual(main([]), 0)
        self.assertEqual(output.getvalue(), "DMI matches a known Apple T2 model (MacBookPro16,4).\n")

    def test_known_t2_models(self):
        for model in ("MacBookPro15,1", "MacBookPro15,2", "MacBookPro15,3", "MacBookPro15,4",
                      "MacBookPro16,1", "MacBookPro16,2", "MacBookPro16,3", "MacBookPro16,4",
                      "MacBookAir8,1", "MacBookAir8,2", "MacBookAir9,1", "Macmini8,1",
                      "MacPro7,1", "iMac20,1", "iMac20,2", "iMacPro1,1"):
            with self.subTest(model=model):
                self.model.write_bytes(model.encode("ascii") + b"\r\n")
                self.assertEqual(self.cli(self.dmi), f"DMI matches a known Apple T2 model ({model}).\n")

    def test_requires_an_exact_match_for_both_fields(self):
        for vendor, model in (("Other", "MacBookPro16,1"), ("Apple Inc. extra", "MacBookPro16,1"),
                              ("Apple Inc.", "MacBookPro14,3"), ("Apple Inc.", "MacBookPro17,1"),
                              ("Apple Inc.", "MacBookPro16,10"), ("Apple Inc.", "private-MacBookPro16,1"),
                              ("Apple Inc.", "macbookpro16,1"), ("Apple Inc.", "MacBookAir10,1")):
            with self.subTest(vendor=vendor, model=model):
                self.vendor.write_text(vendor)
                self.model.write_text(model)
                self.assertEqual(self.cli(self.dmi, status=1), "DMI does not match a known Apple T2 model.\n")

    def test_missing_or_malformed_fields_are_inconclusive(self):
        for path in (self.vendor, self.model):
            original = path.read_bytes()
            for value in (None, b"", b" \t\n", original + b"private\n", b"private\x00", b"private\xff", b"x" * 4097):
                with self.subTest(field=path.name, value=value):
                    if value is None:
                        path.unlink()
                    else:
                        path.write_bytes(value)
                    self.assertEqual(self.cli(self.dmi, status=2), "Cannot read valid DMI vendor and model data.\n")
            path.write_bytes(original)

    def test_permission_error_does_not_disclose_a_path(self):
        main = runpy.run_path(str(TOOL))["main"]
        error = io.StringIO()
        with mock.patch.object(Path, "open", side_effect=PermissionError("private")), redirect_stderr(error):
            self.assertEqual(main([str(self.dmi)]), 2)
        self.assertEqual(error.getvalue(), "Cannot read valid DMI vendor and model data.\n")

    def test_does_not_wait_on_a_named_pipe(self):
        self.model.unlink()
        os.mkfifo(self.model)
        self.assertEqual(self.cli(self.dmi, status=2), "Cannot read valid DMI vendor and model data.\n")

    def test_saved_files_are_unchanged(self):
        (self.dmi / "product_serial").write_bytes(b"private serial")
        before = {path: path.read_bytes() for path in self.dmi.iterdir()}
        self.assertEqual(self.cli(self.dmi), "DMI matches a known Apple T2 model (MacBookPro16,1).\n")
        self.assertEqual({path: path.read_bytes() for path in self.dmi.iterdir()}, before)

    def test_help_and_bad_arguments_do_not_echo_private_paths(self):
        self.assertIn("/sys/class/dmi/id", self.cli("--help"))
        for args in (("",), ("--private",), (self.dmi, "private")):
            self.assertEqual(self.cli(*args, status=2), "Usage: python3 t2/detect.py [DMI_DIR]\n")
