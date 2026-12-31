"""Check whether Linux reports an Apple model that shipped with a T2 chip."""

import sys
from pathlib import Path


DMI = Path("/sys/class/dmi/id")
# Exact product names from the Linux T2 model list linked in README.md.
T2_MODELS = {
    "MacBookAir8,1", "MacBookAir8,2", "MacBookAir9,1",
    "MacBookPro15,1", "MacBookPro15,2", "MacBookPro15,3", "MacBookPro15,4",
    "MacBookPro16,1", "MacBookPro16,2", "MacBookPro16,3", "MacBookPro16,4",
    "MacPro7,1", "Macmini8,1", "iMac20,1", "iMac20,2", "iMacPro1,1",
}


def field(path):
    # A Linux x86 sysfs attribute fits in one page. Bound saved inputs too.
    if not path.is_file():
        raise ValueError
    with path.open(encoding="ascii") as source:
        raw = source.read(4097)
    value = raw.removesuffix("\n")
    if len(raw) > 4096 or not value.strip() or not value.isprintable():
        raise ValueError
    return value


def t2_model(dmi):
    vendor = field(dmi / "sys_vendor")
    model = field(dmi / "product_name")
    if vendor == "Apple Inc." and model in T2_MODELS:
        return model
    return None


def main(args):
    usage = "Usage: python3 t2/detect.py [DMI_DIR]"
    if args in (["-h"], ["--help"]):
        print(usage)
        print(f"Read sys_vendor and product_name from DMI_DIR (default {DMI}).")
        return 0
    if len(args) > 1 or (args and (not args[0] or args[0].startswith("-"))):
        print(usage, file=sys.stderr)
        return 2

    dmi = Path(args[0]) if args else DMI
    try:
        model = t2_model(dmi)
    except (OSError, ValueError):
        print("Cannot read valid DMI vendor and model data.", file=sys.stderr)
        return 2

    if model:
        print(f"DMI matches a known Apple T2 model ({model}).")
        return 0
    print("DMI does not match a known Apple T2 model.")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
