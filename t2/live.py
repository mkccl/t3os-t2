"""Compare the reported Mac model with the T2 bridge visible to Linux."""

import os
import re
import sys
from pathlib import Path

if __name__ == "__main__":
    sys.dont_write_bytecode = True
from detect import field, t2_model


def t2_bridge(devices):
    """Look for Apple's 106b:1801 on a single PCI function."""
    complete = True
    seen = False
    try:
        for device in devices.iterdir():
            try:
                vendor = field(device / "vendor")
                product = field(device / "device")
            except (OSError, ValueError):
                complete = False
                continue
            if (vendor, product) == ("0x106b", "0x1801"):
                return True
            if not all(re.fullmatch("0x[0-9a-f]{4}", value) for value in (vendor, product)):
                complete = False
            seen = True
    except OSError:
        return None
    return False if complete and seen else None


def hardware(root):
    try:
        model = t2_model(root / "class/dmi/id")
        model_line = model or "no match"
        match = bool(model)
    except (OSError, ValueError):
        model_line = "unavailable"
        match = None
    bridge = t2_bridge(root / "bus/pci/devices")
    bridge_line = {True: "visible", False: "not visible", None: "incomplete scan"}[bridge]
    if match and bridge:
        status, result = 0, "Both T2 checks match."
    elif match is False and bridge is False:
        status, result = 1, "Neither T2 check matches."
    else:
        status, result = 2, "Inconclusive. Check both readings."

    # A custom kernel suffix can contain the builder's name.
    kernel = re.match(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9]+)?(?:-generic)?", os.uname().release)
    return status, "\n".join((
        "Linux kernel       " + (kernel[0] if kernel else "unknown"),
        "T2 model           " + model_line,
        "Bridge 106b:1801   " + bridge_line,
        "",
        result,
    ))


def boot_summary():
    """Read the current system journal only when requested on a live system."""
    import subprocess
    import triage

    command = ["/usr/bin/journalctl", "--boot=0", "--system", "--quiet",
               "--no-pager", "--output=short-monotonic", "--lines=10000"]
    try:
        log = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             timeout=15, check=True)
    except (OSError, subprocess.SubprocessError):
        return None
    lines = log.stdout.splitlines()
    if not any(header and header[2] == b"kernel" for header in map(triage.HEADER.match, lines)):
        return None
    return triage.summarize(lines)


def main(args):
    if args not in ([], ["--journal"]):
        help_requested = args in (["-h"], ["--help"])
        name = "t2-live.pyz" if sys.argv[0].endswith(".pyz") else "t2/live.py"
        print(f"Usage: python3 {name} [--journal]", file=sys.stdout if help_requested else sys.stderr)
        if help_requested:
            print("Compare DMI and PCI. Add --journal to check this boot for symptoms from #141.")
        return 0 if help_requested else 2
    status, summary = hardware(Path("/sys"))
    print(summary)
    if args:
        print("\nCurrent boot (last 10000 system journal entries)")
        evidence = boot_summary()
        if evidence is None:
            print("Inconclusive. Could not read kernel messages for this boot.")
            return 2
        print(evidence)
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
