"""Pure synthetic archive/Mach-O declaration fixtures; no executable payload."""
import contextlib,gzip,io,json,os,stat,struct,tarfile,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch
import brush_private_node_admission as a

def align(b):return b+bytes((-len(b))%8)
def dyld(path=b'/usr/lib/dyld'):
    data=align(struct.pack('<I',12)+path+b'\0')
    # Offset is relative to command start; alignment includes its 8-byte header.
    return struct.pack('<II',a.LOAD_DYLINKER,8+len(data))+data
def dylib(path=b'/usr/lib/libSystem.B.dylib',command=a.LOAD_DYLIB):
    data=align(struct.pack('<4I',24,0,0,0)+path+b'\0')
    return struct.pack('<II',command,8+len(data))+data
def binary(extra=(),*,cpu=0x0100000c,subtype=0,sign=True,sigbad=False):
    commands=[dyld(),dylib(),struct.pack('<6I',a.BUILD_VERSION,24,1,0x000d0000,0x001a0000,0),struct.pack('<IIQQ',a.MAIN,24,0,0),*extra]
    sig=struct.pack('>7I',0xfade0cc0,28,1,0,20,0xfade0c02,0 if sigbad else 8)
    if sign:
        pos=32+sum(map(len,commands))+16
        commands.append(struct.pack('<4I',a.CODE_SIGNATURE,16,pos,len(sig)))
    load=b''.join(commands)
    return struct.pack('<8I',0xfeedfacf,cpu,subtype,2,len(commands),len(load),0,0)+load+(sig if sign else b'')

def authored(*,node=None,extra=(),links=False,missing=False,prefix=None):
    entries=[(a.PREFIX,tarfile.DIRTYPE,b'',0o755,''),(a.PREFIX+'/bin',tarfile.DIRTYPE,b'',0o755,'')]
    if not missing:entries.append((prefix or a.NODE_MEMBER,tarfile.REGTYPE,binary() if node is None else node,0o755,''))
    if links:
        for path in ('lib','lib/node_modules','lib/node_modules/npm','lib/node_modules/npm/bin'):
            entries.append((a.PREFIX+'/'+path,tarfile.DIRTYPE,b'',0o755,''))
        entries.extend(((a.PREFIX+'/lib/node_modules/npm/bin/npm-cli.js',tarfile.REGTYPE,b'inert',0o644,''),
                        (a.PREFIX+'/bin/npm',tarfile.SYMTYPE,b'',0o777,a.INERT_LINKS[a.PREFIX+'/bin/npm'])))
    entries.extend(extra)
    out=io.BytesIO()
    with tarfile.open(fileobj=out,mode='w',format=tarfile.USTAR_FORMAT) as t:
        for name,kind,data,mode,target in entries:
            r=tarfile.TarInfo(name);r.type=kind;r.size=len(data);r.mode=mode;r.linkname=target
            t.addfile(r,io.BytesIO(data) if kind==tarfile.REGTYPE else None)
    return out.getvalue()

class Static(unittest.TestCase):
    def test_exact_member_and_inert_links_never_written(self):
        raw=authored(links=True);info=a.archive_member(raw)
        self.assertEqual(info['member'],a.NODE_MEMBER);self.assertEqual(info['binarySha256'],a.sha(binary()))
        self.assertEqual(info['binaryBytes'],len(binary()));self.assertEqual(info['inertLinkDeclarations'],1)
        self.assertEqual(info['directDylibDeclarations'],[{'name':'/usr/lib/libSystem.B.dylib','weak':False}])
        self.assertFalse(info['codeSignatureVerified']);self.assertFalse(info['dependencyClosureVerified'])
        gz=gzip.compress(raw)
        with self.assertRaises(ValueError):a.inspect(gz)
        # Synthetic test only, never changes production's immutable signed pin.
        with patch.object(a,'ARCHIVE_SHA',a.sha(gz)):
            receipt=a.inspect(gz)
            self.assertEqual(receipt['binarySha256'],info['binarySha256'])
            for key in ('executableWritten','runtimeInstalled','runtimeExecuted','runtimeReady','sdkExecuted','productPathChanged'):
                self.assertIs(receipt[key],False)
    def test_exact_inert_link_permission_profiles(self):
        for name,target in a.INERT_LINKS.items():
            absolute=a.PREFIX+'/lib/node_modules/'+target.removeprefix('../lib/node_modules/')
            parts=absolute.split('/')
            parents=[('/'.join(parts[:i]),tarfile.DIRTYPE,b'',0o755,'') for i in range(2,len(parts))]
            regular=(absolute,tarfile.REGTYPE,b'inert',0o644,'')
            corepack=name==a.PREFIX+'/bin/corepack'
            for mode in ((0o755,0o777) if corepack else (0o777,)):
                link=(name,tarfile.SYMTYPE,b'',mode,target)
                with self.subTest(name=name,mode=mode):
                    self.assertEqual(a.archive_member(authored(extra=[*parents,regular,link]))['inertLinkDeclarations'],1)
            refused=(0o700,0o644,0o775,0o757,0o7777,0o4755,0o2755,0o1755)+(() if corepack else (0o755,))
            for mode in refused:
                with self.subTest(name=name,mode=mode),self.assertRaises(ValueError):
                    a.archive_member(authored(extra=[*parents,regular,(name,tarfile.SYMTYPE,b'',mode,target)]))
            for n,t in ((name,target+'/other'),(name,'/etc/passwd'),(name+'-other',target)):
                with self.subTest(name=n,target=t),self.assertRaises(ValueError):
                    a.archive_member(authored(extra=[*parents,regular,(n,tarfile.SYMTYPE,b'',0o755,t)]))
            # A known target still has to exist as an ordinary file.
            with self.assertRaises(ValueError):
                a.archive_member(authored(extra=[*parents,(name,tarfile.SYMTYPE,b'',0o755,target)]))
    def test_unknown_links_alias_special_and_unsafe_traversal_refused(self):
        p=a.PREFIX
        for entry in ((p+'/bin/other',tarfile.SYMTYPE,b'',0o777,'../other'),
                      (p+'/bin/node',tarfile.SYMTYPE,b'',0o777,'../lib/other'),
                      (p+'/bin/alias',tarfile.LNKTYPE,b'',0o644,a.NODE_MEMBER),
                      (p+'/bin/fifo',tarfile.FIFOTYPE,b'',0o600,''),
                      (p+'/../escape',tarfile.REGTYPE,b'x',0o644,''),
                      ('/absolute',tarfile.REGTYPE,b'x',0o644,''),
                      (p+'/BIN',tarfile.DIRTYPE,b'',0o755,''),
                      (p+'/bin/node/child',tarfile.REGTYPE,b'x',0o600,''),
                      (p+'/bin/extra',tarfile.REGTYPE,b'x',0o666,''),
                      (p+'/bin/npm',tarfile.SYMTYPE,b'',0o777,a.INERT_LINKS[p+'/bin/npm'])):
            with self.subTest(entry=entry[0]),self.assertRaises(ValueError):a.archive_member(authored(extra=[entry]))
        with self.assertRaises(ValueError):a.archive_member(authored(missing=True))
        with self.assertRaises(ValueError):a.archive_member(authored(prefix=p+'/bin/not-node'))
        with self.assertRaises(ValueError):a.archive_member(authored(links=True,extra=[(p+'/bin/npm/inside',tarfile.REGTYPE,b'x',0o600,'')]))
    def test_selected_short_name_cannot_come_from_hidden_longname(self):
        out=io.BytesIO()
        with tarfile.open(fileobj=out,mode='w',format=tarfile.GNU_FORMAT) as t:
            for name in (a.PREFIX,a.PREFIX+'/bin'):
                d=tarfile.TarInfo(name);d.type=tarfile.DIRTYPE;d.mode=0o755;t.addfile(d)
            override=a.NODE_MEMBER.encode('ascii')+b'\0'
            r=tarfile.TarInfo('././@LongLink');r.type=tarfile.GNUTYPE_LONGNAME;r.size=len(override)
            t.addfile(r,io.BytesIO(override))
            r=tarfile.TarInfo(a.PREFIX+'/bin/not-node');r.size=len(binary());r.mode=0o755
            t.addfile(r,io.BytesIO(binary()))
        with self.assertRaises(ValueError):a.archive_member(out.getvalue())
    def test_compression_and_macho_strict(self):
        raw=authored();gz=gzip.compress(raw);self.assertEqual(a.inflate(gz),raw)
        for bad in (gz[:-1],gz+gzip.compress(b'other'),gz+b'\0',b'not-gzip'):
            with self.assertRaises(ValueError):a.inflate(bad)
        for data in (binary(cpu=0x01000007),binary(subtype=2),binary(sign=False),binary(sigbad=True),
                     binary([dylib(b'@rpath/libbad.dylib')]),binary([dylib(b'/opt/homebrew/lib/libbad.dylib')]),
                     binary([dylib(b'/usr/lib/../libbad.dylib')]),binary([struct.pack('<II',0x8000001c,8)]),
                     binary([struct.pack('<II',0x27,8)]),binary()+b'extra'):
            with self.subTest(length=len(data)),self.assertRaises(ValueError):a.archive_member(authored(node=data))
        with self.assertRaises(ValueError):a.archive_member(raw+b'x'*512)
    def test_source_nofollow_nonblocking_and_fixed_approval(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td).resolve();p=root/a.ARCHIVE_NAME;p.write_bytes(b'not-a-runtime');p.chmod(0o600)
            self.assertEqual(a.capture(p),b'not-a-runtime')
            s=p.stat();fields={k:getattr(s,k) for k in ('st_dev','st_ino','st_uid','st_gid','st_mode','st_nlink','st_size','st_mtime_ns','st_ctime_ns')}
            for replacement in (dict(fields,st_mode=stat.S_IFIFO|0o600),dict(fields,st_ino=s.st_ino+1)):
                f=Mock();f.__enter__=Mock(return_value=f);f.__exit__=Mock(return_value=False);f.fileno.return_value=123
                real_open=os.open;real_fstat=os.fstat
                def opened(name,flags,**kw):return real_open(name,flags,**kw) if flags&os.O_DIRECTORY else 123
                def stated(fd):return SimpleNamespace(**replacement) if fd==123 else real_fstat(fd)
                with patch.object(a.os,'open',side_effect=opened) as calls,patch.object(a.os,'fdopen',return_value=f),patch.object(a.os,'fstat',side_effect=stated):
                    with self.assertRaises(ValueError):a.capture(p)
                    self.assertTrue(calls.call_args.args[1]&os.O_NONBLOCK);self.assertTrue(calls.call_args.args[1]&os.O_NOFOLLOW);f.read.assert_not_called()
            with patch.object(a,'capture') as capture,contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(a.main([str(p)]),1);capture.assert_not_called()
            p.chmod(0o644)
            with self.assertRaises(ValueError):a.capture(p)
            p.chmod(0o600);root.chmod(0o755)
            with self.assertRaises(ValueError):a.capture(p)
if __name__=='__main__':unittest.main()
