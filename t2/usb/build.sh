#!/usr/bin/env bash
# Build files in a new directory. Never take a drive or flash anything.
set -euo pipefail
export LC_ALL=C TZ=UTC
umask 022
here=$(cd "$(dirname "$0")" && pwd)
fail() { echo "$1" >&2; exit 1; }
[[ $# == 2 ]] || fail "Usage: bash t2/usb/build.sh UBUNTU_ISO NEW_DIRECTORY"
[[ -f $1 && ! -e $2 && ! -L $2 ]] || fail "Expected an ISO file and a new output directory."
stub=${T2_EFI_STUB:-/usr/lib/systemd/boot/efi/linuxx64.efi.stub}
[[ -f $stub ]] || fail "Install systemd-boot-efi or set T2_EFI_STUB to linuxx64.efi.stub."
for tool in xorriso unsquashfs objcopy cpio gzip zip sha256sum; do
    command -v "$tool" >/dev/null || fail "Missing build tool: $tool"
done

# Ubuntu 26.04 live server amd64, the same base as stick/build.sh. Only the
# kernel and specific userspace files below are needed. Never copy its initrd.
sha=dec49008a71f6098d0bcfc822021f4d042d5f2db279e4d75bdd981304f1ca5d9
[[ $(sha256sum <"$1") == "$sha  -" ]] || fail "Expected the original Ubuntu 26.04 live server amd64 ISO."
temp=$(mktemp -d)
temp=$(cd "$temp" && pwd)
trap 'rm -rf -- "$temp"' EXIT
root=$temp/ram
kit=$temp/kit
mkdir -p "$kit/EFI/BOOT" "$temp/app"
xorriso -osirrox on -indev "$1" -extract /casper/vmlinuz "$temp/kernel" \
    -extract /casper/ubuntu-server-minimal.squashfs "$temp/base"
# Use the kernel's timestamp and stable archive order for repeatable builds.
SOURCE_DATE_EPOCH=$(stat -c %Y "$temp/kernel")
export SOURCE_DATE_EPOCH
cp "$here"/../{detect,triage}.py "$temp/app/"
cp "$here/../live.py" "$temp/app/__main__.py"
touch -r "$temp/kernel" "$temp/app/"*.py
(cd "$temp/app" && zip -qX "$kit/t2-live.pyz" __main__.py detect.py triage.py)

unsquashfs -processors 2 -no-progress -no-xattrs -d "$root" "$temp/base" \
    usr/bin/busybox usr/bin/python3.14 'usr/lib/python3.14/*.py' \
    usr/lib/python3.14/{collections,encodings,importlib,pathlib,re,urllib}/'*.py' \
    usr/lib/x86_64-linux-gnu/{ld-linux-x86-64.so.2,libc.so.6,libm.so.6,'libexpat.so.1*','libz.so.1*'}
# Python looks for this directory even when all required modules are built in.
mkdir "$root"/{dev,sys,lib64,usr/lib/python3.14/lib-dynload}
ln -s usr/lib "$root/lib"
ln -s ../usr/lib/x86_64-linux-gnu/ld-linux-x86-64.so.2 "$root/lib64/ld-linux-x86-64.so.2"
cp "$kit/t2-live.pyz" "$root/"
install -m 755 "$here/init" "$root/init"
find "$root" -exec touch -h -r "$temp/kernel" {} +
(cd "$root" && find . -print0 | sort -z |
    cpio --null -o -H newc --owner=0:0 --reproducible --quiet | gzip -n >"$temp/ram.gz")

# Stay in RAM. Disable resume and RAID discovery even if /init fails to start.
printf '%s\0' 'ro root=/dev/no-t2-root rdinit=/init noresume raid=noautodetect efi=noruntime nomodeset consoleblank=0 fbcon=font:TER16x32 quiet loglevel=0' >"$temp/cmdline"
printf 'ID=t2-check\nNAME="T2 Mac hardware check"\n' >"$temp/os-release"
objcopy -p --add-section .osrel="$temp/os-release" --change-section-vma .osrel=0x100000 \
    --add-section .cmdline="$temp/cmdline" --change-section-vma .cmdline=0x110000 \
    --add-section .linux="$temp/kernel" --change-section-vma .linux=0x2000000 \
    --add-section .initrd="$temp/ram.gz" --change-section-vma .initrd=0x4000000 \
    "$stub" "$kit/EFI/BOOT/BOOTX64.EFI"
cp "$here/README.md" "$kit/README.md"
touch -r "$temp/kernel" "$kit"/{README.md,t2-live.pyz,EFI/BOOT/BOOTX64.EFI}
(cd "$kit" && zip -qX "$temp/t2-check.zip" EFI/BOOT/BOOTX64.EFI t2-live.pyz README.md)
mkdir -- "$2"
cp -- "$temp/t2-check.zip" "$kit/t2-live.pyz" "$2/"
(cd -- "$2" && sha256sum t2-check.zip t2-live.pyz >SHA256SUMS)
