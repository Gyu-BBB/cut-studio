"""Bounded, static admission of one independently signed Node ARM64 archive.

This is an owner-opt-in byte inspection tool only, not a runtime selector,
extractor, installer, subprocess launcher or MCP endpoint.
"""
from __future__ import annotations
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import struct
import sys
import tarfile
import zlib

FORMAT='cut-studio.brush-private-node-admission.v1'
RELEASE='v24.24.0'
PREFIX='node-'+RELEASE+'-darwin-arm64'
ARCHIVE_NAME=PREFIX+'.tar.gz'
ARCHIVE_SHA='a729e07b7a04780eaf657544ab0a6d6c25a64a06f835cbc4caf50d9fe4126e14'
SIGNED_METADATA_SHA='c72c1756262c6a8e044c73da5773727c8a693a5d30122216afd2e13ffee52e18'
SIGNER='5BE8A3F6C8A5C01D106C0AD820B1A390B168D356'
NODE_MEMBER=PREFIX+'/bin/node'
MAX_ARCHIVE=96*1024**2
MAX_TAR=256*1024**2
MAX_NODE=192*1024**2
MAX_OTHER=16*1024**2
MAX_ENTRIES=25000
READ=os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW|os.O_CLOEXEC
ERROR='Private Node archive static admission refused.'
# From official v24.24.0 tools/install.py. These optional declarations are
# inert inventory only; never extracted, followed, or used to locate node.
INERT_LINKS={PREFIX+'/bin/npm':'../lib/node_modules/npm/bin/npm-cli.js',
             PREFIX+'/bin/npx':'../lib/node_modules/npm/bin/npx-cli.js',
             PREFIX+'/bin/corepack':'../lib/node_modules/corepack/dist/corepack.js'}

def need(ok):
    if not ok:raise ValueError(ERROR)

def sha(body):return hashlib.sha256(body).hexdigest()

def stamp(s):
    return (s.st_dev,s.st_ino,s.st_uid,s.st_gid,s.st_mode,s.st_nlink,s.st_size,s.st_mtime_ns,s.st_ctime_ns)

def regular(s):
    return (stat.S_ISREG(s.st_mode) and s.st_uid==os.geteuid() and s.st_nlink==1
            and stat.S_IMODE(s.st_mode)==0o600 and 0<s.st_size<=MAX_ARCHIVE)

def capture(path):
    path=Path(path)
    need(path.is_absolute() and path.name==ARCHIVE_NAME and path.resolve(strict=True)==path)
    # Pin the private canonical parent and exact ordinary source entry.
    # No archive path can use a symlink or owner-accessible FIFO swap.
    parent=path.parent;outer=parent.lstat()
    need(stat.S_ISDIR(outer.st_mode) and outer.st_uid==os.geteuid() and stat.S_IMODE(outer.st_mode)==0o700)
    fd=os.open(parent,READ|os.O_DIRECTORY)
    try:
        need(stamp(os.fstat(fd))==stamp(outer)==stamp(parent.lstat()))
        first=os.stat(path.name,dir_fd=fd,follow_symlinks=False);need(regular(first))
        with os.fdopen(os.open(path.name,READ,dir_fd=fd),'rb') as f:
            opened=os.fstat(f.fileno());need(regular(opened) and stamp(opened)==stamp(first))
            data=f.read(first.st_size+1)
            need(len(data)==first.st_size and stamp(os.fstat(f.fileno()))==stamp(opened)
                 ==stamp(os.stat(path.name,dir_fd=fd,follow_symlinks=False))==stamp(path.lstat()))
        need(stamp(os.fstat(fd))==stamp(outer)==stamp(parent.lstat()))
        return data
    finally:os.close(fd)

def inflate(data):
    need(type(data) is bytes and 0<len(data)<=MAX_ARCHIVE)
    try:
        z=zlib.decompressobj(16+zlib.MAX_WBITS);raw=z.decompress(data,MAX_TAR+1)
    except zlib.error:raise ValueError(ERROR) from None
    need(z.eof and not z.unused_data and not z.unconsumed_tail and 1024<=len(raw)<=MAX_TAR and len(raw)%512==0)
    return raw

def safe_name(name):
    need(type(name) is str and 0<len(name)<=1024 and name.isascii() and all(32<=ord(c)<127 for c in name)
         and '\\' not in name and ':' not in name and not name.startswith('/'))
    parts=name.split('/')
    need(parts[0]==PREFIX and all(p and p not in ('.','..') for p in parts))
    return parts

def regular_path(name):
    # Internal dependency paths are declared only. Host cache/closure must
    # be verified separately in a future reviewed static host stage.
    need(type(name) is str and name.isascii() and 1<=len(name)<=512 and not any(ord(c)<33 or ord(c)>126 for c in name))
    need(re.fullmatch(r'/usr/lib/[A-Za-z0-9_.+-]+\.dylib',name) is not None or
         re.fullmatch(r'/System/Library/Frameworks/[A-Za-z0-9_.+-]+\.framework/(?:Versions/[A-Za-z0-9_.+-]+/)?[A-Za-z0-9_.+-]+',name) is not None)
    need(all(p not in ('.','..') for p in name.split('/')[1:]))
    return name

# Explicit bounded standalone executable Mach-O commands. Unknown commands,
# LC_RPATH, re-export/upward/lazy loads, dyld environment, dylib ID,
# encryption and fat/wrong architecture are refused rather than resolved.
LOAD_DYLIB=0xc
LOAD_WEAK_DYLIB=0x80000018
LOAD_DYLINKER=0xe
CODE_SIGNATURE=0x1d
BUILD_VERSION=0x32
VERSION_MIN_MACOSX=0x24
MAIN=0x80000028
PLAIN={0x19,0x2,0xb,0x1b,0x2a,0x26,0x29,0x22,0x80000022,0x80000033,0x80000034,0x1e,0x2b,0x2e}

def cstr(block,off,minimum):
    need(minimum<=off<len(block))
    end=bytes(block).find(b'\0',off);need(end>off and not any(block[end:]))
    try:return bytes(block[off:end]).decode('ascii')
    except UnicodeError:raise ValueError(ERROR) from None

def signature_shape(binary,offset,size,load_end):
    # Embedded signature declaration only. It cannot establish trusted Apple
    # signing identity or valid hashes; actual codesign verification is held.
    need(load_end<=offset and 12<=size<=32*1024**2 and offset+size==len(binary))
    blob=binary[offset:offset+size];magic,length,count=struct.unpack_from('>III',blob)
    need(magic==0xfade0cc0 and 12<=length<=len(blob) and 1<=count<=64 and 12+8*count<=length)
    need(not any(blob[length:]))
    ranges=[];types=set()
    for i in range(count):
        kind,start=struct.unpack_from('>II',blob,12+8*i)
        need(kind not in types and 12+8*count<=start<=length-8);types.add(kind)
        _,subsize=struct.unpack_from('>II',blob,start);need(8<=subsize<=length-start)
        ranges.append((start,start+subsize))
    ranges.sort()
    need(all(a[1]<=b[0] for a,b in zip(ranges,ranges[1:])) and 0 in types)
    return sha(blob)

def macho(binary):
    need(isinstance(binary,(bytes,memoryview)) and 32<=len(binary)<=MAX_NODE)
    magic,cpu,subtype,filetype,n,size,flags,reserved=struct.unpack_from('<8I',binary)
    need((magic,cpu,subtype,filetype,reserved)==(0xfeedfacf,0x0100000c,0,2,0)
         and 1<=n<=128 and 8*n<=size<=1024**2 and 32+size<=len(binary))
    end=32+size;pos=32;dependencies=[];dyld=False;version=None;signature=None;main=False
    for _ in range(n):
        need(pos+8<=end)
        cmd,length=struct.unpack_from('<II',binary,pos);need(8<=length<=end-pos and length%8==0)
        block=binary[pos:pos+length];pos+=length
        if cmd in (LOAD_DYLIB,LOAD_WEAK_DYLIB):
            need(length>=32);off=struct.unpack_from('<I',block,8)[0]
            name=regular_path(cstr(block,off,24))
            need(name not in {x['name'] for x in dependencies} and len(dependencies)<32)
            dependencies.append({'name':name,'weak':cmd==LOAD_WEAK_DYLIB})
        elif cmd==LOAD_DYLINKER:
            need(not dyld and length>=16);off=struct.unpack_from('<I',block,8)[0]
            need(cstr(block,off,12)=='/usr/lib/dyld');dyld=True
        elif cmd==CODE_SIGNATURE:
            need(signature is None and length==16)
            offset,span=struct.unpack_from('<II',block,8);signature=signature_shape(binary,offset,span,end)
        elif cmd==MAIN:
            need(not main and length==24);main=True
        elif cmd==BUILD_VERSION:
            need(version is None and length>=24);platform,minimum,sdk,tools=struct.unpack_from('<4I',block,8)
            need(platform==1 and minimum>0 and sdk>=minimum and tools<=16 and length==24+tools*8)
            version=(minimum,sdk)
        elif cmd==VERSION_MIN_MACOSX:
            need(version is None and length==16)
            minimum,sdk=struct.unpack_from('<II',block,8);need(minimum>0 and sdk>=minimum);version=(minimum,sdk)
        else:need(cmd in PLAIN)
    need(pos==end and dyld and signature is not None and main and version is not None and dependencies)
    return {'arm64ThinMachODeclared':True,'macOSMinimumPacked':version[0],'macOSSDKPacked':version[1],
            'directDylibDeclarations':dependencies,'embeddedCodeSignatureBlobSha256':signature,
            'codeSignatureVerified':False,'dependencyClosureVerified':False}

def archive_member(raw):
    need(type(raw) is bytes and 1024<=len(raw)<=MAX_TAR and len(raw)%512==0)
    inventory={};folded=set();node=None;count=0
    # Read-only metadata and bounded bytes. No TarFile.extract/extractall,
    # extractfile, path construction or link resolution, even for ignored entries.
    try:
        with tarfile.open(fileobj=io.BytesIO(raw),mode='r:') as t:
            for item in t:
                count+=1;need(count<=MAX_ENTRIES)
                name=item.name
                if item.isdir():name=name.rstrip('/')
                parts=safe_name(name);fold=name.casefold();need(fold not in folded);folded.add(fold)
                need(item.sparse is None and type(item.pax_headers) is dict and len(item.pax_headers)<=5)
                for k,v in item.pax_headers.items():
                    need(type(v) is str and len(v)<=1024 and k in ('path','linkpath','mtime','atime','ctime'))
                    if k=='path':need(v==item.name or item.isdir() and v.rstrip('/')==name)
                    if k=='linkpath':need(item.issym() and v==item.linkname)
                    if k in ('mtime','atime','ctime'):need(re.fullmatch(r'-?[0-9]{1,20}(?:\.[0-9]{1,9})?',v))
                # No PAX path override for the fixed selected executable.
                if item.isdir():
                    need(item.size==0 and not item.linkname and item.type==tarfile.DIRTYPE and not item.mode&0o7022)
                    kind='dir'
                elif item.issym():
                    # Exact signed distribution contains a known corepack declaration
                    # at 0755. Inert links are never followed/extracted; recognize
                    # only these two exact modes for the same three known names
                    # and exact existing regular relative targets.
                    need(item.type==tarfile.SYMTYPE and item.size==0 and item.mode in (0o755,0o777) and name in INERT_LINKS and item.linkname==INERT_LINKS[name])
                    kind='inert-link'
                else:
                    need(item.type in (tarfile.REGTYPE,tarfile.AREGTYPE) and not item.linkname and not item.mode&0o7022
                         and 0<=item.size<=(MAX_NODE if name==NODE_MEMBER else MAX_OTHER))
                    need(0<=item.offset_data<=len(raw) and item.offset_data+item.size<=len(raw))
                    kind='file'
                    if name==NODE_MEMBER:
                        need(node is None and item.size>=32 and item.mode&0o111 and not item.mode&0o6022
                             and 'path' not in item.pax_headers and 'linkpath' not in item.pax_headers
                             and item.offset_data-item.offset==512)
                        header=memoryview(raw)[item.offset:item.offset+512]
                        need(bytes(header[:100]).split(b'\0',1)[0]==NODE_MEMBER.encode('ascii')
                             and bytes(header[156:157]) in (tarfile.REGTYPE,tarfile.AREGTYPE))
                        node=(item.offset_data,item.size)
                inventory[name]=(kind,item.size,item.linkname if kind=='inert-link' else '')
            need(0<=t.offset<=len(raw)-1024 and not any(memoryview(raw)[t.offset:]))
    except (tarfile.TarError,UnicodeError,OverflowError,TypeError):raise ValueError(ERROR) from None
    need(node is not None and inventory.get(PREFIX,('',))[0]=='dir' and inventory.get(PREFIX+'/bin',('',))[0]=='dir')
    # Every authored ancestor must be a directory. This prevents allowing
    # descendants of links/files or hidden aliases, regardless of wire order.
    for name,(kind,_,target) in inventory.items():
        parts=name.split('/')
        need(all(inventory.get('/'.join(parts[:i]),('',))[0]=='dir' for i in range(1,len(parts))))
        if kind=='inert-link':
            expected=PREFIX+'/lib/node_modules/'+target.removeprefix('../lib/node_modules/')
            need(inventory.get(expected,('',))[0]=='file')
    off,sz=node;binary=memoryview(raw)[off:off+sz]
    records=sorted((name,*v) for name,v in inventory.items())
    return {'archiveEntries':count,'inertLinkDeclarations':sum(v[0]=='inert-link' for v in inventory.values()),
            'archiveInventorySha256':sha(json.dumps(records,separators=(',',':'),ensure_ascii=True).encode('ascii')),
            'member':NODE_MEMBER,'binaryBytes':sz,'binarySha256':sha(binary),**macho(binary)}

def inspect(data):
    # No caller-selected expected hash or executable; exact signed archive
    # checksum is frozen from the separately verified official metadata.
    need(type(data) is bytes and 0<len(data)<=MAX_ARCHIVE and sha(data)==ARCHIVE_SHA)
    return {'schema':FORMAT,'release':RELEASE,'archiveName':ARCHIVE_NAME,'archiveSha256':ARCHIVE_SHA,
            'sourceSignedMetadataSha256':SIGNED_METADATA_SHA,'sourceSignerFingerprint':SIGNER,
            'archiveStaticAdmission':True,**archive_member(inflate(data)),
            'executableWritten':False,'runtimeInstalled':False,'runtimeExecuted':False,'runtimeReady':False,
            'sdkExecuted':False,'productPathChanged':False}

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('archive',type=Path);p.add_argument('--approve-static-node-archive',action='store_true')
    args=p.parse_args(argv)
    try:
        need(args.approve_static_node_archive is True)
        print(json.dumps(inspect(capture(args.archive)),sort_keys=True))
        return 0
    except (ValueError,OSError,TypeError,RecursionError,struct.error):
        print(ERROR,file=sys.stderr);return 1

if __name__=='__main__':raise SystemExit(main())
