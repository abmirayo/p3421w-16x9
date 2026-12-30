"""Command line for the offline P3421W patch builder."""

import argparse
import os
import sys
import tempfile
import zlib
from pathlib import Path

from . import __version__, firmware

WARNING = (
    "Experimental firmware. Flashing can permanently disable a monitor. "
    "No verified rollback. This tool cannot identify your hardware and never flashes it."
)


def save_new(path: Path, data: bytes):
    """Make a complete, verified file visible without replacing any existing path."""
    if path.suffix.lower() != ".upg":
        raise ValueError("Choose a new output filename ending in .UPG")
    if os.path.lexists(path):
        raise FileExistsError(f"Refusing to overwrite {path}")
    if firmware.sha256(data) != firmware.PATCHED_SHA256:
        raise ValueError("Refusing to write an unrecognized image")
    with tempfile.TemporaryDirectory(dir=path.parent, prefix=".p3421w-") as directory:
        temp = Path(directory) / "verified.tmp"
        with temp.open("x+b") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
            handle.seek(0)
            if handle.read() != data:
                raise ValueError("Output failed readback")
        # A competing writer cannot cause an existing path to be overwritten.
        # Filesystems without hard links will fail here and leave no output.
        os.link(temp, path)


def parser():
    root = argparse.ArgumentParser(
        prog="python3 -m p3421w",
        description="Dell P3421W HDMI source-aspect patch",
        epilog=WARNING,
    )
    root.add_argument("--version", action="version", version=__version__)
    commands = root.add_subparsers(dest="command", required=True)
    for command, help_text in [
        ("check", "reproduce and test in memory without saving firmware"),
        ("build", "reproduce, test and save a new custom UPG"),
        ("verify", "compare a custom UPG with the exact hardware-tested file"),
    ]:
        sub = commands.add_parser(
            command, help=help_text, description=help_text, epilog=WARNING
        )
        sub.add_argument(
            "file",
            type=Path,
            help=(
                "custom UPG"
                if command == "verify"
                else "original Dell M2B208 Mac .pkg or .UPG"
            ),
        )
        if command == "build":
            sub.add_argument(
                "-o", "--output", required=True, type=Path, help="new .UPG path"
            )
    return root


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        data = firmware.read_file(args.file)
        if args.command == "verify":
            firmware.verify(data)
            print("Exact match for the hardware-tested custom UPG.")
        else:
            data, (cases, remaps, pip) = firmware.build(data)
            print("Verified original Dell P3421W M2B208 input.")
            print(
                f"Model passed {cases} rectangle checks ({remaps} remapped) and {pip} PIP checks."
            )
            if args.command == "build":
                save_new(args.output, data)
                print(f"Saved {args.output}")
            else:
                print("Dry run complete. No firmware file written.")
        print(f"Custom UPG SHA-256  {firmware.sha256(data)}")
        print(
            "Tested scaler only. Dell Mac utility after detection must show A9B9 stock, 33E9 custom."
        )
        print(WARNING)
        return 0
    except (OSError, ValueError, zlib.error) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
