# T2 Mac hardware check

This is a one-time Linux hardware check for Intel Macs. It runs in RAM,
shows the reported Mac model and T2 PCI bridge, then powers off after two
minutes. It contains no installer. It does not mount a disk, start a
network connection or save a report.

## Boot the check

1. Compare the ZIP's SHA-256 with the supplied `SHA256SUMS`. On Windows,
   use `Get-FileHash .\t2-check.zip` in PowerShell.
2. Use a spare, empty FAT32 USB drive. Extract `t2-check.zip` at the root
   of the drive. The file `EFI/BOOT/BOOTX64.EFI` must be directly under
   that root. If there is already an EFI folder, use a different drive.
   Do not use the t3os installer or its flashing script.
3. The Mac must already allow external boot and unsigned Linux boot media.
   This diagnostic cannot change its startup security settings.
   See [Apple's Startup Security Utility guide](https://support.apple.com/en-us/102522).
4. Shut down the Mac, connect the USB drive, turn it on and hold Option.
   Choose the external **EFI Boot** entry once. No keyboard is needed
   after that. Take a photo of the result before the Mac powers off.
5. Remove the USB drive once the Mac is off. Start the Mac normally.

**Both checks match** means Linux saw a known T2 model and Apple's
`106b:1801` bridge. **Neither matches** means it saw neither identifier.
**Inconclusive** means the readings conflict or one is unavailable.
These results do not prove that the drivers work or that it is safe to
install. The t3os installer cannot preserve macOS on the same disk.

## Check an existing Ubuntu live session

From the folder containing `t2-live.pyz`, run `python3 t2-live.pyz`.
Add `--journal` to check the last 10,000 system journal entries from this
boot for the driver and udev errors in [issue #141](https://github.com/pingdotgg/t3os/issues/141).
This prints a summary without raw log lines. Keep the original log private.
The standalone USB check has no system journal and does not load `applesmc`.
