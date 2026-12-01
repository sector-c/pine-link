"""EXPERIMENTAL: pack a fully linked MIPS-I test executable as PS2 IOP IRX.

Constrained to owned disposable ABI tests; never patch an original ISO.
Handles R_MIPS_32, R_MIPS_26, R_MIPS_HI16 and R_MIPS_LO16 from one
linked ELF only. It is NOT a replacement for the full PS2SDK srxfixup,
and global-data relocations have NOT been production-qualified.
"""
import struct
from pathlib import Path
import sys

U16=lambda x: struct.pack('<H',x)
U32=lambda x: struct.pack('<I',x)
def align(x,n): return (x+n-1)//n*n

def read_elf(path):
    b=Path(path).read_bytes()
    if b[:7]!=b'\x7fELF\x01\x01\x01' or struct.unpack_from('<HH',b,16)!=(2,8):
        raise ValueError('linked ELF32-MIPS required')
    shoff=struct.unpack_from('<I',b,32)[0]
    n,shentsize,strindex=(
        struct.unpack_from('<H',b,48)[0],
        struct.unpack_from('<H',b,46)[0],
        struct.unpack_from('<H',b,50)[0])
    if shentsize!=40 or shoff+n*40>len(b): raise ValueError('bad sections')
    rows=[]
    for i in range(n):
        name,typ,flags,addr,off,size,link,info,al,entsz=struct.unpack_from('<10I',b,shoff+i*40)
        rows.append(dict(name_off=name,typ=typ,flags=flags,addr=addr,off=off,
                         size=size,link=link,info=info,align=al,entsize=entsz))
    names=rows[strindex]
    shstr=b[names['off']:names['off']+names['size']]
    for row in rows: row['name']=shstr[row['name_off']:].split(b'\0',1)[0].decode()
    return b,rows

def pack(linked,target):
    b,rows=read_elf(linked)
    mem=[r for r in rows if (r['flags']&2) and r['name'] in (
        '.text','.rodata','.data','.got','.bss')]
    if not mem or not any(r['name']=='.text' and r['addr']==0 for r in mem) or not any(
            r['name']=='.bss' for r in mem):
        raise ValueError('unexpected input memory sections')
    if mem!=sorted(mem,key=lambda r:r['addr']): raise ValueError('input memory order')
    bss=next(r for r in mem if r['name']=='.bss')
    data_start=min([r['addr'] for r in mem if r['name'] in ('.data','.got')]
                   or [bss['addr']])
    text=next(r for r in mem if r['name']=='.text')
    if bss['addr']<data_start or bss['addr']+bss['size']>=0x100000:
        raise ValueError('invalid IOP memory layout')
    image=bytearray(bss['addr'])
    for row in mem:
        if row['name']=='.bss': continue
        if row['off']+row['size']>len(b): raise ValueError('out of bounds image')
        image[row['addr']:row['addr']+row['size']]=b[row['off']:row['off']+row['size']]
    # Original Sony IOP loader consumes each HI16 with exactly the next LO16,
    # and does NOTHING for a standalone LO16. Clang/LLD sometimes reuse one
    # LUI with several low-half references, silently aliasing module globals
    # when additional LO16 relocations are left untouched.
    #
    # Emit loader-supported R_MIPS_16 for such standalone LO16 references.
    # This is a research repair for the observed relocation-base displacement,
    # not a general substitute for ps2sdk srxfixup: modules with HIGH-half
    # carry differences across these uses require further rewriting.
    allowed={2,4,5,6}
    relocs={}
    standalone_repairs={}
    for row in rows:
        if row['name'] in ('.rel.text','.rel.rodata','.rel.data','.rel.got'):
            if row['size']%8:raise ValueError('non-ELF32 relocation section')
            source=[]
            for i in range(row['off'],row['off']+row['size'],8):
                addr,info=struct.unpack_from('<II',b,i)
                typ=info&0xff
                if typ not in allowed or addr%4 or addr>=len(image):
                    raise ValueError('unsupported relocation '+hex(typ)+' at '+hex(addr))
                source.append((addr,typ,info>>8))
            source.sort(key=lambda ent:ent[0])
            rel=[]; converted=0; pending_hi=None
            for i,(addr,typ,sym) in enumerate(source):
                if typ==5:
                    if pending_hi is not None:
                        raise ValueError('unpaired MIPS HI16 at '+hex(pending_hi))
                    if i+1==len(source) or source[i+1][1]!=6 or source[i+1][2]!=sym:
                        raise ValueError('HI16 without immediately adjacent LO16 of same symbol')
                    pending_hi=addr
                elif typ==6:
                    if pending_hi is not None:
                        pending_hi=None
                    else:
                        typ=1
                        converted+=1
                rel.append((addr,typ))
            if pending_hi is not None:
                raise ValueError('unpaired final HI16 at '+hex(pending_hi))
            standalone_repairs[row['name']]=converted
            relocs[row['name']]=rel
    names=['','.iopmod',*[r['name'] for r in mem],
           *[n for n in ('.rel.text','.rel.rodata','.rel.data','.rel.got') if n in relocs],
           '.shstrtab','.symtab','.strtab']
    positions={}; strtab=b''
    for name in names:positions[name]=len(strtab);strtab+=name.encode()+b'\0'
    idx={name:i for i,name in enumerate(names)}
    hdr=52;phoff=hdr;phnum=2;phbytes=32*phnum
    mod=(U32(data_start)+U32(struct.unpack_from('<I',b,24)[0])+
         U32(data_start+0x8000)+U32(text['size'])+
         U32(bss['addr']-text['size'])+U32(bss['size'])+
         U16(0x0101)+b'PDI1394\0')
    modoff=align(hdr+phbytes,4)
    imgoff=align(modoff+len(mod),16)
    cursor=align(imgoff+len(image),4)
    outputs={}
    for name in names:
        if name.startswith('.rel.'):
            blob=b''.join(U32(addr)+U32(t) for addr,t in relocs[name])
            outputs[name]=(cursor,blob);cursor=align(cursor+len(blob),4)
    shstroff=cursor;cursor=align(cursor+len(strtab),4)
    symoff=cursor;null_sym=b'\0'*16;cursor=align(cursor+16,4)
    stroff=cursor;cursor=align(cursor+1,4)
    shoff=cursor;cursor+=len(names)*40
    out=bytearray(cursor)
    out[:16]=b'\x7fELF\x01\x01\x01'+b'\0'*9
    struct.pack_into('<HHIIIIIHHHHHH',out,16,0xff80,8,1,0,52,shoff,1,
                     52,32,2,40,len(names),idx['.shstrtab'])
    struct.pack_into('<8I',out,phoff,0x70000080,modoff,0,0,len(mod),0,4,4)
    struct.pack_into('<8I',out,phoff+32,1,imgoff,0,0,
                     len(image),bss['addr']+bss['size'],7,16)
    out[modoff:modoff+len(mod)]=mod
    out[imgoff:imgoff+len(image)]=image
    for off,blob in outputs.values():out[off:off+len(blob)]=blob
    out[shstroff:shstroff+len(strtab)]=strtab
    out[symoff:symoff+len(null_sym)]=null_sym
    out[stroff]=0
    def sh(name,typ,flags,addr,off,size,link=0,info=0,align_to=4,entsz=0):
        i=idx[name]
        struct.pack_into('<10I',out,shoff+i*40,positions[name],typ,flags,addr,
                         off,size,link,info,align_to,entsz)
    sh('.iopmod',0x70000080,0,0,modoff,len(mod))
    for row in mem:
        off=0 if row['name']=='.bss' else imgoff+row['addr']
        sh(row['name'],8 if row['name']=='.bss' else 1,row['flags']&7,
           row['addr'],off,row['size'],align_to=max(row['align'],1))
    for name,(offset,blob) in outputs.items():
        target_name=name.replace('.rel','')
        sh(name,9,0,0,offset,len(blob),idx['.symtab'],idx[target_name],4,8)
    sh('.shstrtab',3,0,0,shstroff,len(strtab),align_to=1)
    sh('.symtab',2,0,0,symoff,16,idx['.strtab'],0,4,16)
    sh('.strtab',3,0,0,stroff,1,align_to=1)
    Path(target).write_bytes(out)
    return {'bytes':len(out),'image':len(image),'bss':bss['size'],
            'sections':names,'relocs':{k:len(v) for k,v in relocs.items()},
            'standalone_lo16_repaired':standalone_repairs}

if __name__=='__main__':
    import json
    if len(sys.argv)!=3:
        raise SystemExit('usage: pack_irx_experiment.py input.elf output.IRX')
    print(json.dumps(pack(*sys.argv[1:]),indent=2))
