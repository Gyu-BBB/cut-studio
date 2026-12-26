"""Read-only ELF dynamic inventory for exact ARM64 wheel native payloads."""
import hashlib,posixpath,re,struct
from pathlib import Path
class Refuse(ValueError):pass
def need(v):
    if not v:raise Refuse('ELF closure refused')
SYS=frozenset(('ld-linux-aarch64.so.1','libc.so.6','libm.so.6','libdl.so.2','libpthread.so.0','librt.so.1','libgcc_s.so.1','libstdc++.so.6','libresolv.so.2','libutil.so.1','libz.so.1'))
ROOTS=('numpy/','numpy.libs/','PIL/','pillow.libs/','psd_tools/','psd_tools.libs/')
XAU_NAME='pillow.libs/libXau-7926f62a.so.6.0.0'
XAU_SHA='53d2e589ef6bc08f5ad0d68ffe6cbd6195c6aff861a7a71a4866ca419271d318'
def exact_entry(name,size,digest,entry,in_file_exec_segment):
    return (name==XAU_NAME and size==134585 and digest==XAU_SHA and entry==3888 and in_file_exec_segment is True)
def elf(data,*,name=None):
    need(len(data)>=64 and data[:7]==b'\x7fELF\x02\x01\x01')
    kind,mach,ver,entry,phoff,shoff,flags,eh,phlen,n,_,_,_=struct.unpack_from('<HHIQQQIHHHHHH',data,16)
    need(kind==3 and mach==183 and ver==1 and eh==64 and phlen==56 and 1<=n<=128 and phoff+56*n<=len(data))
    loads=[];dyn=[];entry_exec=False
    for i in range(n):
        pt,perm,off,va,pa,filesz,memsz,align=struct.unpack_from('<IIQQQQQQ',data,phoff+56*i)
        need(off+filesz<=len(data) and pt!=3)
        if pt==1:
            need(not (perm&3)==3 and filesz<=memsz);loads.append((off,va,filesz))
            if perm&1 and not perm&2 and va<=entry<va+filesz:entry_exec=True
        if pt==2:dyn.append((off,filesz))
    need(entry==0 or exact_entry(name,len(data),hashlib.sha256(data).hexdigest(),entry,entry_exec))
    need(len(dyn)==1 and loads)
    off,size=dyn[0];need(size%16==0 and 16<=size<=1048576)
    tags={}
    for i in range(off,off+size,16):
        t,v=struct.unpack_from('<qQ',data,i)
        if t==0:break
        tags.setdefault(t,[]).append(v)
    else:raise Refuse('unterminated dynamic list')
    need(22 not in tags and not any(v&4 for v in tags.get(30,[])) and len(tags.get(5,[]))==len(tags.get(10,[]))==1)
    addr,length=tags[5][0],tags[10][0]
    options=[off+addr-va for off,va,sz in loads if va<=addr and addr+length<=va+sz];need(len(options)==1 and 0<length<=len(data))
    table=data[options[0]:options[0]+length]
    def string(v):
        need(v<len(table));end=table.find(b'\0',v);need(end>v)
        return table[v:end].decode('ascii')
    names=tuple(string(v) for v in tags.get(1,[]))
    need(all(re.fullmatch(r'[A-Za-z0-9_.+-]+\.so(?:\.[A-Za-z0-9_.+-]+)*',x) for x in names) and len(names)==len(set(names)))
    need(not(15 in tags and 29 in tags) and len(tags.get(15,[]))+len(tags.get(29,[]))<=1)
    rpaths=tuple(x for v in tags.get(15,[])+tags.get(29,[]) for x in string(v).split(':'))
    soname=tuple(string(v) for v in tags.get(14,[]));need(len(soname)<=1)
    return names,rpaths,soname
def closure(native):
    for name,(deps,rpaths,soname) in native.items():
        need(name.startswith(ROOTS))
        roots=[]
        for rp in rpaths:
            # Only normalized paths relative to the object itself, into the
            # exact wheel-selected package directories; no external search.
            need(rp=='$ORIGIN' or rp.startswith('$ORIGIN/'))
            relative=posixpath.normpath(posixpath.join(posixpath.dirname(name),rp[8:] if rp.startswith('$ORIGIN/') else '.'))
            need(relative and not relative.startswith('../') and any(relative+'/'==x or (relative+'/').startswith(x) for x in ROOTS));roots.append(relative)
        for dep in deps:
            matches=[posixpath.join(r,dep) for r in roots if posixpath.join(r,dep) in native]
            need(len(set(matches))<=1)
            if matches:
                ident=native[matches[0]][2];need(not ident or ident==(dep,))
            else:need(dep in SYS)
    return True
