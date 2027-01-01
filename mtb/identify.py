"""Inventory only. --pico PORT sends one Pico 2 API v2 hello to the specified Pico."""

import argparse
from contextlib import closing

from .bench import UsbLink


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group(required=True)
    options.add_argument("--ad3", action="store_true")
    options.add_argument("--debug", choices=["cmsisdap", "jlink"])
    options.add_argument("--dp100", action="store_true")
    options.add_argument("--pico", metavar="PORT")
    options.add_argument(
        "--visa", action="store_true", help="List USB VISA instruments"
    )
    options.add_argument("--logic8", action="store_true")
    parser.add_argument(
        "--port", type=int, default=10430, help="Logic 2 Automation port"
    )
    args = parser.parse_args()
    if args.ad3:
        from pydwf import DwfLibrary

        lib = DwfLibrary()
        enum = lib.deviceEnum
        for i in range(enum.enumerateDevices()):
            print(enum.deviceName(i), enum.serialNumber(i))
    elif args.debug:
        from .debug import probes

        for probe in probes(args.debug):
            print(args.debug, probe.unique_id)
    elif args.dp100:
        from .dp100 import identify

        print(identify())
    elif args.logic8:
        from .logic8 import session

        with session(args.port) as (_, _, devices):
            for device_id in devices:
                print("Logic 8", device_id)
    elif args.pico:
        with closing(UsbLink(args.pico)) as link:
            print(link.call("hello"))
    else:
        import pyvisa
        from .rigol import usb_resources

        with closing(pyvisa.ResourceManager()) as rm:
            print(usb_resources(rm))


if __name__ == "__main__":
    main()
