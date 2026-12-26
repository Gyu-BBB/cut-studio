import importlib.util
import io, os, plistlib, tempfile
from types import SimpleNamespace
from pathlib import Path
import unittest
from unittest.mock import patch
p=Path(__file__).with_name('qa04_ci_hosted.py');spec=importlib.util.spec_from_file_location('proof',p);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class Contract(unittest.TestCase):
 def test_pins_and_graph(self):
  rows=m.locked();self.assertEqual(len(rows),15);self.assertEqual(rows['ffmpeg']['bottle_tag'],'arm64_tahoe');self.assertEqual(rows['ca-certificates']['bottle_tag'],'all')
  for n,d in m.WITNESSES.items():self.assertTrue(m.exact(p.parent/n,d))
 def test_witness_terminal(self):
  for n,h in m.WITNESSES.items():
   src=m.exact(p.parent/n,h);d=m.derived(n,src);self.assertEqual(d[:-len(m.FINISH)],src[:-len(m.TERMINALS[n])]);self.assertEqual(m.sha(d),m.DERIVED_PINS[n])
   with self.assertRaises(m.Refuse):m.derived(n,src+b'changed')
 def test_owned_group(self):
  lead=(50,4,50,501,'S','a');child=(51,50,51,501,'S','b');other=(80,4,80,501,'S','c')
  group=m.own.Ownership(50,501);same,escaped=group.confirm([lead,child,other]);self.assertEqual(same,[lead]);self.assertEqual(escaped,[child])
  zombie=(50,4,50,501,'Z','a');orphan=(51,1,51,501,'S','b');self.assertTrue(group.remaining([zombie,orphan,other]));self.assertFalse(group.remaining([zombie,other]))
  with self.assertRaises(m.own.OwnershipError):group.remaining([(50,4,50,501,'S','reused')])
 def test_diagnostic(self):
  for failure,enum in [(m.Refuse('nonzero exit'),'nonzeroExit'),(m.Refuse('signal exit'),'signalExit'),(m.Refuse('sensitive secret path /private/data'),'refused'),(OSError('raw credential'),'osError'),(m.own.OwnershipError('pid string'),'ownership')]:
   with patch.object(m,'run',side_effect=failure):
    with self.assertRaisesRegex(m.CommandRefusal,'^phase=chromeSignature reason='+enum+'$'):m.command('chromeSignature',['private argv'],{},Path('/'))
  with patch.object(m,'run',return_value=b'private stdout') as f:
   with self.assertRaisesRegex(m.Refuse,'^unknown command phase$'):m.command('unknown private',[],{},Path('/'))
   f.assert_not_called()
   self.assertEqual(m.command('nodeVersion',[],{},Path('/')),b'private stdout')
 def test_chrome_download_pin(self):
  class Response(io.BytesIO):
   status=200
   def geturl(self):return m.CHROME_URL
  with tempfile.TemporaryDirectory() as tmp:
   for i,body,length,digest,ok in [(0,b'abc','3',m.sha(b'abc'),True),(1,b'abcd','3',m.sha(b'abc'),False),(2,b'abc','3','0'*64,False),(3,b'abc','4',m.sha(b'abc'),False)]:
    reply=Response(body);reply.headers={'Content-Length':length}
    dest=Path(tmp)/str(i)
    with patch.object(m,'CHROME_SIZE',3),patch.object(m,'CHROME_SHA256',digest),patch.object(m.urllib.request,'build_opener',return_value=SimpleNamespace(open=lambda *a,**kw:reply)):
     if ok:m.download_chrome(dest);self.assertEqual(dest.read_bytes(),b'abc')
     else:
      with self.assertRaises(m.Refuse):m.download_chrome(dest)
  with self.assertRaisesRegex(m.Refuse,'unexpected source redirect'):m.NoRedirect().redirect_request(None,None,None,None,None,None)
 def test_chrome_identity_before_executable(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);app=root/m.CHROME_NAME;folder=app/'Contents'/'MacOS';folder.mkdir(parents=True);exe=folder/m.CHROME_EXEC;exe.write_bytes(b'never run');exe.chmod(0o700)
   info=folder.parent/'Info.plist';valid={'CFBundleIdentifier':'com.google.Chrome','CFBundleVersion':m.CHROME_VERSION,'CFBundleShortVersionString':m.CHROME_VERSION,'CFBundleExecutable':m.CHROME_EXEC}
   for edits in ({'CFBundleIdentifier':'other'},{'CFBundleVersion':'wrong'},{'CFBundleShortVersionString':'wrong'},{'CFBundleExecutable':'other'}):
    info.write_bytes(plistlib.dumps(valid|edits))
    with patch.object(m,'command') as command:
     with self.assertRaises(m.Refuse):m.verified_chrome(app,{},root)
     command.assert_not_called()
   info.write_bytes(plistlib.dumps(valid))
   with patch.object(m,'command',side_effect=[b'',b'',b'arm64']) as command:
    self.assertEqual(m.verified_chrome(app,{},root),exe)
    phases=[c.args[0] for c in command.call_args_list];self.assertEqual(phases,['chromeSignature','chromeNestedSignature','chromeArchitecture'])
    argv=command.call_args_list[0].args[1];self.assertIn(m.CHROME_REQUIREMENT,argv);self.assertIn('--all-architectures',argv);self.assertIn('--strict',argv);self.assertIn('EQHXZ8M8AV',m.CHROME_REQUIREMENT)
    self.assertIn('--deep',command.call_args_list[1].args[1])
   with patch.object(m,'command',side_effect=[m.Refuse('bad signature')]) as command:
    with self.assertRaises(m.Refuse):m.verified_chrome(app,{},root)
    self.assertEqual(command.call_count,1)
   with patch.object(m,'command',side_effect=[b'',b'',b'x86_64']):
    with self.assertRaisesRegex(m.Refuse,'Chrome executable architecture'):m.verified_chrome(app,{},root)
 def test_chrome_mount_exact_ownership(self):
  root=Path('/stage');dmg=root/'x.dmg';mount=root/'volume'
  mine={'image-path':str(dmg),'system-entities':[{'dev-entry':'/dev/disk0'},{'mount-point':str(mount)}]}
  other={'image-path':'/other.dmg','system-entities':[{'mount-point':str(mount)}]}
  wrong={'image-path':str(dmg),'system-entities':[{'mount-point':'/other'}]}
  for images,ismount,outcome in [([],False,False),([mine],True,True),([],True,None),([other],True,None),([wrong],True,None),([mine,other],True,None),([mine],False,None)]:
   with patch.object(m,'command',return_value=plistlib.dumps({'images':images})),patch.object(m.os.path,'ismount',return_value=ismount):
    if outcome is None:
     with self.assertRaises(m.Refuse):m.chrome_mount_state(dmg,mount,{},root)
    else:self.assertEqual(m.chrome_mount_state(dmg,mount,{},root),outcome)
 def test_chrome_kernel_format_allowlist(self):
  root=Path('/stage');dmg=root/'x.dmg'
  allowed=(b'UDRW',b'UDRO',b'UDZO',b'ULFO',b'UDSP')
  self.assertEqual(m.CHROME_KERNEL_FORMATS,frozenset(allowed))
  for code in allowed:
   for raw in (code,code+b'\n'):
    with patch.object(m,'command',return_value=raw) as command:
     m.require_kernel_image_format(dmg,{},root)
     command.assert_called_once_with('chromeImageFormat',[m.HDI,'imageinfo','-format',dmg],{},root,15,128)
  for raw in (b'',b'ULMO\n',b'UDBZ',b'udzo',b'UDZO\n\n',b'UDZO UDRW',b' UDZO',b'Format: UDZO',b'UDZO\r\n',b'UDZO\x00'):
   with patch.object(m,'command',return_value=raw):
    with self.assertRaisesRegex(m.Refuse,'Chrome image kernel format unsupported or unknown'):m.require_kernel_image_format(dmg,{},root)
 def test_chrome_kernel_unsupported_no_attach(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp)
   with patch.object(m,'download_chrome'),patch.object(m,'chrome_mount_state',return_value=False),patch.object(m,'command',return_value=b'ULMO\n') as command,patch.object(m,'verified_chrome') as verify:
    with self.assertRaisesRegex(m.Refuse,'Chrome image kernel format unsupported or unknown'):m.prepare_chrome(root,{})
    self.assertEqual([c.args[0] for c in command.call_args_list],['chromeImageFormat']);verify.assert_not_called()
 def test_chrome_partial_attach_cleanup(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp)
   def cmd(phase,*args):
    if phase=='chromeImageFormat':return b'UDZO\n'
    if phase=='chromeImageAttach':raise m.CommandRefusal('phase=chromeImageAttach reason=nonzeroExit')
   with patch.object(m,'download_chrome'),patch.object(m,'chrome_mount_state',side_effect=[False,True,False]),patch.object(m,'command',side_effect=cmd) as command,patch.object(m,'verified_chrome') as verify:
    with self.assertRaisesRegex(m.CommandRefusal,'phase=chromeImageAttach'):m.prepare_chrome(root,{})
    self.assertEqual([c.args[0] for c in command.call_args_list],['chromeImageFormat','chromeImageAttach','chromeImageDetach'])
    verify.assert_not_called()
 def test_chrome_copy_and_reverify(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);dest=root/m.CHROME_NAME/'Contents'/'MacOS'/m.CHROME_EXEC
   with patch.object(m,'download_chrome'),patch.object(m,'chrome_mount_state',side_effect=[False,True,True,False]),patch.object(m,'command',side_effect=[b'UDZO\n',b'',b'',b'']) as command,patch.object(m.os,'statvfs',return_value=SimpleNamespace(f_flag=os.ST_RDONLY)),patch.object(m,'verified_chrome',side_effect=[None,dest]) as verify:
    self.assertEqual(m.prepare_chrome(root,{}),dest)
    self.assertEqual([c.args[0] for c in command.call_args_list],['chromeImageFormat','chromeImageAttach','chromeCopy','chromeImageDetach'])
    attach=command.call_args_list[1].args[1];self.assertIn('-kernel',attach);self.assertIn('-readonly',attach);self.assertIn('-noautoopen',attach)
    self.assertEqual([c.args[0] for c in verify.call_args_list],[root/'chrome-volume'/m.CHROME_NAME,root/m.CHROME_NAME])
 def test_policy(self):
  self.assertIn('(deny network*)',m.POLICY);self.assertIn('(remote ip "localhost:*")',m.POLICY);self.assertNotIn('192.0.2.1',m.POLICY)
 def test_versions(self):
  self.assertEqual(m.version({'stable':'9.1','revision':1}),'9.1_1');self.assertEqual(m.version({'stable':'4.1','revision':0}),'4.1')
if __name__=='__main__':unittest.main()
