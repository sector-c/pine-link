#!/usr/bin/env python3
"""Read-only static verification of GT3 PBPX-95503 v1.10 research anchors."""
import argparse, functools, hashlib, json, operator, struct, zlib
from pathlib import Path

EXPECTED = {0x00100008:0x3C020035,0x00100048:0x248479F0,0x0026E5D0:0x2453B140,0x0026E648:0x0C09BC18,0x0026E9FC:0x240A03E0,0x0026EA00:0x0C0A22DA,0x0022D050:0x2484F140,0x0022D054:0x24A5ED40,0x0022D058:0x2406007C,0x0022D05C:0x0C09BA4E,0x0022D144:0x24449910,0x0022D148:0x2463ED40,0x0022D158:0x246503E0,0x0022D200:0x24439CF0}
IOP = {0x2d4:0x3c054d49,0x2d8:0x34a54650,0x344:0x3c055349,0x348:0x34a54650,0x8f0:0x3c054557,0x8f4:0x34a54650,0x3b0:0x240603e0,0x480:0x2406007c}
FILES = ['SYSTEM.CNF','PBPX_955.03','CORE.GT3','PDI1394.IRX','ILINK.IRX','LIBPDI.IRX','IOPRP224.IMG']
def main():
    ap=argparse.ArgumentParser(description=__doc__); ap.add_argument('directory',type=Path); a=ap.parse_args(); f={n:(a.directory/n).read_bytes() for n in FILES}
    raw=f['CORE.GT3']; flags,n=struct.unpack_from('<HI',raw); body=zlib.decompress(raw[6:],-15); assert len(body)==n
    pos=0; key=[]
    for _ in range(2):
        k,=struct.unpack_from('<H',body,pos); pos+=2; key.append(int.from_bytes(body[pos:pos+k],'big')); pos+=k
    payload=body[pos:]; signed=pow(key[1],66001,key[0])==int.from_bytes(hashlib.sha512(payload).digest(),'big'); assert signed
    count,entry=struct.unpack_from('<II',payload); assert count==1 and entry==0x100008
    base,size=struct.unpack_from('<II',payload,8); image=payload[16:]; assert base==0x100000 and len(image)==size==0x2531e3
    boot=f['PBPX_955.03']; crc=functools.reduce(operator.xor,(x[0] for x in struct.iter_unpack('<I',boot[:len(boot)//4*4])),0); assert crc==0x8aa991b0
    cnf=f['SYSTEM.CNF'].decode(); assert 'PBPX_955.03' in cnf and '1.10' in cnf
    def checks(buf, expected, offset):
        out={}
        for addr,w in expected.items():
            actual,=struct.unpack_from('<I',buf,addr+offset); out[f'0x{addr:08X}']={'actual':f'0x{actual:08X}','expected':f'0x{w:08X}','match':actual==w}
        return out
    ee=checks(image,EXPECTED,-base); iop=checks(f['PDI1394.IRX'],IOP,0xa0)
    result={'identity':'PBPX-95503 / 1.10','bootstrap_word_xor':f'{crc:08X}','core':{'flags':hex(flags),'signature_verified':signed,'inflated_bytes':n,'entry':hex(entry),'load_address':hex(base),'image_size':size},'sha256':{k:hashlib.sha256(v).hexdigest() for k,v in f.items()},'ee_anchors':ee,'iop_text_relative_anchors':iop,'all_anchors_match':all(x['match'] for x in [*ee.values(),*iop.values()]),'scope':'Static only; no emulator interaction; not a runtime protocol.'}
    print(json.dumps(result,indent=2)); return 0 if result['all_anchors_match'] else 1
if __name__=='__main__': raise SystemExit(main())
