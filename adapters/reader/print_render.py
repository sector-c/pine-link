"""PiNE.Print: bounded Cobra C1231LR print-job PNG preview generator.

Only completed cta-print-job-v2 captures are drawn. The preview's 640x1016
CR80 aspect ratio, print origin and logical glyph pitch are NOT calibrated
printer measurements. No third-party library is required for white fallback.
An SVG card background is optional (CairoSVG + Pillow); unsafe references
are rejected instead of fetching external resources.
"""
# SPDX-License-Identifier: GPL-3.0-only
import io
import re
import struct
import zlib
from xml.etree import ElementTree

from .card_layout import CardLayout
from .card_inventory import valid_saved_name

WIDTH, HEIGHT = 640, 1016
SCALE, LINE, ASCII, FULL = 2, 24, 12, 24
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


def _background(cards,card_name):
    """Missing templates and optional libraries always yield plain white."""
    empty=bytearray(b'\xff\xff\xff'*(WIDTH*HEIGHT))
    try:
        layouts=CardLayout(cards)
        entry=layouts.assignment(card_name)
        if entry is None or entry['design'] not in layouts.pool():
            return empty
        path=layouts.designs/entry['design']
        if path.is_symlink():
            return empty
        source=path.read_bytes()
        import cairosvg
        from PIL import Image
        encoded=cairosvg.svg2png(bytestring=_safe_svg(source),
                                output_width=WIDTH,output_height=HEIGHT,unsafe=False)
        foreground=Image.open(io.BytesIO(encoded)).convert('RGBA')
        back=Image.new('RGBA',(WIDTH,HEIGHT),'white')
        back.alpha_composite(foreground)
        return bytearray(back.convert('RGB').tobytes())
    except Exception:
        # Optional SVG libraries raise different parse and native-Cairo
        # exceptions. None may turn an otherwise complete print into a
        # missing PNG; fail over to standard-library white background.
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


def _rect(image,x,y,w,h):
    x1,y1=max(0,x),max(0,y)
    x2,y2=min(WIDTH,x+w),min(HEIGHT,y+h)
    if x1>=x2 or y1>=y2:
        return
    row=b'\x00\x00\x00'*(x2-x1)
    for yy in range(y1,y2):
        pos=(yy*WIDTH+x1)*3
        image[pos:pos+len(row)]=row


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


def _text(image,char,x,y,sx,sy,advance):
    w,h=advance*sx,FULL*sy
    if char in (' ','\u3000'):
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


def render_job_png(record, *, cards=None, card_name=None):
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
    ops=0
    for entry in passes:
        if (not isinstance(entry,dict) or entry.get('mode') not in ('0','1') or
                entry.get('bufferControl') not in ('0','1') or
                type(entry.get('offset')) is not int or not 0<=entry['offset']<=255):
            raise ValueError('invalid print pass controls')
        data=_bytes(entry.get('data'),4096)
        fonts=_fonts(entry.get('glyphs',{}))
        offset=entry['offset']
        x,y=0, (min(offset,20)*LINE*SCALE if offset>1 else 0)
        sx=sy=SCALE
        i=0
        while i<len(data):
            if ops>=MAX_OPS:
                raise ValueError('printer operation limit reached')
            code=data[i]
            i+=1
            if code==0x0d:
                x,y=0,y+LINE*SCALE
                continue
            if code==0x11:
                sx,sy=SCALE,SCALE*2  # known manufacturer height-only mode
                continue
            if code==0x14:
                sx=sy=SCALE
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
                    sx,sy=SCALE*xx,SCALE*yy
                    continue
                if sub!=0x67 or i>=len(data):
                    raise ValueError('unknown printer ESC command')
                slot=data[i]
                i+=1
                bitmap=fonts.get(slot)
                if bitmap is None:
                    _missing(image,x,y,FULL*sx,FULL*sy)
                else:
                    _bitmap(image,bitmap,x,y,sx,sy)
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
            _text(image,char,x,y,sx,sy,advance)
            x+=advance*sx
            ops+=1
    return _png(image)
