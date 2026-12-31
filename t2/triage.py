"""Look for the two symptoms in t3os issue #141 in a saved text log."""

import re
import sys
from contextlib import nullcontext


# Accept the timestamps in #141 and journalctl's short and short-monotonic formats.
CLOCK = rb"(?:\w{3}\s+\d{1,2}\s+)?\d\d:\d\d:\d\d(?:\.\d+)?"
MONOTONIC = rb"\[\s*\d+(?:\.\d+)?\]"
HEADER = re.compile(
    rb"(?:(?:" + CLOCK + rb"|" + MONOTONIC + rb")\s+(?:([\w.-]+)\s+)?)?"
    rb"(kernel|udevadm(?:\[\d+\])?|"
    rb"(?:subiquity_(?:log|event|echo)|curtin_log)(?:\.\d+)?(?:\[\d+\])?):\s+"
)
SMC_FAILURE = re.compile(
    rb"(?:" + MONOTONIC + rb"\s+)?applesmc(?: applesmc\.\d+)?: "
    rb"(?:probe with driver applesmc failed with error -[1-9]\d*|driver init failed \(ret=-[1-9]\d*\)!?)"
)
TIMEOUT = b"Timed out while waiting for udev queue to empty."
SETTLE = re.compile(rb"""Command:\s*\[\s*(['"])udevadm\1\s*,\s*(['"])settle\2\s*\]""")
NONZERO = re.compile(rb"Exit code:\s*-?[1-9]\d*")


def summarize(lines):
    smc = timeout = failed = False
    pending = None
    for line in lines:
        message = line.strip()
        header = HEADER.match(message)
        if header:
            host, tag = header.groups()
            message = message[header.end():]
        else:
            host, tag = None, b""

        if tag in (b"", b"kernel") and SMC_FAILURE.fullmatch(message):
            smc = True
        if (not tag or tag.startswith(b"udevadm")) and message == TIMEOUT:
            timeout = True
        # Only pair adjacent records from the same host and installer process.
        if pending == (host, tag) and NONZERO.fullmatch(message):
            failed = True
        installer = not tag or tag.startswith((b"subiquity_", b"curtin_log"))
        pending = (host, tag) if installer and SETTLE.fullmatch(message) else None

    if smc and (timeout or failed):
        result = ["Both symptoms from #141 appear in this log. A causal link is unproven."]
    elif smc or timeout or failed:
        result = ["Partial evidence for #141."]
    else:
        return "No matching evidence for #141."
    if smc:
        result.append("- An applesmc probe or initialization failed.")
    if timeout:
        result.append("- The udev queue did not empty in time.")
    if failed:
        result.append("- udevadm settle returned a nonzero exit code.")
    return "\n".join(result)


def main(args):
    usage = "Usage: python3 t2/triage.py [LOG|-]"
    if args in (["-h"], ["--help"]):
        print(usage)
        print("Read one saved installer log. Omit LOG or use - to read standard input.")
        return 0
    path = args[0] if args else "-"
    missing_input = path == "-" and (sys.stdin is None or (not args and sys.stdin.isatty()))
    if missing_input or len(args) > 1 or (path.startswith("-") and path != "-"):
        print(usage, file=sys.stderr)
        return 2
    try:
        # Match bytes so a damaged line cannot trigger a decoding error or leak its contents.
        with nullcontext(sys.stdin.buffer) if path == "-" else open(path, "rb") as lines:
            result = summarize(lines)
    except OSError:
        print("Could not read the log. Check the file and its permissions.", file=sys.stderr)
        return 1
    print(result)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
