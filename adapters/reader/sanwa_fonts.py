"""Sanwa bitmap font loader for the compact font pack or original dumps.

The packaged font file is NOT executable printer firmware. Original dump
loading remains available for research and pixel-identical comparisons.
Unmapped banks and printer behavior must still be verified independently.
"""
# SPDX-License-Identifier: GPL-3.0-only
from functools import lru_cache
import hashlib
import json
import struct
from pathlib import Path
from zipfile import BadZipFile, ZipFile

FLASH_SIZE = 1_048_576
CELL_SIZE = 128
REFERENCE_SHA256 = "98517b360b4dc75e25dcfe755a587ae128c8ac1d50410f22b2718154c2ea33a3"
BANKS = {
    'narrow': ((0x0290, '0123456789'), (0x0301, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'),
               (0x0381, 'abcdefghijklmnopqrstuvwxyz')),
    'wide': ((0x0590, '0123456789'), (0x0981, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'),
             (0x0D81, 'abcdefghijklmnopqrstuvwxyz')),
}
# SHA256 of the concatenated complete 128-byte records of each verified bank.
# They stay identical when all other bytes of the 1 MiB flash are zeroed.
BANK_SHA256 = {
    'narrow': '15bf8d1223eb1cd7e8d2a10919c3769334ea3da027e9944c7a7a31f1944a1d57',
    'wide': '01fe69178bfe6f0a9f14e0340eff65d492576118648b80a6fc55b3502126ac4a',
}
FONT_DIR = Path(__file__).resolve().parent / 'fonts'
PACK_FILE = 'crp-1231br-fonts.bin'
# Hardware originals win over the compact atlas when both exist. Each ROM
# bank resolves independently, so one missing dump can use the packed bank.
FLASH_DUMPS = ('MBM29F800BA.BIN', 'MBM29F800BA(1).BIN')
FLASH_RESEARCH = ('sanwa_latin_only.bin',)
FALLBACK_FILE = 'BIZUDGothic-Regular.ttf'
FONT_SOURCES = ('auto', 'hardware', 'pack', 'fallback')


def _records(flash: bytes, bank: str) -> bytes:
    return b''.join(
        flash[(base + i) * CELL_SIZE:(base + i + 1) * CELL_SIZE]
        for base, letters in BANKS[bank] for i in range(len(letters))
    )


def jis_slot(ch):
    """Candidate JIS X 0208 address mapping, verified by visual samples."""
    if len(ch) != 1:
        return None
    try:
        raw = ch.encode('euc_jp')
    except UnicodeError:
        return None
    if len(raw) != 2 or not all(0xa1 <= v <= 0xfe for v in raw):
        return None
    row, col = (v - 0x80 for v in raw)
    if 0x21 <= row <= 0x28:
        return (row - 0x18) * 128 + ((col >> 5) - 1) * 1024 + (col & 31)
    if 0x30 <= row <= 0x6f:
        return (row - 0x30) * 128 + col
    if 0x70 <= row <= 0x74:
        return (row - 0x48) * 128 + ((col >> 5) - 1) * 1024 + (col & 31)
    return None


class SanwaFlash:
    """Decode known glyph cells without changing firmware offsets or encoding."""

    def __init__(self, flash: bytes):
        if len(flash) != FLASH_SIZE:
            raise ValueError('Sanwa flash must be exactly 1 MiB')
        self._flash = flash
        self.jis_verified_source = hashlib.sha256(flash).hexdigest() == REFERENCE_SHA256
        self.valid_banks = frozenset(
            bank for bank in BANKS
            if hashlib.sha256(_records(flash, bank)).hexdigest() == BANK_SHA256[bank]
        )
        if not self.valid_banks:
            raise ValueError('No verified Sanwa Latin bank found')

    @lru_cache(maxsize=256)
    def glyph(self, ch: str, *, fullwidth: bool = False):
        """Return a 12x24 narrow or 24x24 wide bitmap, or None.

        The physical narrow cells have a 32-bit row: significant pixels lie
        in x=5..15 after whole-row reversal. Cropping a 12-pixel printable
        cell (x=4..15) retains every mapped narrow Latin pixel. The wide
        cells use a 24-pixel row and the established original decoder.
        """
        bank = 'wide' if fullwidth else 'narrow'
        if bank not in self.valid_banks or len(ch) != 1:
            return None
        # Fullwidth Latin and digit codepoints can request the wide bank.
        if fullwidth:
            value = ord(ch)
            if 0xFF10 <= value <= 0xFF19:
                ch = chr(value - 0xFF10 + ord('0'))
            elif 0xFF21 <= value <= 0xFF3A:
                ch = chr(value - 0xFF21 + ord('A'))
            elif 0xFF41 <= value <= 0xFF5A:
                ch = chr(value - 0xFF41 + ord('a'))
        slot = next((base + letters.index(ch) for base, letters in BANKS[bank]
                     if ch in letters), None)
        if slot is None and fullwidth and self.jis_verified_source:
            slot = jis_slot(ch)
        if slot is None:
            return None
        record = self._flash[slot * CELL_SIZE:(slot + 1) * CELL_SIZE]
        width = 24 if fullwidth else 32
        rows = [
            [((record[y*4 + x//8] >> (x%8)) & 1) for x in range(width)][::-1]
            for y in range(24)
        ]
        if not fullwidth:
            rows = [r[4:16] for r in rows]
        return rows if any(any(row) for row in rows) else None


@lru_cache(maxsize=3)
def _load_file(path: str, mtime_ns: int, size: int):
    if size != FLASH_SIZE:
        return None
    try:
        return SanwaFlash(Path(path).read_bytes())
    except (OSError, ValueError):
        return None


def _probe(path, which):
    """Reject invalid assets and never accidentally execute/read ROM as code."""
    try:
        if path.is_symlink():
            return None
        stat = path.stat()
        resolved = str(path.resolve())
    except OSError:
        return None
    packed = _load_packed(resolved, stat.st_mtime_ns, stat.st_size)
    if packed is not None:
        return packed[0 if which == 'flash' else 1]
    if which == 'flash':
        return _load_file(resolved, stat.st_mtime_ns, stat.st_size)
    return _load_resident(resolved, stat.st_mtime_ns, stat.st_size)


def _selected_paths(which, preference, directory):
    if preference not in FONT_SOURCES:
        raise ValueError('unknown Sanwa font source: ' + str(preference))
    if preference == 'fallback':
        return ()
    hardware = (FLASH_DUMPS if which == 'flash' else RESIDENT_DUMPS)
    extra = (FLASH_RESEARCH if which == 'flash' else RESIDENT_RESEARCH)
    if preference == 'hardware':
        filenames = hardware + extra
    elif preference == 'pack':
        filenames = (PACK_FILE,)
    else:
        filenames = hardware + (PACK_FILE,) + extra
    return tuple(directory / name for name in filenames)


def load_font(source=None, *, preference='auto', fonts_dir=None):
    """Find a supplementary-flash glyph bank in priority order.

    Explicit file paths preserve the original test/research API. A deliberate
    preference overrides auto-discovery; 'fallback' suppresses all ROM banks.
    """
    if preference not in FONT_SOURCES:
        raise ValueError('unknown Sanwa font source: ' + str(preference))
    if preference == 'fallback':
        return None
    directory = Path(fonts_dir) if fonts_dir is not None else FONT_DIR
    paths = (Path(source),) if source is not None else _selected_paths('flash', preference, directory)
    for path in paths:
        font = _probe(path, 'flash')
        if font is not None:
            return font
    return None


BR_START, BR_END = 0xF2D6, 0x14106
BR_REGION_SHA256 = '8bf0af601e5f5956f333210630c4852c6a79868669920ff9e4a0c31342222a0b'
RESIDENT_DUMPS = ('crp-1231br-10_ver01.07.epr',)
RESIDENT_RESEARCH = ('sanwa_resident.bin',)


class SanwaResident:
    """Read only the mapped BR font region, accepting original or zero-filled data."""
    def __init__(self, raw):
        if len(raw) != 131072 or hashlib.sha256(raw[BR_START:BR_END]).hexdigest() != BR_REGION_SHA256:
            raise ValueError('Unrecognized BR font region')
        swapped = bytearray(raw[BR_START:BR_END])
        swapped[::2], swapped[1::2] = raw[BR_START+1:BR_END:2], raw[BR_START:BR_END:2]
        self._data = bytes(swapped)

    def _decode(self, offset, height=24, width=12):
        start = offset - BR_START
        if start < 0 or start + height*3 > len(self._data):
            return None
        record = self._data[start:start+height*3]
        return [[(record[y*3+x//8] >> (7-x%8)) & 1 for x in range(width)] for y in range(height)]

    @lru_cache(maxsize=256)
    def glyph(self, ch, *, bold=False):
        try:
            raw = ch.encode('shift_jis')
        except UnicodeError:
            return None
        if len(raw) != 1:
            return None
        code = raw[0]
        if 0xa1 <= code <= 0xdf:
            base = 0x129AE if bold else 0xF31E
            return self._decode(base+(code-0xa1)*72)
        if 0x20 <= code <= 0x7e:
            return self._decode(0x10E66+(code-0x20)*72)
        return None

    def double_digit(self, ch):
        """Available for research; not automatically selected by print commands."""
        if len(ch) == 1 and '0' <= ch <= '9':
            return self._decode(0x13B66+(ord(ch)-48)*144, height=48, width=24)
        return None


@lru_cache(maxsize=3)
def _load_resident(path, mtime_ns, size):
    try:
        if size == 131072:
            return SanwaResident(Path(path).read_bytes())
    except (OSError, ValueError):
        pass
    return None


def load_resident(source=None, *, preference='auto', fonts_dir=None):
    """Find a verified printer-resident glyph bank in priority order."""
    if preference not in FONT_SOURCES:
        raise ValueError('unknown Sanwa font source: ' + str(preference))
    if preference == 'fallback':
        return None
    directory = Path(fonts_dir) if fonts_dir is not None else FONT_DIR
    paths = (Path(source),) if source is not None else _selected_paths('resident', preference, directory)
    for path in paths:
        font = _probe(path, 'resident')
        if font is not None:
            return font
    return None


class _BIZUDGothic:
    """Convert a licensed outline font to fixed 12x24/24x24 printer cells.

    Pillow is optional for the rest of PiNE.LINK, but is necessary to rasterize
    TTF outlines. Render in the exact existing one-bit dot coordinate system.
    """
    def __init__(self, path):
        from PIL import ImageFont
        self.font = ImageFont.truetype(str(path), 24)

    @lru_cache(maxsize=512)
    def glyph(self, ch, *, fullwidth=False):
        if len(ch) != 1 or ord(ch) < 0x20:
            return None
        from PIL import Image, ImageDraw
        width = 24 if fullwidth else 12
        cell = Image.new('L', (width, 24), 0)
        # Default baseline preserves Japanese lower punctuation positions.
        ImageDraw.Draw(cell).text((0, 0), ch, font=self.font, fill=255)
        pixels = cell.load()
        rows = tuple(tuple(int(pixels[x, y] >= 128) for x in range(width))
                     for y in range(24))
        return rows if any(any(row) for row in rows) else None


@lru_cache(maxsize=4)
def _open_fallback(path, mtime_ns, size):
    if not (100 <= size <= 16_000_000):
        return None
    try:
        return _BIZUDGothic(path)
    except (ImportError, OSError, ValueError, RuntimeError):
        return None


def load_fallback(*, fonts_dir=None):
    """Load the BIZ UD Gothic face if installed and Pillow is available."""
    directory = Path(fonts_dir) if fonts_dir is not None else FONT_DIR
    path = directory / FALLBACK_FILE
    try:
        if path.is_symlink():
            return None
        stat = path.stat()
        return _open_fallback(str(path.resolve()), stat.st_mtime_ns, stat.st_size)
    except OSError:
        return None


# The font atlas container, loader, and mappings were reverse engineered by
# this project. The original Sanwa bitmap glyph pixels remain source-derived,
# NOT independent or clean-room artwork and NOT newly licensed by this project.
# This validated, compressed atlas preserves the byte order of each known font
# record while omitting unrelated executable ROM bytes. The loader expands it
# only into in-memory sparse FONT address spaces, then delegates to the exact
# same glyph decoders used by original firmware loads. No emulator firmware is
# written, patched, or executed. Fixed hashes reject damaged/altered font rows.
PACK_RECORDS = {
    'flash24x32_rows.bin': (666336, 'd61d039fbb7cf8b50eba36a652330bfcbf27b50bc6414810a804e5299a5b8c49'),
    'flash_slot_ids_u16le.bin': (13882, '1646de8d6e74642b267b8c71775e767659c973c5519e11d8b29c553a7d6ab71c'),
    'resident24x24_rows.bin': (20016, 'dd5ce7f194f2db055b83879dc66f78e4caf518e1f4e9f151e6819df5515a55ec'),
}
PACK_MAX_SIZE = 2_000_000


@lru_cache(maxsize=3)
def _load_packed(path: str, mtime_ns: int, size: int):
    """Read verified crp-1231br-fonts.bin; return (flash, resident) or None.

    The input is ZIP-structured despite its .bin extension. A strict name,
    size, digest and source check precedes unpacking to the decoder layout.
    Original dumps are supported separately through the legacy loaders.
    """
    if not 1 <= size <= PACK_MAX_SIZE:
        return None
    try:
        with ZipFile(path) as archive:
            info = {entry.filename: entry for entry in archive.infolist()}
            expected = {'manifest.json', *PACK_RECORDS}
            if len(archive.infolist()) != len(expected) or set(info) != expected:
                return None
            if info['manifest.json'].file_size > 200_000:
                return None
            manifest = json.loads(archive.read('manifest.json'))
            if (manifest.get('magic') != 'PiNE.SANWA.FONT.PACK' or
                    manifest.get('schema_version') != 1 or
                    {entry.get('source'): entry.get('sha256') for entry in manifest.get('sources', [])} !=
                    {'supplementary_flash': REFERENCE_SHA256,
                     'resident_br': 'ac0d07772ea4e22abda376f5eb8ba80d12ecfbfb29421001866ee4e0aabc0d6d'}):
                return None
            data = {}
            for name, (length, digest) in PACK_RECORDS.items():
                if info[name].file_size != length:
                    return None
                block = archive.read(name)
                if len(block) != length or hashlib.sha256(block).hexdigest() != digest:
                    return None
                data[name] = block

        slot_bytes = data['flash_slot_ids_u16le.bin']
        slots = struct.unpack('<' + 'H' * (len(slot_bytes) // 2), slot_bytes)
        if (len(slots) * 96 != len(data['flash24x32_rows.bin']) or
                not all(0 <= slot < FLASH_SIZE // CELL_SIZE for slot in slots) or
                tuple(sorted(set(slots))) != slots):
            return None
        flash_data = bytearray(FLASH_SIZE)
        for index, slot in enumerate(slots):
            start = slot * CELL_SIZE
            flash_data[start:start + 96] = data['flash24x32_rows.bin'][index*96:(index+1)*96]

        # The original constructors validate complete-ROM hash regions. This
        # font-only atlas has no ROM header or executable bytes, so attach its
        # already-verified bitmap regions directly to their decoder objects.
        flash = SanwaFlash.__new__(SanwaFlash)
        flash._flash = bytes(flash_data)
        flash.valid_banks = frozenset(BANKS)
        flash.jis_verified_source = True  # Font records match the researched source.
        resident = SanwaResident.__new__(SanwaResident)
        resident._data = data['resident24x24_rows.bin']
        return flash, resident
    except (OSError, BadZipFile, KeyError, ValueError, TypeError, RuntimeError,
            UnicodeError, struct.error, OverflowError):
        return None


# A reproducible glyph atlas allows the OFL BIZ font to work even in the
# stdlib-only PiNE.LINK runtime (without Pillow installed on the user's PC).
# The TTF is optional; its source, SHA-256 and OFL attribution are in
# fonts/README.md. Only the raster cache and license ship by default.
FALLBACK_ATLAS_FILE = 'BIZUDGothic-SJIS.raster'
FALLBACK_ATLAS_SHA256 = 'e367e9fd56e26e2fc62b874ab6a6d2d869fc6d2da5c0432d77d1f69c15fe141c'
FALLBACK_ATLAS_BYTES = 537764
FALLBACK_TTF_SHA256 = 'e267830408f04daf92858d89477f2df8539c05ee4fe597d13ffdcaa7565b519e'


class _BIZAtlas:
    """Pre-rasterized 1-bit Shift-JIS character cells, no Pillow dependency."""
    def __init__(self, raw):
        if (len(raw) != FALLBACK_ATLAS_BYTES or raw[:8] != b'PINEBIZ1' or
                raw[8:40].hex() != FALLBACK_TTF_SHA256 or
                hashlib.sha256(raw).hexdigest() != FALLBACK_ATLAS_SHA256):
            raise ValueError('unrecognized BIZ fallback raster')
        count, = struct.unpack_from('<I',raw,40)
        if count != 7032:
            raise ValueError('unexpected BIZ raster record count')
        pos, prev, chars = 44, -1, {}
        for _ in range(count):
            if pos+5 > len(raw):
                raise ValueError('truncated BIZ fallback raster')
            cp, width = struct.unpack_from('<IB',raw,pos)
            pos += 5
            if cp <= prev or width not in (12,24) or cp > 0x10FFFF:
                raise ValueError('invalid BIZ fallback raster index')
            nbytes=24*((width+7)//8)
            if pos+nbytes > len(raw):
                raise ValueError('truncated BIZ fallback character')
            chars[cp] = (width,raw[pos:pos+nbytes])
            pos += nbytes
            prev=cp
        if pos != len(raw):
            raise ValueError('trailing BIZ raster bytes')
        self._chars=chars

    @lru_cache(maxsize=512)
    def glyph(self, ch, *, fullwidth=False):
        if len(ch) != 1:
            return None
        match=self._chars.get(ord(ch))
        width = 24 if fullwidth else 12
        if match is None or match[0] != width:
            return None
        bits=match[1]
        stride=(width+7)//8
        return tuple(tuple(int(bool(bits[y*stride+x//8] & (128 >> (x%8))))
                           for x in range(width)) for y in range(24))


@lru_cache(maxsize=4)
def _load_atlas(path, mtime_ns, size):
    if not 100 <= size <= 1_000_000:
        return None
    try:
        with ZipFile(path) as z:
            names={i.filename:i for i in z.infolist()}
            if len(z.infolist()) != 2 or set(names) != {'manifest.json','sjis-24px.bin'}:
                return None
            if (names['manifest.json'].file_size > 4096 or
                    names['sjis-24px.bin'].file_size != FALLBACK_ATLAS_BYTES):
                return None
            meta=json.loads(z.read('manifest.json'))
            if (meta.get('magic') != 'PiNE.BIZUDGOTHIC.SJIS.ATLAS' or
                    meta.get('version') != 1 or
                    meta.get('font_sha256') != FALLBACK_TTF_SHA256 or
                    meta.get('raster_sha256') != FALLBACK_ATLAS_SHA256):
                return None
            return _BIZAtlas(z.read('sjis-24px.bin'))
    except (OSError, BadZipFile, KeyError, ValueError, TypeError,
            RuntimeError, OverflowError, struct.error, UnicodeError):
        return None


# Preserve the older TTF-only loader for custom research directories.
_load_ttf_fallback = load_fallback


def load_fallback(*, fonts_dir=None):
    """Prefer a verified BIZ outline-derived atlas; use TTF if cache is absent.

    The atlas is packaged for platforms without Pillow and is constrained to
    exactly the Shift-JIS character set that the Cobra printer can emit.
    """
    directory = Path(fonts_dir) if fonts_dir is not None else FONT_DIR
    atlas_path = directory / FALLBACK_ATLAS_FILE
    try:
        if not atlas_path.is_symlink():
            stat=atlas_path.stat()
            atlas=_load_atlas(str(atlas_path.resolve()),stat.st_mtime_ns,stat.st_size)
            if atlas is not None:
                # If somebody swaps in a different TTF, don't silently use
                # glyphs derived from an unrelated build of that font.
                ttf=directory/FALLBACK_FILE
                if not ttf.is_file() or _matching_ttf(ttf):
                    return atlas
    except OSError:
        pass
    return _load_ttf_fallback(fonts_dir=fonts_dir)


@lru_cache(maxsize=4)
def _matching_ttf_by_stat(path, mtime_ns, size):
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest() == FALLBACK_TTF_SHA256
    except OSError:
        return False


def _matching_ttf(path):
    if path.is_symlink():
        return False
    st=path.stat()
    return _matching_ttf_by_stat(str(path.resolve()),st.st_mtime_ns,st.st_size)
