"""Check the fork's offline #141 triage using synthetic log records."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


TOOL = Path(__file__).resolve().parents[1] / "t2/triage.py"
PROBE = b"applesmc applesmc.768: probe with driver applesmc failed with error -5"
INIT = b"applesmc: driver init failed (ret=-5)!"
TIMEOUT = b"Timed out while waiting for udev queue to empty."
COMMAND = b"Command: ['udevadm', 'settle']"


class TriageTests(unittest.TestCase):
    def cli(self, *args, log=b"", status=0):
        result = subprocess.run([sys.executable, TOOL, *args], input=log, capture_output=True, timeout=5)
        self.assertEqual(result.returncode, status, result.stderr)
        self.assertEqual(result.stdout if status else result.stderr, b"")
        return (result.stderr if status else result.stdout).decode("ascii")

    def test_issue_141_from_a_file_or_stdin_prints_only_the_summary(self):
        log = b"\r\n".join([
            b"12:00:00 private-host kernel: " + PROBE,
            b"12:00:01 private-host systemd-udevd[20]: id: Worker [21] processing SEQNUM=22 is taking a long time.",
            b"12:00:02 private-host kernel: " + INIT,
            b"12:00:03 private-host udevadm[23]: " + TIMEOUT,
            b"12:00:03 private-host subiquity_log: Failed to configure apt features 'private-settings'\xff",
            b"12:00:03 private-host subiquity_log: " + COMMAND,
            b"12:00:03 private-host subiquity_log: Exit code: 1",
        ])
        expected = ("Both symptoms from #141 appear in this log. A causal link is unproven.\n"
                    "- An applesmc probe or initialization failed.\n"
                    "- The udev queue did not empty in time.\n"
                    "- udevadm settle returned a nonzero exit code.\n")
        self.assertEqual(self.cli(log=log), expected)
        self.assertEqual(self.cli("-", log=log), expected)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "private installer.log")
            path.write_bytes(log)
            self.assertEqual(self.cli(path), expected)
            self.assertEqual(path.read_bytes(), log)
            self.assertEqual(list(Path(tmp).iterdir()), [path])

    def test_probe_or_init_failure_alone_is_partial(self):
        for line in (PROBE, INIT, b"[   45.123] " + PROBE, b"kernel: " + INIT):
            with self.subTest(line=line):
                self.assertEqual(self.cli(log=line), "Partial evidence for #141.\n"
                                 "- An applesmc probe or initialization failed.\n")

    def test_timeout_does_not_imply_a_failed_curtin_command(self):
        self.assertEqual(self.cli(log=TIMEOUT), "Partial evidence for #141.\n"
                         "- The udev queue did not empty in time.\n")
        for prefix in (b"[   45.123] live ", b"Jan  1 11:22:33 live ", b"11:22:33 "):
            with self.subTest(prefix=prefix):
                log = prefix + b"kernel: " + PROBE + b"\n" + prefix + b"udevadm[42]: " + TIMEOUT
                result = self.cli(log=log)
                self.assertIn("Both symptoms", result)
                self.assertNotIn("nonzero", result)

    def test_nonzero_exit_does_not_imply_a_timeout(self):
        for tag, code in ((b"", b"1"), (b"curtin_log.7[10]: ", b"-9"), (b"subiquity_event.9: ", b"12"),
                          (b"15:24:35 subiquity_log: ", b"1")):
            with self.subTest(tag=tag):
                log = tag + COMMAND + b"\n" + tag + b"  Exit code: " + code
                self.assertEqual(self.cli(log=log), "Partial evidence for #141.\n"
                                 "- udevadm settle returned a nonzero exit code.\n")
                self.assertIn("Both symptoms", self.cli(log=INIT + b"\n" + log))

    def test_both_udev_signals_without_an_applesmc_failure_are_partial(self):
        log = b"\n".join((TIMEOUT, b'Command: ["udevadm", "settle"]', b"Exit code: 1", TIMEOUT))
        self.assertEqual(self.cli(log=log), "Partial evidence for #141.\n"
                         "- The udev queue did not empty in time.\n"
                         "- udevadm settle returned a nonzero exit code.\n")

    def test_only_the_next_exit_code_from_the_same_source_counts(self):
        for log in (COMMAND, COMMAND + b"\nExit code: 0\nExit code: 1",
                    COMMAND + b"\nCommand: ['other']\nExit code: 1",
                    COMMAND + b"\nother output\nExit code: 1",
                    b"curtin_log.1: " + COMMAND + b"\ncurtin_log.2: Exit code: 1",
                    b"12:00:00 host-a subiquity_log: " + COMMAND + b"\n12:00:01 host-b subiquity_log: Exit code: 1",
                    b"kernel: " + COMMAND + b"\nkernel: Exit code: 1"):
            with self.subTest(log=log):
                self.assertEqual(self.cli(log=log), "No matching evidence for #141.\n")

    def test_ignore_mentions_successes_and_unrelated_failures(self):
        normal = b"""modprobe.blacklist=applesmc
kernel: applesmc: init_smcreg() took 100 ms
kernel: other other.7: probe with driver other failed with error -5
kernel: applesmc: driver init failed (ret=0)!
udevadm[12]: Timed out while waiting for a device.
systemd-udevd[10]: id: Worker [11] processing SEQNUM=12 killed.
Running command ['udevadm', 'settle'] with allowed return codes [0]
TIMED subp(['udevadm', 'settle']): 120.182
Command: ['udevadm', 'settle']
Exit code: 0
Failed to configure apt features
Command: ['mount', 'other']
Exit code: 1"""
        for log in (b"", normal, b"example " + PROBE, b"example " + TIMEOUT,
                    b"example from the kernel: " + INIT, b"describing udevadm[23]: " + TIMEOUT,
                    b"""Command: ['udevadm", 'settle']\nExit code: 1""",
                    b"kernel: " + TIMEOUT, b"udevadm[23]: " + INIT,
                    b"Command: ['udevadm', 'settle', '--help']\nExit code: 1"):
            with self.subTest(log=log):
                self.assertEqual(self.cli(log=log), "No matching evidence for #141.\n")

    def test_errors_do_not_echo_paths_or_arguments(self):
        with tempfile.TemporaryDirectory() as tmp:
            for path in (Path(tmp, "missing-private-file"), Path(tmp)):
                self.assertEqual(self.cli(path, status=1), "Could not read the log. Check the file and its permissions.\n")
        self.assertIn("standard input", self.cli("--help"))
        for args in (("--private-option",), ("private-one", "private-two")):
            self.assertEqual(self.cli(*args, status=2), "Usage: python3 t2/triage.py [LOG|-]\n")


if __name__ == "__main__":
    unittest.main()
