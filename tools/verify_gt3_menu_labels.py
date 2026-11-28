#!/usr/bin/env python3
"""Verify native menu label literals in the original GT3 USA 1.10 CORE.GT3.

Static evidence only. This tool does not observe a current menu or connect to
an emulator. A literal in the executable is not proof of a live page object.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import zlib

CORE_SHA256 = 'fdcea2aa43231873592adee0fb96499f2e40979e0269191af1eafcf95da12b0b'
EXPECTED = {
    'ar/top': 2, 'ar/connect': 2, 'ar/wait_other': 2,
    'ar/select_course': 1, 'ar/select_class': 1,
    'ar/select_car': 1, 'ar/select_car_2p': 1,
    'menu/arcade.mbl': 1, 'i_link_play': 2, 'i_link_live': 2,
}


def count_labels(image):
    return {label: image.count(label.encode('ascii') + b'\0') for label in EXPECTED}


def verify(raw):
    digest = hashlib.sha256(raw).hexdigest()
    if digest != CORE_SHA256:
        raise ValueError('not the qualified original USA 1.10 CORE.GT3')
    _, size = struct.unpack_from('<HI', raw)
    body = zlib.decompress(raw[6:], -15)
    if len(body) != size:
        raise ValueError('unexpected inflated size')
    pos, key = 0, []
    for _ in range(2):
        n, = struct.unpack_from('<H', body, pos)
        pos += 2
        key.append(int.from_bytes(body[pos:pos+n], 'big'))
        pos += n
    payload = body[pos:]
    if pow(key[1], 66001, key[0]) != int.from_bytes(hashlib.sha512(payload).digest(), 'big'):
        raise ValueError('embedded signature consistency check failed')
    count, entry, base, length = struct.unpack_from('<IIII', payload)
    image = payload[16:]
    if (count, entry, base, length, len(image)) != (1, 0x100008, 0x100000, 2437603, 2437603):
        raise ValueError('unexpected image layout')
    labels = count_labels(image)
    if labels != EXPECTED:
        raise ValueError('menu literal inventory differs')
    return {'revision': 'PBPX-95503 USA 1.10', 'core_sha256': digest,
            'embedded_signature_consistent': True, 'image_bytes': len(image),
            'label_counts': labels, 'runtime_verified': False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('core', type=Path)
    args = parser.parse_args(argv)
    try:
        print(json.dumps(verify(args.core.read_bytes()), indent=2))
    except (OSError, ValueError, struct.error, zlib.error) as exc:
        parser.error(str(exc))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
