"""Check the fork's diagnostic bundle without flashing or mounting any drive."""

import gzip
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path


T2 = Path(__file__).resolve().parents[1] / "t2"
BUILD = T2 / "usb/build.sh"


class UsbTests(unittest.TestCase):
    def test_existing_destinations_are_left_alone(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            file = root / "keep"
            file.write_bytes(b"keep")
            link = root / "link"
            link.symlink_to(root / "absent")
            for dest in (root, file, link):
                result = subprocess.run(["bash", BUILD, file, dest], capture_output=True, timeout=5)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(b"new output directory", result.stderr)
            self.assertEqual(file.read_bytes(), b"keep")
            self.assertTrue(link.is_symlink())
            self.assertEqual(set(root.iterdir()), {file, link})

    def test_invalid_iso_cannot_reach_the_extractor(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            iso = root / "wrong.iso"
            iso.write_bytes(b"not Ubuntu")
            for name in ("xorriso", "unsquashfs", "objcopy", "cpio", "gzip", "zip"):
                tool = root / name
                tool.write_text("#!/bin/sh\ntouch extracted\nexit 1\n")
                tool.chmod(0o755)
            env = dict(os.environ, PATH=tmp + os.pathsep + os.environ["PATH"], T2_EFI_STUB=str(iso))
            result = subprocess.run(["bash", BUILD, iso, "output"], cwd=tmp, env=env,
                                    capture_output=True, timeout=5)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse((root / "extracted").exists())
            self.assertFalse((root / "output").exists())

    @unittest.skipUnless(os.environ.get("T2_TEST_ISO"), "needs the original Ubuntu 26.04 server ISO")
    def test_boot_bundle_contains_the_diagnostic_and_no_installer(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp, "check files")
            subprocess.run(["bash", BUILD, os.environ["T2_TEST_ISO"], folder], check=True, timeout=300)
            subprocess.run(["sha256sum", "--check", "SHA256SUMS"], cwd=folder, check=True)
            app = folder / "t2-live.pyz"
            with zipfile.ZipFile(folder / "t2-check.zip") as bundle:
                efi = "EFI/BOOT/BOOTX64.EFI"
                self.assertEqual(set(bundle.namelist()), {efi, "t2-live.pyz", "README.md"})
                self.assertEqual(bundle.read("t2-live.pyz"), app.read_bytes())
                bundle.extract(efi, folder)
            help_text = subprocess.check_output([sys.executable, "-IBS", app, "--help"])
            self.assertIn(b"t2-live.pyz [--journal]", help_text)
            subprocess.run(["objcopy", "--dump-section", ".initrd=ram.gz", "--dump-section",
                            ".cmdline=cmdline", efi, "copy.efi"], cwd=folder, check=True)
            args = (folder / "cmdline").read_bytes().rstrip(b"\0").split()
            self.assertIn(b"rdinit=/init", args)
            self.assertIn(b"noresume", args)
            self.assertFalse({b"autoinstall", b"t3os.erase", b"t3os.auto"}.intersection(args))
            with gzip.open(folder / "ram.gz") as ram:
                archive = ram.read()
            entries = subprocess.check_output(["cpio", "-it", "--quiet"], input=archive).decode().splitlines()
            self.assertIn("usr/lib/python3.14/lib-dynload", entries)
            self.assertFalse(any(".ko" in name or "autoinstall" in name or "casper" in name for name in entries))
            for name, source in (("t2-live.pyz", app), ("init", T2 / "usb/init")):
                data = subprocess.check_output(["cpio", "-i", "--quiet", "--to-stdout", name], input=archive)
                self.assertEqual(data, source.read_bytes())
