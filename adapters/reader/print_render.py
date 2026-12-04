"""PiNE.Print: bounded Cobra C1231LR print-job PNG preview generator.

Only completed cta-print-job-v2 captures are drawn. The preview's 640x1016
CR80 aspect ratio, print origin and logical glyph pitch are NOT calibrated
printer measurements. No third-party library is required for white fallback.
The card background is the pre-rendered PNG of the assigned design (same
name as its SVG, 640x1016), decoded with the standard library so it works on
a plain Windows Python. The SVG is the editable source. It is rendered only
when a design has no PNG, which needs the optional CairoSVG + Pillow. Unsafe
SVG references are rejected instead of fetching external resources.
"""
# SPDX-License-Identifier: GPL-3.0-only
import io
from dataclasses import dataclass
import re
import struct
import zlib
from xml.etree import ElementTree

from .card_layout import CardLayout
from .card_inventory import valid_saved_name
from .sanwa_fonts import FONT_SOURCES, load_font, load_resident, load_fallback

WIDTH, HEIGHT = 640, 1016
ASCII, FULL = 12, 24
LEUCO_BLUE = (48, 67, 120)
BLACK = (0, 0, 0)


@dataclass(frozen=True)
class PrintGeometry:
    """Provisional physical geometry; the original CRP-1231LR pitch/origin is unverified."""
    width: int = 312
    height: int = 560
    line_pitch: int = 28
    # Card-template calibration: move the entire printer raster 7 output px
    # left from the original 89 px estimate. On the bundled CR80 designs the
    # five recorded 24-dot progression circles previously overran the box by
    # 4 px; at 82 px they have approximately equal left/right margins.
    # This remains a *preview* alignment, not a measured hardware offset.
    origin_x: int = 82
    origin_y: int = 93
    scale: float = 640 / (53.98 * 8)

    def __post_init__(self):
        if (not all(type(v) is int for v in (self.width, self.height, self.line_pitch, self.origin_x, self.origin_y))
                or not 24 <= self.width <= 1024 or not 24 <= self.height <= 1024
                or not 24 <= self.line_pitch <= 64 or not 0 < self.scale <= 4
                or not -WIDTH <= self.origin_x <= WIDTH or not -HEIGHT <= self.origin_y <= HEIGHT):
            raise ValueError("invalid printer geometry")


DEFAULT_GEOMETRY = PrintGeometry()
MAX_PASSES, MAX_OPS = 64, 16384

# Built-in 5x7 text: no mandatory installed fonts or native image codecs.
# C1231LR's actual 0x7A uploaded glyphs use their original 24x24 bitmap.
FONT = {
'A':('01110','10001','10001','11111','10001','10001','10001'),
'B':('11110','10001','10001','11110','10001','10001','11110'),
'C':('01111','10000','10000','10000','10000','10000','01111'),
'D':('11110','10001','10001','10001','10001','10001','11110'),
'E':('11111','10000','10000','11110','10000','10000','11111'),
'F':('11111','10000','10000','11110','10000','10000','10000'),
'G':('01111','10000','10000','10111','10001','10001','01111'),
'H':('10001','10001','10001','11111','10001','10001','10001'),
'I':('11111','00100','00100','00100','00100','00100','11111'),
'J':('00111','00010','00010','00010','10010','10010','01100'),
'K':('10001','10010','10100','11000','10100','10010','10001'),
'L':('10000','10000','10000','10000','10000','10000','11111'),
'M':('10001','11011','10101','10101','10001','10001','10001'),
'N':('10001','11001','10101','10011','10001','10001','10001'),
'O':('01110','10001','10001','10001','10001','10001','01110'),
'P':('11110','10001','10001','11110','10000','10000','10000'),
'Q':('01110','10001','10001','10001','10101','10010','01101'),
'R':('11110','10001','10001','11110','10100','10010','10001'),
'S':('01111','10000','10000','01110','00001','00001','11110'),
'T':('11111','00100','00100','00100','00100','00100','00100'),
'U':('10001','10001','10001','10001','10001','10001','01110'),
'V':('10001','10001','10001','10001','10001','01010','00100'),
'W':('10001','10001','10001','10101','10101','10101','01010'),
'X':('10001','10001','01010','00100','01010','10001','10001'),
'Y':('10001','10001','01010','00100','00100','00100','00100'),
'Z':('11111','00001','00010','00100','01000','10000','11111'),
'0':('01110','10001','10011','10101','11001','10001','01110'),
'1':('00100','01100','00100','00100','00100','00100','01110'),
'2':('01110','10001','00001','00010','00100','01000','11111'),
'3':('11110','00001','00001','01110','00001','00001','11110'),
'4':('00010','00110','01010','10010','11111','00010','00010'),
'5':('11111','10000','10000','11110','00001','00001','11110'),
'6':('01111','10000','10000','11110','10001','10001','01110'),
'7':('11111','00001','00010','00100','01000','01000','01000'),
'8':('01110','10001','10001','01110','10001','10001','01110'),
'9':('01110','10001','10001','01111','00001','00001','11110'),
'-':('00000','00000','00000','11111','00000','00000','00000'),
'.':('00000','00000','00000','00000','00000','01100','01100'),
':':('00000','01100','01100','00000','01100','01100','00000'),
'/':('00001','00001','00010','00100','01000','10000','10000'),
'+':('00000','00100','00100','11111','00100','00100','00000'),
'!':('00100','00100','00100','00100','00100','00000','00100'),
'?':('01110','10001','00001','00010','00100','00000','00100'),
'_':('00000','00000','00000','00000','00000','00000','11111'),
'(':('00010','00100','01000','01000','01000','00100','00010'),
')':('01000','00100','00010','00010','00010','00100','01000'),
' ':('00000',)*7,
}


def _png(rgb):
    """Encode a complete RGB image losslessly using only the stdlib."""
    expected = WIDTH * HEIGHT * 3
    if len(rgb) != expected:
        raise ValueError('wrong preview raster size')
    stride = WIDTH * 3
    payload = zlib.compress(b''.join(
        b'\x00' + rgb[offset:offset+stride]
        for offset in range(0, expected, stride)), level=6)

    def chunk(kind, data):
        return (struct.pack('>I',len(data)) + kind + data +
                struct.pack('>I',zlib.crc32(kind+data)&0xffffffff))

    return (b'\x89PNG\r\n\x1a\n' +
            chunk(b'IHDR', struct.pack('>IIBBBBB',WIDTH,HEIGHT,8,2,0,0,0)) +
            chunk(b'IDAT',payload) + chunk(b'IEND',b''))


def _safe_svg(source):
    """Ban external SVG resources, scripts and embedded objects before render."""
    if len(source)>4194304 or b'<!DOCTYPE' in source.upper() or b'<!ENTITY' in source.upper():
        raise ValueError('unsafe SVG declaration')
    root=ElementTree.fromstring(source)
    if root.tag!='{http://www.w3.org/2000/svg}svg':
        raise ValueError('not a standalone SVG')
    forbidden={'script','foreignObject','image','iframe','object','embed','audio','video'}
    external=re.compile(r'url\s*\(\s*(?![\'\"]?#)',re.I)
    for node in root.iter():
        local=node.tag.rsplit('}',1)[-1] if isinstance(node.tag,str) else ''
        if local in forbidden:
            raise ValueError('forbidden SVG element')
        for key,value in node.attrib.items():
            attribute=key.rsplit('}',1)[-1].lower()
            if attribute in ('href','src') and not value.startswith('#'):
                raise ValueError('external SVG reference')
            if external.search(value) or '@import' in value.lower() or '@font-face' in value.lower():
                raise ValueError('external SVG stylesheet')
        if node.text and (external.search(node.text) or '@import' in node.text.lower() or
                          '@font-face' in node.text.lower()):
            raise ValueError('external SVG stylesheet')
    return source


_SVG_WARNED=False
MAX_PNG_BYTES = 8388608


def _warn_missing_svg_libraries():
    """Say once why a card with an assigned design printed on plain white."""
    global _SVG_WARNED
    if not _SVG_WARNED:
        _SVG_WARNED=True
        print('PINE.PRINT card art skipped: the design has no pre-rendered PNG next to it '
              '(640x1016, same name as the SVG), and its SVG could not be rendered '
              '(CairoSVG not installed: "pip install -r requirements-optional.txt")',
              flush=True)


def _paeth(a, b, c):
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def _decode_png(data):
    """Standard-library decoder for the bundled card art: exactly WIDTHxHEIGHT,
    8-bit RGB or RGBA, not interlaced. RGBA is composited over white.
    Anything else raises ValueError."""
    if len(data) > MAX_PNG_BYTES or data[:8] != b'\x89PNG\r\n\x1a\n':
        raise ValueError('not a bounded PNG')
    pos, header, idat, ended = 8, None, [], False
    while pos + 12 <= len(data):
        length, kind = struct.unpack_from('>I4s', data, pos)
        end = pos + 12 + length
        if length > MAX_PNG_BYTES or end > len(data):
            raise ValueError('truncated or oversized PNG chunk')
        body = data[pos + 8:pos + 8 + length]
        crc, = struct.unpack_from('>I', data, pos + 8 + length)
        if zlib.crc32(kind + body) & 0xffffffff != crc:
            raise ValueError('corrupt PNG chunk checksum')
        pos = end
        if kind == b'IHDR':
            if header is not None or pos != 33 or len(body) != 13:
                raise ValueError('invalid PNG header')
            header = struct.unpack('>IIBBBBB', body)
        elif kind == b'IDAT':
            if header is None:
                raise ValueError('PNG data precedes header')
            idat.append(body)
        elif kind == b'IEND':
            if body or header is None or not idat:
                raise ValueError('invalid PNG end marker')
            ended = True
            break
        elif kind[:1].isupper():
            raise ValueError('unsupported required PNG chunk')
    if not ended or pos != len(data):
        raise ValueError('truncated PNG or trailing content')
    if header is None:
        raise ValueError('PNG without header')
    width, height, depth, colour, _compression, _filter, interlace = header
    if (width, height) != (WIDTH, HEIGHT) or depth != 8 or colour not in (2, 6) or interlace:
        raise ValueError('unsupported card art PNG')
    bpp = 3 if colour == 2 else 4
    stride = WIDTH * bpp
    expected = (stride + 1) * HEIGHT
    inflater = zlib.decompressobj()
    raw = inflater.decompress(b''.join(idat), expected)
    if len(raw) != expected or not inflater.eof or inflater.unused_data:
        raise ValueError('PNG image data has the wrong size or is truncated')
    out = bytearray(stride * HEIGHT)
    prior = bytearray(stride)
    for y in range(HEIGHT):
        kind = raw[y * (stride + 1)]
        line = bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        if kind == 1:
            for i in range(bpp, stride):
                line[i] = (line[i] + line[i - bpp]) & 255
        elif kind == 2:
            line = bytearray((a + b) & 255 for a, b in zip(line, prior))
        elif kind == 3:
            for i in range(stride):
                left = line[i - bpp] if i >= bpp else 0
                line[i] = (line[i] + ((left + prior[i]) >> 1)) & 255
        elif kind == 4:
            for i in range(stride):
                left = line[i - bpp] if i >= bpp else 0
                upleft = prior[i - bpp] if i >= bpp else 0
                line[i] = (line[i] + _paeth(left, prior[i], upleft)) & 255
        elif kind != 0:
            raise ValueError('bad PNG filter')
        out[y * stride:(y + 1) * stride] = line
        prior = line
    if bpp == 3:
        return out
    rgb = bytearray(WIDTH * HEIGHT * 3)
    for i in range(WIDTH * HEIGHT):
        r, g, b, a = out[4 * i:4 * i + 4]
        if a != 255:
            r, g, b = ((v * a + 255 * (255 - a)) // 255 for v in (r, g, b))
        rgb[3 * i:3 * i + 3] = bytes((r, g, b))
    return rgb


def _prerendered(svg_path):
    """The bundled PNG rendering of an SVG design, or None."""
    path = svg_path.with_suffix('.png')
    if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_PNG_BYTES:
        return None
    return bytearray(_decode_png(path.read_bytes()))


def _background(cards,card_name):
    """The design's pre-rendered PNG; otherwise its SVG via CairoSVG; otherwise white."""
    empty=bytearray(b'\xff\xff\xff'*(WIDTH*HEIGHT))
    try:
        layouts=CardLayout(cards)
        entry=layouts.assignment(card_name)
        if entry is None or entry['design'] not in layouts.pool():
            return empty
        path=layouts.design_path(entry['design'])
        if path is None:
            return empty
    except Exception:
        return empty
    # The PNG is the print artwork: same result on every machine, no extra
    # packages. Only a design without a usable PNG (a custom SVG nobody has
    # exported yet, or a damaged PNG) needs the optional SVG renderer.
    try:
        art=_prerendered(path)
    except Exception:
        art=None
    if art is not None:
        return art
    try:
        import cairosvg
        from PIL import Image
        encoded=cairosvg.svg2png(bytestring=_safe_svg(path.read_bytes()),
                                output_width=WIDTH,output_height=HEIGHT,unsafe=False)
        foreground=Image.open(io.BytesIO(encoded)).convert('RGBA')
        back=Image.new('RGBA',(WIDTH,HEIGHT),'white')
        back.alpha_composite(foreground)
        return bytearray(back.convert('RGB').tobytes())
    except Exception:
        # CairoSVG missing (ImportError, or OSError when the native Cairo
        # library is absent, which is usual on Windows), or the SVG failed.
        _warn_missing_svg_libraries()
        return empty


def _bytes(value, maximum):
    if (not isinstance(value,list) or len(value)>maximum or
            any(type(v) is not int or v<0 or v>255 for v in value)):
        raise ValueError('invalid printer byte sequence')
    return bytes(value)


def _fonts(source):
    if not isinstance(source,dict) or len(source)>256:
        raise ValueError('invalid font snapshot')
    fonts={}
    for key,value in source.items():
        if (not isinstance(key,str) or not key.isascii() or
                not key.isdecimal() or int(key)>255 or str(int(key))!=key):
            raise ValueError('invalid font slot')
        raw=_bytes(value,72)
        if len(raw)!=72:
            raise ValueError('invalid uploaded 24x24 printer glyph')
        fonts[int(key)]=raw
    return fonts


class _Raster:
    """Temporary one-bit printer buffer in native dots, independent of card art."""
    def __init__(self, geometry):
        self.width, self.height = geometry.width, geometry.height
        self.dots = bytearray(self.width * self.height)

    def clear(self):
        self.dots[:] = bytes(len(self.dots))


def _rect(image,x,y,w,h):
    x1,y1=max(0,x),max(0,y)
    x2,y2=min(image.width,x+w),min(image.height,y+h)
    if x1>=x2 or y1>=y2:
        return
    row=b'\x01'*(x2-x1)
    for yy in range(y1,y2):
        pos=yy*image.width+x1
        image.dots[pos:pos+len(row)]=row


def _conditions(raw):
    """Documented prefix: medium, overwrite/overprint, font, coordinates.

    Later bytes are kept in the capture; their meaning is not assumed.
    Older jobs without 0x78 metadata retain the black/overprint default.
    Rotated/unknown coordinate modes are rejected until qualified.
    """
    if raw is None:
        return BLACK, True, False
    data = _bytes(raw, 64)
    if len(data) < 4 or any(v not in (0x30, 0x31) for v in data[1:3]):
        raise ValueError('unsupported printer conditions')
    if data[3] != 0x30:
        raise ValueError('only standard printer coordinates are implemented')
    return (LEUCO_BLUE if data[0] == 0x37 else BLACK,
            data[1] == 0x31, data[2] == 0x31)


def _composite(image, base, raster, geometry, color, overprint):
    # Overwrite removes the prior thermal layer, never the SVG card artwork.
    # Overprint adds ink to the existing layer. These are digital approximations
    # of the physical media, not a thermal-chemistry simulation.
    if not overprint:
        image[:] = base
    ink = bytes(color)
    # Each native dot maps to an integer output interval, with no antialiasing.
    xs = [geometry.origin_x + round(x*geometry.scale) for x in range(raster.width+1)]
    ys = [geometry.origin_y + round(y*geometry.scale) for y in range(raster.height+1)]
    for y in range(raster.height):
        top, bottom = max(0,ys[y]), min(HEIGHT,ys[y+1])
        if top >= bottom:
            continue
        row = raster.dots[y*raster.width:(y+1)*raster.width]
        x = 0
        while x < raster.width:
            if not row[x]:
                x += 1
                continue
            end = x+1
            while end < raster.width and row[end]:
                end += 1
            left,right=max(0,xs[x]),min(WIDTH,xs[end])
            if left < right:
                pixels=ink*(right-left)
                for yy in range(top,bottom):
                    pos=(yy*WIDTH+left)*3
                    image[pos:pos+len(pixels)]=pixels
            x=end


def _missing(image,x,y,w,h):
    _rect(image,x,y,w,1)
    _rect(image,x,y+h-1,w,1)
    _rect(image,x,y,1,h)
    _rect(image,x+w-1,y,1,h)


def _bitmap(image,packed,x,y,sx,sy):
    for yy in range(24):
        for xx in range(24):
            if packed[yy*3+(xx//8)] & (128>>(xx%8)):
                _rect(image,x+xx*sx,y+yy*sy,sx,sy)


def _text(image,char,x,y,sx,sy,advance,flash=None,resident=None,bold=False,fallback=None):
    w,h=advance*sx,FULL*sy
    if char in (' ','\u3000'):
        return
    # The manual selects halfwidth weight. The exact original controller's
    # standard bank selection is still experimental. Prefer the recovered
    # resident heavy bank when explicitly requested, otherwise narrow flash.
    rom=resident.glyph(char,bold=True) if bold and resident is not None and advance==ASCII else None
    if rom is None and flash is not None:
        rom=flash.glyph(char,fullwidth=(advance==FULL))
    if rom is None and resident is not None and advance==ASCII:
        rom=resident.glyph(char,bold=bold)
    if rom is None and fallback is not None:
        # Font outline rasterization occurs only when no mapped original glyph
        # exists, or when the user explicitly chooses the fallback source.
        rom = fallback.glyph(char, fullwidth=(advance == FULL))
    if rom is not None:
        for yy,row in enumerate(rom):
            for xx,bit in enumerate(row):
                if bit:
                    _rect(image,x+xx*sx,y+yy*sy,sx,sy)
        return
    # U+2502 is the only valid double-byte Shift-JIS printable character
    # not inked by either the verified font pack or bundled BIZ fallback.
    # Use a simple center rule instead of the generic missing-glyph square.
    # This is a compatibility substitute, NOT a recovered Sanwa glyph.
    if char == '│' and advance == FULL:
        _rect(image,x+11*sx,y,2*sx,FULL*sy)
        return
    matrix=FONT.get(char.upper()) if len(char)==1 else None
    if matrix is None:
        _missing(image,x+2,y+2,max(2,w-4),max(2,h-4))
        return
    dx=max(1,w//7)
    dy=max(1,h//9)
    left=x+(w-5*dx)//2
    top=y+(h-7*dy)//2
    for gy,row in enumerate(matrix):
        for gx,value in enumerate(row):
            if value=='1':
                _rect(image,left+gx*dx,top+gy*dy,dx,dy)


def render_job_png(record, *, cards=None, card_name=None, sanwa_flash=None, sanwa_resident=None,
                   font_source='auto', fonts_dir=None, geometry=DEFAULT_GEOMETRY):
    """Model checked 0x7C data; return PNG bytes without touching card tracks."""
    if not isinstance(record,dict) or record.get('schema')!='cta-print-job-v2':
        raise ValueError('unsupported print job')
    passes=record.get('passes')
    if not isinstance(passes,list) or len(passes)>MAX_PASSES:
        raise ValueError('invalid completed print job')
    if cards is not None and not valid_saved_name(card_name):
        raise ValueError('invalid saved card name')
    image=_background(cards,card_name) if cards is not None else bytearray(
        b'\xff\xff\xff'*(WIDTH*HEIGHT))
    # Auto-discovery: verified originals (each independent font bank), then
    # packed glyph atlas, then the OFL-licensed BIZ UD Gothic fallback.
    # A source choice intentionally bypasses higher priority resources.
    if font_source not in FONT_SOURCES:
        raise ValueError('invalid font_source')
    flash=load_font(sanwa_flash, preference=font_source, fonts_dir=fonts_dir)
    resident=load_resident(sanwa_resident, preference=font_source, fonts_dir=fonts_dir)
    fallback=load_fallback(fonts_dir=fonts_dir)
    if not isinstance(geometry,PrintGeometry):
        raise ValueError('invalid printer geometry')
    base=bytes(image)
    raster=_Raster(geometry)
    ops=0
    for index, entry in enumerate(passes):
        if (not isinstance(entry,dict) or entry.get('mode') not in ('0','1') or
                entry.get('bufferControl') not in ('0','1') or
                type(entry.get('offset')) is not int or not 0<=entry['offset']<=255):
            raise ValueError('invalid print pass controls')
        data=_bytes(entry.get('data'),4096)
        fonts=_fonts(entry.get('glyphs',{}))
        offset=entry['offset']
        # Legacy offset 0 is treated as line 1. The documented range is 1..20.
        if offset > 20:
            raise ValueError('starting line outside standard coordinates')
        _, _, bold = _conditions(entry.get('printConditionsRaw'))
        if entry['bufferControl']=='0':
            raster.clear()
        x,y=0, (max(1,offset)-1)*geometry.line_pitch
        sx=sy=1
        # A line retains the tallest emitted cell even after a size reset.
        line_height=1
        i=0
        while i<len(data):
            if ops>=MAX_OPS:
                raise ValueError('printer operation limit reached')
            code=data[i]
            i+=1
            if code==0x0d:
                x,y=0,y+geometry.line_pitch*line_height
                line_height=1
                continue
            if code==0x11:
                sx,sy=1,2  # known manufacturer height-only mode
                continue
            if code==0x14:
                sx=sy=1
                continue
            if code==0x1b:
                if i>=len(data):
                    raise ValueError('truncated printer ESC')
                sub=data[i]
                i+=1
                if sub==0x73:
                    if i+2>len(data):
                        raise ValueError('truncated ESC s scale')
                    yy,xx=data[i]-48,data[i+1]-48
                    i+=2
                    if not 1<=xx<=4 or not 1<=yy<=4:
                        raise ValueError('unsupported ESC s scale')
                    sx,sy=xx,yy
                    continue
                if sub!=0x67 or i>=len(data):
                    raise ValueError('unknown printer ESC command')
                slot=data[i]
                i+=1
                bitmap=fonts.get(slot)
                if bitmap is None:
                    _missing(raster,x,y,FULL*sx,FULL*sy)
                else:
                    _bitmap(raster,bitmap,x,y,sx,sy)
                line_height=max(line_height,sy)
                x+=FULL*sx
                ops+=1
                continue
            if code==0 and i==len(data):
                break  # optional terminal NUL only
            if code<0x20:
                raise ValueError('unsupported printer control')
            if 0x20<=code<=0x7e or 0xa1<=code<=0xdf:
                raw,advance=bytes((code,)),ASCII
            elif 0x81<=code<=0x9f or 0xe0<=code<=0xfc:
                if i>=len(data):
                    raise ValueError('truncated Shift-JIS character')
                raw,advance=bytes((code,data[i])),FULL
                i+=1
            else:
                raise ValueError('unsupported Shift-JIS lead byte')
            try:
                char=raw.decode('shift_jis','strict')
            except UnicodeDecodeError as exc:
                raise ValueError('invalid printer Shift-JIS sequence') from exc
            _text(raster,char,x,y,sx,sy,advance,flash,resident,bold,fallback)
            line_height=max(line_height,sy)
            x+=advance*sx
            ops+=1
        # Prepared-only requests change the buffer, not the physical card.
        cycle=entry.get('printCycle')
        # A captured cycle is a snapshot of the entire queued raster, so
        # it can contain earlier mode-0 entries when the buffer was retained.
        # Only its final entry triggers the newly completed physical print.
        following=passes[index+1] if index+1<len(passes) else None
        same_cycle=(cycle is not None and isinstance(following,dict) and
                    following.get('printCycle')==cycle)
        if entry['mode']=='0' and not same_cycle:
            color, overprint, _ = _conditions(entry.get('executionConditionsRaw',entry.get('printConditionsRaw')))
            _composite(image,base,raster,geometry,color,overprint)
    return _png(image)
