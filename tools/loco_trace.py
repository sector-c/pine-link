"""Inspect local captured Cobra UART byte streams without contacting an emulator."""
import argparse
import json
import re
from pathlib import Path

from loco.sanwa import SanwaStream


def parse_hex(text):
    # Accept whitespace-separated byte hex and optional TX:/RX: prefix only.
    text = re.sub(r"^(TX|RX)\s*:\s*", "", text.strip(), flags=re.I)
    words = text.split()
    if not words or any(re.fullmatch(r"(?:0x)?[0-9a-fA-F]{2}", w) is None for w in words):
        raise ValueError("expected space-delimited two-digit hexadecimal bytes")
    return bytes(int(w.removeprefix("0x"), 16) for w in words)


def inspect(lines):
    decoder = SanwaStream()
    results = []
    for line in lines:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        for event in decoder.feed(parse_hex(line)):
            row = {"type": event.kind}
            if event.packet:
                p = event.packet
                row.update(command=f"0x{p.command:02X}", name=p.name,
                           position=f"0x{p.position:02X}", error=f"0x{p.error:02X}",
                           state=f"0x{p.state:02X}", data=p.data.hex())
            results.append(row)
    return {"events": results, "rejected": decoder.rejected,
            "ignored": decoder.ignored, "incomplete_bytes": decoder.pending}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--hex", metavar="BYTES", help="one captured packet")
    source.add_argument("--file", type=Path, help="plain TX:/RX: hex lines")
    args = parser.parse_args(argv)
    try:
        lines = [args.hex] if args.hex is not None else args.file.read_text().splitlines()
        result = inspect(lines)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))
    return 0 if result["events"] and not result["rejected"] and not result["incomplete_bytes"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
