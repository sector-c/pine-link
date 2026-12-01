"""Exact GT3 USA 1.10 IOP data-only loader redirect, OFF by default.

The original GT3 command table can load PDI modules through the game's
own sceSifLoadModule, without modifying executable EE instructions. Requires
private PCSX2 HostFs=true and game patch handling; stages ORIGINAL six modules
from the user's own ISO. No production PDI1394 replacement or auto-gameplay.
"""
import argparse
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import zlib

MODULES = ('LIBPDI.IRX','PDICDVD.IRX','PDISPU2.IRX','PDISTR.IRX',
           'PDI1394.IRX','PDIUSB.IRX')
CORE_SHA = 'fdcea2aa43231873592adee0fb96499f2e40979e0269191af1eafcf95da12b0b'
EE_SHA = 'e7a00af1e924711e2441c9c0c00ad3a1f4b3f8b251cafac644a94d059abf3645'
IRX_SHA = '72036438c02856ee2d3a6d01fbc4149b9be2fc3a52abb435717792193c421f3f'
BASE = 0x100000
# (address, retail value, proposed value); ALL THREE are data pointer words.
DATA_EDITS = ((0x308b2c,0x308e08,0x308dc8),    # reboot/system stay on cdrom0:
              (0x308e10,0x308db8,0x352f80),    # PDI-specific prefix 'host:'
              (0x308e28,0x350b40,0x308dc0))    # empty suffix, no ';1'
LITERALS = ((0x308db8,b'cdrom0:\\\0'),
            (0x352f80,b'host:\0'),              # NOT 0x343bb8 ('host:data/')
            (0x308dc0,b'\0'),
            (0x308d28,b'pdi1394.irx\0'))
PNACH = ('// Original GT3 USA 1.10 data-only PDI module loader route\n' +
         ''.join(f'patch=1,EE,{a:08X},word,{new:08X}\n'
                 for a, _old, new in DATA_EDITS))

# Compatibility API for the startup supervisor; retain the same strict
# original-media validations rather than weakening or duplicating them.
GAME_SERIAL = 'PBPX-95503'
GAME_CRC = '8AA991B0'
PATCH_TEXT = PNACH


class DataRouteRejected(ValueError):
    pass


@dataclass(frozen=True)
class IsoEntry:
    name: str
    offset: int
    length: int


def iso_root_members(path):
    """Bounded ISO9660 primary root; reject absent/duplicate/out-of-bounds."""
    path = Path(path)
    count = path.stat().st_size
    with path.open('rb') as stream:
        stream.seek(16*2048)
        pvd = stream.read(2048)
        if len(pvd) != 2048 or pvd[:7] != b'\x01CD001\x01':
            raise DataRouteRejected('ordinary ISO9660 primary volume required')
        root = pvd[156:190]
        if len(root) != 34 or root[0] < 34 or not root[25] & 2:
            raise DataRouteRejected('invalid root directory record')
        lba, size = struct.unpack_from('<I',root,2)[0], struct.unpack_from('<I',root,10)[0]
        if not 0 < size <= 2*1024*1024 or lba*2048+size > count:
            raise DataRouteRejected('invalid root directory extent')
        stream.seek(lba*2048)
        directory = stream.read(size)
    wanted = set((*MODULES,'CORE.GT3','PBPX_955.03'))
    found = {}
    at = 0
    while at < len(directory):
        width = directory[at]
        if width == 0:
            at = (at//2048+1)*2048
            continue
        if width < 34 or at+width > len(directory):
            raise DataRouteRejected('broken ISO directory entry')
        row = directory[at:at+width]
        at += width
        n = row[32]
        if not n or 33+n > width or row[25] & 2:
            continue
        try:
            name = row[33:33+n].decode('ascii').upper().removesuffix(';1')
        except UnicodeDecodeError as exc:
            raise DataRouteRejected('non-ASCII game file') from exc
        if name not in wanted:
            continue
        sector = struct.unpack_from('<I',row,2)[0]
        length = struct.unpack_from('<I',row,10)[0]
        if name in found or not 0 < length < 8*1024*1024 or sector*2048+length > count:
            raise DataRouteRejected('duplicate or out-of-range GT3 file')
        found[name] = IsoEntry(name,sector*2048,length)
    if set(found) != wanted:
        raise DataRouteRejected('incomplete original GT3 IOP module set')
    return found


def read_member(iso, item):
    with open(iso,'rb') as stream:
        stream.seek(item.offset)
        result = stream.read(item.length)
    if len(result) != item.length:
        raise DataRouteRejected('short ISO member read')
    return result


def original_ee_image(blob):
    """Read original compressed CORE.GT3, not an EE memory patch."""
    if type(blob) is not bytes or hashlib.sha256(blob).hexdigest() != CORE_SHA:
        raise DataRouteRejected('unsupported original GT3 USA v1.10 CORE digest')
    try:
        uncompressed = zlib.decompress(blob[6:],-15)
        at = 0
        for _ in range(2):
            width = struct.unpack_from('<H',uncompressed,at)[0]
            at += 2+width
        marker, start, base, length = struct.unpack_from('<4I',uncompressed,at)
        image = uncompressed[at+16:]
    except (zlib.error,struct.error) as exc:
        raise DataRouteRejected('invalid compressed CORE structure') from exc
    if (marker,start,base,length,len(image)) != (1,0x100008,BASE,2437603,2437603):
        raise DataRouteRejected('unexpected GT3 EE layout')
    if hashlib.sha256(image).hexdigest() != EE_SHA:
        raise DataRouteRejected('unexpected GT3 EE image')
    return image


def verify_script(image):
    if type(image) is not bytes or len(image) != 2437603:
        raise DataRouteRejected('exact unpacked original GT3 EE image required')
    for address,original,_new in DATA_EDITS:
        if struct.unpack_from('<I',image,address-BASE)[0] != original:
            raise DataRouteRejected(f'loader table changed at 0x{address:08x}')
    for address,value in LITERALS:
        if image[address-BASE:address-BASE+len(value)] != value:
            raise DataRouteRejected(f'loader literal changed at 0x{address:08x}')
    return DATA_EDITS


def verify_original_pdi1394(blob):
    if (type(blob) is not bytes or len(blob) != 13945 or
            hashlib.sha256(blob).hexdigest() != IRX_SHA or
            blob[:4] != b'\x7fELF' or blob[0x25dc:0x25e3] != b'pdi1394' or
            struct.unpack_from('<I',blob,0x25d8)[0] != 0x101):
        raise DataRouteRejected('unexpected original PDI1394.IRX ABI/content')


LoaderRejected = DataRouteRejected
check_original_irx = verify_original_pdi1394


def verify_iso(iso):
    files = iso_root_members(iso)
    verify_script(original_ee_image(read_member(iso,files['CORE.GT3'])))
    verify_original_pdi1394(read_member(iso,files['PDI1394.IRX']))
    return files


def private_iso_copy(original, target):
    """Never hardlink a writable HostFS alias to the user's original ISO.

    Try a CoW reflink; on unsupported filesystems copy bytes. A separate inode
    protects the original even if the guest attempts to open host:GT3.iso for
    writing. Caller removes the disposable directory after the experiment.
    """
    mode = 'copy'
    before = original.stat()
    with original.open('rb') as src, target.open('xb') as dst:
        try:
            import fcntl
            # Linux FICLONE. Ordinary platforms cleanly fall back to a copy.
            fcntl.ioctl(dst.fileno(), 0x40049409, src.fileno())
            mode = 'reflink'
        except (OSError, ImportError):
            src.seek(0)
            dst.seek(0)
            dst.truncate(0)
            shutil.copyfileobj(src, dst, length=16 * 1024 * 1024)
        dst.flush()
        os.fsync(dst.fileno())
    after = original.stat()
    saved = target.stat()
    if (before.st_dev != after.st_dev or before.st_ino != after.st_ino or
            before.st_mtime_ns != after.st_mtime_ns or
            before.st_size != after.st_size or saved.st_ino == before.st_ino or
            saved.st_dev == before.st_dev and saved.st_ino == before.st_ino or
            saved.st_size != before.st_size):
        raise DataRouteRejected('source ISO changed or private copy is not isolated')
    target.chmod(0o400)
    return mode


def stage_original_modules(iso, destination, *, confirm_disposable=False):
    """Only staging; never changes ISO/profile, launches or writes a guest.

    Use a fresh private disposable profile to opt in to HostFs and patches.
    A distinct ISO inode is mandatory: CoW clone or full copy, never hardlink.
    """
    if confirm_disposable is not True:
        raise DataRouteRejected('explicit disposable authorization required')
    iso = Path(iso).resolve(strict=True)
    dest = Path(destination).resolve()
    if dest.exists() or not iso.is_file():
        raise DataRouteRejected('fresh unused destination and regular ISO required')
    files = verify_iso(iso)  # reject invalid originals before touching filesystem
    dest.mkdir(parents=True,mode=0o700)
    try:
        media = dest/'media'
        media.mkdir(mode=0o700)
        iso_copy_mode = private_iso_copy(iso,media/'GT3.iso')
        for name in MODULES:
            path = media/name
            with path.open('xb') as out:
                out.write(read_member(iso,files[name]))
            path.chmod(0o600)
        patches = dest/'patches'
        patches.mkdir(mode=0o700)
        (patches/'PBPX-95503_8AA991B0.pnach').write_text(PNACH)
        result = {'revision':'PBPX-95503/8AA991B0/1.10',
                  'pdi1394_original_sha256':IRX_SHA,
                  'modules_staged':list(MODULES),
                  'iso_alias':'media/GT3.iso',
                  'iso_copy_mode':iso_copy_mode,
                  'patch':'patches/PBPX-95503_8AA991B0.pnach',
                  'requires':'private PCSX2 profile with HostFs=true and patches enabled',
                  'code_hook_changes':0,
                  'state':'stock external ORIGINAL IOP load; no multiplayer replacement'}
        (dest/'manifest.json').write_text(json.dumps(result,indent=2)+'\n')
        return result
    except BaseException:
        shutil.rmtree(dest)
        raise


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--iso',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--confirm-disposable',action='store_true')
    args = p.parse_args(argv)
    try:
        result = stage_original_modules(args.iso,args.output,
                                        confirm_disposable=args.confirm_disposable)
    except (OSError,ValueError) as exc:
        p.error(str(exc))
    print(json.dumps(result,indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
