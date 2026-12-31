# Intel Macs with an Apple T2 chip

For a **read-only hardware check**, use the [diagnostic USB](usb/README.md).
It contains no installer. The separate installer below is experimental and
**erases the entire target disk**, including macOS and local Recovery. If you want
to keep macOS on the same SSD, stop after the hardware check. The installer
cannot target free space beside an existing partition.

## Build a T2 installer

This fork addresses the stock `applesmc` probe failure reported on a 2019
16-inch MacBook Pro in [t3os #141](https://github.com/pingdotgg/t3os/issues/141).
The [reporter installed successfully](https://github.com/pingdotgg/t3os/issues/141#issuecomment-8097126376)
with that driver blocked and a separate Wi-Fi change. The two changes were
not tested independently. The profile keeps the standard Ubuntu kernels.

1. Use this fork on a Mac or Linux build machine. Follow the
   [build tools and SSH key instructions](../docs/setup-by-hand.md#1-get-the-files)
   and skip the upstream download. It lacks this profile. Back up the Mac and
   disconnect other drives. Ubuntu can update storage metadata during startup
   even when the installer eventually refuses to proceed.
2. Plan for a wired USB keyboard and USB Ethernet. Installation runs offline,
   but the first start needs internet. The stock kernel may lack the internal
   keyboard and trackpad drivers. The installer does not obtain Apple's
   Wi-Fi firmware. See [T2 Linux hardware support](https://wiki.t2linux.org/state/).
3. From the root of this checkout, build with your public key. The Mac can
   stay offline during the build.

   ```sh
   T3OS_T2=1 T3OS_HOSTNAME=t3os SSH_KEYS_FILE="$HOME/.ssh/id_ed25519.pub" stick/build.sh
   ```

   Alternatively, add `T3OS_T2=1` to your [build settings](../stick/README.md#settings)
   and run `T3OS_CONFIG="$HOME/.config/t3os/build.env" stick/build.sh`.
   Expect a filename ending in `-t2.iso` under `stick/.cache/`. Save the build
   ID for the first SSH connection. Keep the ISO private. It contains the
   SSH host key and any credentials you supplied.
4. While macOS Recovery is still available, review
   [Apple's Startup Security Utility](https://support.apple.com/en-us/102522).
   The [T2 Linux pre-install guide](https://wiki.t2linux.org/guides/preinstall/#disable-secure-boot)
   calls for **No Security** under Secure Boot and permission to boot from
   external media. These settings reduce startup protection. The USB cannot
   change them for you.
5. Follow the [USB writing steps](../docs/setup-by-hand.md#3-make-the-stick)
   starting at “Plug in the USB drive”. Skip the generic build command, which
   could replace the T2 image. Writing the installer erases the entire USB
   drive. The diagnostic ZIP has separate file-copy instructions.
   Hold [Option at startup](https://support.apple.com/en-us/102603)
   and choose the external EFI boot entry.

The first entry starts automatically after five seconds and requires empty
internal disks. **ERASE** works only with one internal disk and destroys its
contents. Never copy `t3os.erase` or an extra `---` from an old workaround into
`EXTRA_CMDLINE`. The T2 build rejects them. Normal builds omit the T2 checks
and driver option. Set `T3OS_T2=0` to override a T2 settings file.

### What the installer checks

GRUB reads the firmware vendor and exact model before loading Linux. If they
do not match the T2 list, the only menu choice returns to firmware. On a
match, both installation entries pass `modprobe.blacklist=applesmc` before
and after Ubuntu's `---` separator. This prevents the early probe and lets
Ubuntu carry the option into normal boots. Ubuntu omits those defaults for
recovery entries, so the profile also installs
`/etc/modprobe.d/90-t3os-t2.conf` to prevent automatic loading there.

Before selecting any disk, Linux repeats the model check and looks for
Apple's PCI bridge. The following stops apply to both menu choices.

| Screen code | Check |
| --- | --- |
| `T2-HARDWARE` | The model and bridge must both match. Compare with the diagnostic USB. |
| `T2-SMC` | Both driver options and one disk choice must be present. The driver must be unloaded. Reboot with the original menu entry. |
| `T2-UDEV` | The device queue must settle within 30 seconds. Disconnect extra devices and retry. |

If Ubuntu offers an installer shell, run
`python3 -B /cdrom/t3os/t2/live.py --journal` for a short report on the
hardware checks and any `applesmc` or udev errors from this boot.

After installation, remove the USB drive, boot from the internal disk and
[connect over SSH](../docs/setup-by-hand.md#5-connect). Check `cat /proc/cmdline`
for `modprobe.blacklist=applesmc` and verify that `/sys/module/applesmc` is
absent. This profile adds no fan or sensor drivers. A successful hardware
check alone cannot prove installer or peripheral support.

## Check a live Mac

The [standalone USB check](usb/README.md) runs in RAM and displays the
result without a keyboard. For an existing Linux live session, the tools
below need Python 3.9 or newer and no root access. Run from the repo root.

```sh
python3 t2/live.py
python3 t2/live.py --journal
```

The live check compares the reported model with the
[Apple T2 PCI bridge](https://github.com/t2linux/linux-t2-patches/blob/main/9001-ACPI-x86-Apple-T2-systems-need-early-CPU-offlining.patch).
It exits 0 when both match, 1 when neither matches and 2 for disagreement,
incomplete data or invalid arguments. A VM can simulate both identifiers.

`--journal` also summarizes the last 10,000 system journal entries for the
current boot. An unavailable kernel log gives exit status 2. Otherwise the
status describes the hardware checks alone. A quiet log cannot establish
that the installer works.

## Build the standalone USB check

Use Linux with Bash, GNU coreutils, xorriso, squashfs-tools, binutils, cpio,
gzip, zip and systemd-boot-efi. Allow about 2 GB of temporary space in
`TMPDIR` in addition to the [Ubuntu 26.04 server ISO](https://releases.ubuntu.com/26.04/).

```sh
bash t2/usb/build.sh ubuntu-26.04-live-server-amd64.iso check-output
```

This verifies the ISO and creates a new directory with `t2-check.zip`,
`t2-live.pyz` and `SHA256SUMS`. It never flashes a drive. The ZIP contains
an unsigned x86-64 EFI application built from the Ubuntu kernel, a small
RAM filesystem and the system's `linuxx64.efi.stub`. Set `T2_EFI_STUB` if
the stub is outside `/usr/lib/systemd/boot/efi`.

The standard tests use synthetic hardware data. To also build and inspect
the EFI file, point `T2_TEST_ISO` at that same ISO. The test only creates
files in a temporary directory.

```sh
T2_TEST_ISO="$PWD/ubuntu-26.04-live-server-amd64.iso" python3 -m unittest discover tests -p 'test_t2_*.py'
```

## Check the Mac model

On the Mac, use a non-installing Linux live session. From the repository
root, run `python3 t2/detect.py`. It reads only `sys_vendor` and `product_name`
under `/sys/class/dmi/id`. It never needs a serial number or UUID.

To check the model on another computer, copy just those two files into a
folder such as `saved-dmi` and run `python3 t2/detect.py saved-dmi`. Each
file should contain one line of plain ASCII text.

| Exit status | Meaning |
| --- | --- |
| 0 | The vendor is `Apple Inc.` and the tool prints the matching T2 model identifier. |
| 1 | The vendor or model falls outside the list of T2 Macs. |
| 2 | A field is missing, unreadable or malformed, or the arguments are invalid. |

The check uses [Apple's list of T2 Macs](https://support.apple.com/en-us/103265)
and the [Linux model identifiers](https://github.com/torvalds/linux/blob/v6.18/security/integrity/platform_certs/load_uefi.c#L16-L40).
A match identifies the reported model only. It cannot verify the chip or
driver support.

## Check a saved installer log

The offline checker looks for the symptoms in
[t3os #141](https://github.com/pingdotgg/t3os/issues/141).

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

## Check the driver during an Ubuntu live boot

Use non-installing Ubuntu live media in **Try Ubuntu** mode with stock drivers.
Do not boot the t3os installer, select ERASE, mount the internal disk or
globally blacklist `applesmc`. Run `python3 t2-live.pyz --journal` from the
folder containing the companion. It reports the kernel version, model,
bridge and any matching symptoms. The standalone USB check has no system
journal and cannot reproduce a driver failure.

If the summary shows a delay, inspect `journalctl -b -o short-monotonic`
locally for the device and worker involved. Compare their timestamps with
the driver errors. A live boot may lack the installer's settle command.
