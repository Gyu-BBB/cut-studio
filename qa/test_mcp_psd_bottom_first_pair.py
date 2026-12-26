"""Pure staged-file store and AST contracts. No actual MCP SDK/server/network."""
import ast,base64,hashlib,json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
import mcp_approved_psd_bottom_first_pair as s
import psd_bottom_first_pair as native
from mcp_read_store import ReadFault

W,H=8,6
TOKEN='a'*32
BASE=bytes((12,45,78,255))*(W*H)
TOP=bytes(v for i in range(W*H) for v in ((0,0,0,0) if i%4==0 else (209,33,101,255)))
ROOT=Path(__file__).resolve().parent.parent


def encode(v):return json.dumps(v,ensure_ascii=False,separators=(',',':')).encode()


class Pair(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
        for name in ('projects','media','mcp-media-import','mcp-package-output'):(self.root/name).mkdir(mode=0o700)
        self.inp=self.root/'mcp-media-import'/(TOKEN+s.ApprovedPsdBottomFirstPairPreviewStore.suffix)
        self.out=self.root/'mcp-package-output'
        self.value={'schema':s.SCHEMA,'width':W,'height':H,'smartTop':True}
        for name,raw in (('base',BASE),('top',TOP)):
            path=self.root/(name+'.png');native.png(path,W,H,raw)
            self.value[name]={'name':'Private '+name,'pngBase64':base64.b64encode(path.read_bytes()).decode()}
        self.raw=encode(self.value);self.inp.write_bytes(self.raw);self.inp.chmod(0o600);self.sha=s.digest(self.raw)
        self.prior=self.out/'old.psd';self.prior.write_bytes(b'prior');self.prior.chmod(0o600)
    def preview(self):
        with_store=s.ApprovedPsdBottomFirstPairPreviewStore(self.root,(TOKEN,self.sha));self.addCleanup(with_store.close)
        return with_store.preview(TOKEN)
    def export(self,confirmation):
        store=s.ApprovedPsdBottomFirstPairExportStore(self.root,(TOKEN,self.sha,confirmation));self.addCleanup(store.close);return store
    def test_preview_and_separate_one_shot_export(self):
        preview=self.preview();self.assertEqual(preview,self.preview())
        self.assertEqual((preview['width'],preview['height'],preview['layerCount'],preview['smartTop'],preview['published']),(W,H,2,True,False))
        self.assertNotIn('Private',json.dumps(preview));self.assertNotIn(str(self.root),json.dumps(preview));self.assertEqual(list(self.out.iterdir()),[self.prior])
        store=self.export(preview['confirmationDigest']);result=store.export(TOKEN,preview['confirmationDigest'])
        artifact=self.out/(result['artifactId']+'.psd');data=artifact.read_bytes();self.assertEqual(result['sha256'],hashlib.sha256(data).hexdigest());self.assertEqual(result['byteSize'],len(data))
        self.assertEqual(native.read(data),(W,H,'Private base',BASE,'Private top',TOP,base64.b64decode(self.value['top']['pngBase64'])))
        self.assertEqual(artifact.stat().st_mode&0o777,0o600);self.assertEqual(artifact.stat().st_nlink,1)
        self.assertEqual(self.prior.read_bytes(),b'prior');self.assertEqual(self.inp.read_bytes(),self.raw)
        self.assertEqual({p.name for p in self.out.iterdir()},{self.prior.name,artifact.name});self.assertEqual(list((self.root/'projects').iterdir()),[]);self.assertEqual(list((self.root/'media').iterdir()),[])
        with self.assertRaisesRegex(ReadFault,'APPROVAL_ALREADY_USED'):store.export(TOKEN,preview['confirmationDigest'])
    def test_unconfirmed_stale_and_output_collision(self):
        preview=self.preview();confirmation=preview['confirmationDigest'];store=self.export(confirmation)
        for token,confirm in (('b'*32,confirmation),(TOKEN,'0'*64)):
            with self.assertRaises(ReadFault):store.export(token,confirm)
        self.inp.write_bytes(self.raw+b' ')
        with self.assertRaisesRegex(ReadFault,'DIGEST_MISMATCH'):store.export(TOKEN,confirmation)
        self.inp.write_bytes(self.raw)
        with patch.object(s,'uuid4',return_value=SimpleNamespace(hex='b'*32)):
            collision=self.out/('b'*32+'.psd');collision.write_bytes(b'collision')
            with self.assertRaises(ReadFault):store.export(TOKEN,confirmation)
            self.assertEqual(collision.read_bytes(),b'collision')
        self.assertEqual(set(p.name for p in self.out.iterdir()),{self.prior.name,collision.name});self.assertEqual(self.inp.read_bytes(),self.raw)
    def test_prepublication_source_mutation_and_private_scope(self):
        confirmation=self.preview()['confirmationDigest'];store=self.export(confirmation)
        write=native.write
        def mutation(*args):
            result=write(*args);self.inp.write_bytes(self.raw+b' ');return result
        with patch.object(native,'write',side_effect=mutation):
            with self.assertRaisesRegex(ReadFault,'SOURCE_CHANGED'):store.export(TOKEN,confirmation)
        self.assertEqual(list(self.out.iterdir()),[self.prior]);self.inp.write_bytes(self.raw)
        self.out.chmod(0o755)
        with self.assertRaisesRegex(ReadFault,'ROOT_NOT_PRIVATE'):store.export(TOKEN,confirmation)
        self.out.chmod(0o700)
        self.inp.chmod(0o644)
        with self.assertRaises(ReadFault):store.export(TOKEN,confirmation)
        self.inp.chmod(0o600);self.inp.unlink();self.inp.symlink_to(self.root/'base.png')
        with self.assertRaises(ReadFault):store.export(TOKEN,confirmation)
        self.assertEqual(list(self.out.iterdir()),[self.prior]);self.assertEqual(self.prior.read_bytes(),b'prior')
    def test_concurrent_replacement_and_uncertain_creation_consumed(self):
        confirmation=self.preview()['confirmationDigest']
        original_open=os.open;original_fsync=os.fsync
        for n,stage in enumerate(('afterOpenRegular','afterOpenSymlink','afterFsync','fsyncFailure'),1):
            ident=str(n)*32;name=ident+'.psd';target=self.out/name;retained=self.out/(ident+'.retained')
            store=self.export(confirmation)
            def replacement():
                target.rename(retained)
                if stage=='afterOpenSymlink':target.symlink_to(self.prior)
                else:target.write_bytes(b'replacement')
            def opened(*args,**kwargs):
                handle=original_open(*args,**kwargs)
                if args[0]==name and args[1]&os.O_EXCL and stage.startswith('afterOpen'):
                    assert args[1]&os.O_NONBLOCK and args[1]&os.O_NOFOLLOW
                    replacement()
                return handle
            def synced(fd):
                if stage=='fsyncFailure':raise OSError('test failure')
                original_fsync(fd)
                if stage=='afterFsync':replacement()
            with self.subTest(stage=stage),patch.object(s,'uuid4',return_value=SimpleNamespace(hex=ident)),patch.object(s.os,'open',side_effect=opened),patch.object(s.os,'fsync',side_effect=synced),patch.object(s.os,'unlink',side_effect=AssertionError('unsafe unlink')):
                with self.assertRaisesRegex(ReadFault,'PUBLICATION_UNCERTAIN'):store.export(TOKEN,confirmation)
                with self.assertRaisesRegex(ReadFault,'APPROVAL_ALREADY_USED'):store.export(TOKEN,confirmation)
            if stage=='afterOpenSymlink':self.assertTrue(target.is_symlink());self.assertEqual(target.read_bytes(),b'prior')
            elif stage!='fsyncFailure':self.assertEqual(target.read_bytes(),b'replacement')
            else:self.assertTrue(target.exists())
            if stage.startswith('afterOpen'):self.assertEqual(retained.read_bytes(),b'')
            if stage=='afterFsync':self.assertEqual(native.read(retained.read_bytes())[0:2],(W,H))
            self.assertEqual(self.prior.read_bytes(),b'prior');self.assertEqual(self.inp.read_bytes(),self.raw)

    def test_bad_pair_refused_before_publish(self):
        for v in ({**self.value,'width':513},{**self.value,'smartTop':1},{**self.value,'extra':'path'},
                  {**self.value,'top':{'name':'Private base','pngBase64':self.value['top']['pngBase64']}},
                  {**self.value,'top':{'name':'Top','pngBase64':'!!!!!!'}},
                  {**self.value,'base':self.value['top']}):
            raw=encode(v);self.inp.write_bytes(raw);self.sha=s.digest(raw)
            with self.assertRaises(ReadFault):self.preview()
        self.assertEqual(list(self.out.iterdir()),[self.prior])
    def test_mode_and_tool_contract_source(self):
        code=(ROOT/'cutstudio_mcp.py').read_text();ast.parse(code)
        self.assertIn("modes=parser.add_mutually_exclusive_group()",code)
        for mode in ('preview','export'):
            self.assertIn("modes.add_argument('--approve-psd-bottom-first-"+mode+"'",code)
        tree=ast.parse(code);function=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='create_psd_bottom_first_pair_server')
        methods={n.name for n in ast.walk(function) if isinstance(n,ast.FunctionDef)}
        self.assertEqual(methods,{'create_psd_bottom_first_pair_server','preview_approved_psd_bottom_first_pair','export_approved_psd_bottom_first_pair'})
        self.assertIn("'preview_approved_psd_bottom_first_pair': (TypeAdapter(ApprovedVideoImportArguments)",code)
        self.assertIn("'export_approved_psd_bottom_first_pair': (TypeAdapter(ApprovedPsdBottomFirstPairExportArguments)",code)
        self.assertIn("try:create_psd_bottom_first_pair_server(store).run(transport='stdio')",code)
        self.assertIn('approve-psd-bottom-first-preview approve-psd-bottom-first-export',(ROOT/'mcp_feature_routing.py').read_text())
if __name__=='__main__':unittest.main()
