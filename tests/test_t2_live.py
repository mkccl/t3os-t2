"""Use artificial sysfs files and journal records. Never inspect the host."""

import io
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock


T2 = Path(__file__).resolve().parents[1] / "t2"
with mock.patch.object(sys, "path", [str(T2)] + sys.path), mock.patch.object(sys, "dont_write_bytecode", True):
    import live
    import triage


class LiveTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.dmi = self.root / "class/dmi/id"
        self.pci = self.root / "bus/pci/devices"
        self.dmi.mkdir(parents=True)
        self.pci.mkdir(parents=True)
        (self.dmi / "sys_vendor").write_text("Apple Inc.\n")
        (self.dmi / "product_name").write_text("MacBookPro16,1\n")

    def device(self, name, vendor, product):
        path = self.pci / name
        path.mkdir()
        (path / "vendor").write_text(vendor + "\n")
        if product is not None:
            (path / "device").write_text(product + "\n")

    def test_both_checks_match_without_printing_private_data(self):
        self.device("private-address", "0x106b", "0x1801")
        (self.dmi / "product_serial").write_text("private-serial")
        with mock.patch.object(os, "uname", return_value=mock.Mock(release="7.0.0-14-generic-private")):
            status, text = live.hardware(self.root)
        self.assertEqual(status, 0)
        self.assertIn("7.0.0-14-generic", text)
        self.assertIn("MacBookPro16,1", text)
        self.assertIn("Both T2 checks match.", text)
        self.assertNotIn("private", text)

    def test_model_alone_or_bridge_alone_is_inconclusive(self):
        self.device("first", "0x106b", "0x1802")
        self.device("second", "0x1234", "0x1801")
        self.assertEqual(live.hardware(self.root)[0], 2)
        (self.dmi / "sys_vendor").write_text("private vendor")
        status, text = live.hardware(self.root)
        self.assertEqual(status, 1)
        self.assertIn("Neither T2 check matches.", text)
        self.assertNotIn("private", text)
        self.device("third", "0x106b", "0x1801")
        self.assertEqual(live.hardware(self.root)[0], 2)
        (self.dmi / "sys_vendor").unlink()
        self.assertIn("unavailable", live.hardware(self.root)[1])

    def test_incomplete_pci_information_is_never_a_negative_result(self):
        (self.dmi / "product_name").write_text("MacBookPro14,3")
        self.assertEqual(live.hardware(self.root)[0], 2)
        self.device("normal", "0x1234", "0x0001")
        self.device("unknown", "0x106b", None)
        self.assertEqual(live.hardware(self.root)[0], 2)
        (self.pci / "unknown/device").write_text("0x1801-extra")
        self.assertEqual(live.hardware(self.root)[0], 2)
        self.pci.rename(self.root / "removed")
        self.assertEqual(live.hardware(self.root)[0], 2)

    def test_journal_is_opt_in_and_only_the_summary_is_printed(self):
        log = (b"[   45.123] private kernel: applesmc: driver init failed (ret=-5)!\n"
               b"[   46.000] private udevadm[23]: Timed out while waiting for udev queue to empty.\n")
        output = io.StringIO()
        with mock.patch.object(live, "Path", return_value=self.root), redirect_stdout(output):
            with mock.patch.object(subprocess, "run", return_value=mock.Mock(stdout=log)) as run:
                self.device("t2", "0x106b", "0x1801")
                self.assertEqual(live.main([]), 0)
                run.assert_not_called()
                self.assertEqual(live.main(["--journal"]), 0)
                command = run.call_args.args[0]
                self.assertEqual(command[0], "/usr/bin/journalctl")
                self.assertIn("--boot=0", command)
                self.assertIn("--system", command)
        self.assertIn(triage.summarize(log.splitlines()), output.getvalue())
        self.assertIn("Both symptoms", output.getvalue())
        self.assertNotIn("private", output.getvalue())

    def test_unavailable_journal_is_not_a_clean_boot(self):
        for error in (PermissionError("private"), subprocess.TimeoutExpired("private", 15),
                      subprocess.CalledProcessError(1, "private")):
            with mock.patch.object(subprocess, "run", side_effect=error):
                self.assertIsNone(live.boot_summary())
        with mock.patch.object(subprocess, "run", return_value=mock.Mock(stdout=b"private: user records only")):
            self.assertIsNone(live.boot_summary())

    def test_help_and_invalid_arguments_never_trigger_hardware_access(self):
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(output), mock.patch.object(live, "hardware") as read:
            self.assertEqual(live.main(["--help"]), 0)
            self.assertEqual(live.main(["--private"]), 2)
            read.assert_not_called()
        self.assertNotIn("private", output.getvalue())
