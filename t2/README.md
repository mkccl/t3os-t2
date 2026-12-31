# Check a saved T2 Mac installer log

This fork-only experiment looks for the symptoms in
[t3os #141](https://github.com/pingdotgg/t3os/issues/141). It runs offline
with Python 3.9 or newer and needs no root access. It reads one log without
changing the installer or enabling hardware support.

From the repository root, pass a file or pipe one boot's log to standard input.

```sh
python3 t2/triage.py installer.log
python3 t2/triage.py - < installer.log
```

You can omit `-` for piped input. Keep the log private. The checker prints
only a fixed summary, without filenames or log lines. Exit status is 0 for
a completed check, 1 for a read error and 2 for invalid usage.

**Both symptoms** means an `applesmc` probe or initialization failed and the
log also shows a udev queue timeout or a failed `udevadm settle`. The summary
lists timeout and command failure separately. **Partial evidence** means
only one side appeared. **No matching evidence** means neither appeared.

The checker recognizes the English messages in #141, bare or with journal
prefixes. A failed command requires a nonzero exit code immediately after
the exact settle command from the same source. Other formats or missing
lines can hide a failure. The log alone cannot establish causation.

## Next test on a T2 Mac

Use non-installing Ubuntu live media in **Try Ubuntu** mode with stock drivers.
Do not boot the t3os installer, select ERASE, mount the internal disk or
globally blacklist `applesmc`. Note the Mac model and kernel version. Inspect
`journalctl -b -o short-monotonic` locally for the device and worker involved
in any udev delay. Compare their timestamps with the driver errors. A live
boot may lack the installer's settle command.
