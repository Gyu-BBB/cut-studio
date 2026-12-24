"""XCH-03: synthetic xmeml pair and real exclusive MCP SDK evidence, no host/media."""
import asyncio
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import subprocess
import sys
from unittest.mock import patch
import xml.etree.ElementTree as ET

import exchange
from mcp_approved_premiere_xml import ApprovedPremiereXmlStore
from premiere_xml_roundtrip import compare, compare_pair, project, MAX_XML
from mcp_read_store import ReadFault
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client,PRIVATE_PATH

TOKEN='e'*32
FLAG='--approve-premiere-xml-comparison'
TOOL='get_approved_premiere_xml_comparison'
PRIVATE_LABEL='PRIVATE-SYNTHETIC-LABEL'
PRIVATE_URI='/NEVER-OPEN-XML-REFERENCES'
ASSETS={
    'a':(dict(id='a',type='video',name='A & '+PRIVATE_LABEL,width=1280,height=720,duration=3,hasAudio=False),
         Path(PRIVATE_URI)/'A clip.mp4'),
    'b':(dict(id='b',type='video',name='B '+PRIVATE_LABEL,width=1280,height=720,duration=4,hasAudio=False),
         Path(PRIVATE_URI)/'B clip.mp4')}
SPEC={'name':'Sequence '+PRIVATE_LABEL,'fps':30,'width':1280,'height':720,
      'tracks':[dict(id='v1',type='visual',name='First'),dict(id='v2',type='visual',name='Second',muted=True)],
      'clips':[dict(id='c1',trackId='v1',assetId='a',kind='video',start=3/30,duration=10/30,sourceIn=4/30),
               dict(id='c2',trackId='v1',assetId='b',kind='video',start=18/30,duration=10/30,sourceIn=11/30),
               dict(id='c3',trackId='v2',assetId='a',kind='video',start=31/30,duration=6/30,sourceIn=21/30)],
      'markers':[dict(id='m1',time=0,name='first '+PRIVATE_LABEL),dict(id='m2',time=28/30,name='second')]}


def native_fixture():
    result=exchange.export_xml(copy.deepcopy(SPEC),ASSETS.__getitem__)
    assert not result['omittedItems']
    return result['xml']


BASE=native_fixture()


def edit(fn):
    root=ET.fromstring(BASE)
    fn(root)
    return ET.tostring(root,encoding='unicode')


def changed_clip(root):
    ci=root.find('.//clipitem');ci.find('in').text='5';ci.find('out').text='15'


def normalized_foreign_ids(root):
    root.attrib['version']='4'
    seq=root.find('sequence');seq.attrib['id']='new-sequence-id'
    root.remove(seq)
    wrapper=ET.SubElement(root,'project');ET.SubElement(wrapper,'name').text='Operator project'
    ET.SubElement(wrapper,'children').append(seq)
    for idx,ci in enumerate(root.iter('clipitem')):
        ci.attrib['id']='rewritten-'+str(idx)
    for f in root.iter('file'):
        f.attrib['id']='host-'+f.get('id')
        if f.find('pathurl') is not None:
            f.find('pathurl').text=f.findtext('pathurl').replace('file:///','file://localhost/')
    # ID-only reference can occur before its full definition.
    files=[f for f in root.iter('file') if f.get('id')=='host-cs-a']
    for c in list(files[0]):
        files[0].remove(c);files[1].append(c)


SAME=edit(normalized_foreign_ids)
CHANGED=edit(changed_clip)


def pair(before=BASE,after=SAME):
    return json.dumps(dict(schema='cut-studio-premiere-xml-comparison-v1',beforeXml=before,afterXml=after),
                     ensure_ascii=False).encode()


def seed(root,raw):
    for sub in ('projects','mcp-media-import'):(root/sub).mkdir(mode=0o700,exist_ok=True)
    f=root/'mcp-media-import'/(TOKEN+'.json')
    f.write_bytes(raw);f.chmod(0o600)
    return f


class ComparisonQA(unittest.TestCase):
    def test_native_picture_projection_and_benign_rewrite(self):
        p=project(BASE)
        self.assertEqual(p['timing'],((0,3,13,4,14),(0,18,28,11,21),(1,31,37,21,27)))
        self.assertEqual(p['duration'],37)
        self.assertEqual(p['points'],((0,'first '+PRIVATE_LABEL),(28,'second')))
        self.assertEqual(project(SAME),p)
        # Compare projection against actual ordinary native XML import, which
        # resolves only explicit test metadata, never opens referenced paths.
        back=exchange.import_xml(dict(xml=BASE,assetIds=list(ASSETS)),ASSETS.__getitem__,lambda x:x)
        self.assertEqual(back['ignoredFeatures'],0)
        rows=[]
        for c in back['project']['clips']:
            rows.append((int(c['trackId'][1:])-1,round(c['start']*30),round((c['start']+c['duration'])*30),
                         round(c['sourceIn']*30),round((c['sourceIn']+c['duration'])*30)))
        self.assertEqual(tuple(rows),p['timing'])
        with patch('builtins.open',side_effect=AssertionError('no file opens')):
            r=compare(BASE,SAME)
        self.assertTrue(r['allComparedMetadataMatches'])
        for key in ('hostRunVerified','actualRenderParityVerified','mediaOpened','pathsReturned','projectModified'):
            self.assertIs(r[key],False)
        self.assertNotIn(PRIVATE_LABEL,json.dumps(r));self.assertNotIn(PRIVATE_URI,json.dumps(r))

    def test_detects_actual_metadata_changes(self):
        def set_(path,value):
            return lambda r:setattr(r.find(path),'text',value)
        mutations=[
            ('cutTimingMatches',CHANGED),
            ('trackLayoutMatches',edit(set_('.//track/enabled','FALSE'))),
            ('sequenceDurationMatches',edit(set_('./sequence/duration','38'))),
            ('sequenceFormatMatches',edit(set_('./sequence/name','changed'))),
            ('sourceAssignmentsMatch',edit(set_('.//file/pathurl','file:///alternate/A%20clip.mp4'))),
            ('sourceMetadataMatches',edit(set_('.//file/media/video/samplecharacteristics/width','1920'))),
            ('pointMarkersMatch',edit(set_('.//marker/name','changed point')))]
        for field,xml in mutations:
            with self.subTest(field=field):
                result=compare(BASE,xml)
                self.assertFalse(result[field]);self.assertFalse(result['allComparedMetadataMatches'])
                self.assertFalse(result['hostRunVerified'])
        self.assertTrue(compare(BASE,CHANGED)['sourceAssignmentsMatch'])

    def test_refuses_unverified_or_unsafe_scope(self):
        def set_(path,value):return lambda r:setattr(r.find(path),'text',value)
        def add(path,tag):return lambda r:ET.SubElement(r.find(path),tag)
        failures=[
            BASE.replace('<!DOCTYPE xmeml>', '<!DOCTYPE xmeml SYSTEM "https://never.invalid/dtd">'),
            BASE.replace('<!DOCTYPE xmeml>', '<!DOCTYPE xmeml [<!ENTITY x SYSTEM "file:///no">]>'),
            BASE.replace('<sequence', '<?instruction pretend?><sequence',1),
            BASE.replace('<sequence','<!-- arbitrary --><sequence',1),
            'x'*(MAX_XML+1),
            edit(add('.//track','transitionitem')),edit(add('.//clipitem','filter')),
            edit(add('./sequence/media/audio','track')),edit(add('.//clipitem','link')),
            edit(add('.//clipitem','nestedsequence')),edit(add('.//file/media','audio')),
            edit(add('.//clipitem','in')),edit(set_('.//clipitem/enabled','FALSE')),
            edit(set_('./sequence/rate/ntsc','TRUE')),edit(set_('.//clipitem/out','9999')),
            edit(set_('.//marker/out','4')),edit(set_('.//file/pathurl','https://never.invalid/a.mp4')),
            edit(set_('.//file/pathurl','file://remote-host/no.mp4')),
            edit(set_('.//file/pathurl','file:///foo/%2e%2e/no.mp4')),
            edit(set_('.//file/pathurl','file:///foo/%ff.mp4')),
            edit(lambda r:r.findall('.//clipitem')[1].set('id',r.find('.//clipitem').get('id'))),
            edit(lambda r:r.findall('.//file')[-1].set('id','missing')),
            edit(lambda r:ET.SubElement(r,'sequence'))]
        for raw in failures:
            with self.subTest(raw=raw[:50]),self.assertRaises(ValueError):compare(BASE,raw)
        for raw in (b'{}',b'[]',b'{"schema":"a","schema":"a"}',b'\xff',b'x'*262145):
            with self.assertRaises((ValueError,UnicodeError)):compare_pair(raw)

    def test_operator_cli_exit_codes_and_redaction(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);before=root/'private-before.xml';after=root/'private-after.xml'
            before.write_text(BASE);after.write_text(SAME)
            def run():
                return subprocess.run([sys.executable,'-B','-m','qa.premiere_xml_comparison',str(before),str(after)],
                                      capture_output=True,text=True,check=False)
            result=run()
            self.assertEqual(result.returncode,0);self.assertEqual(json.loads(result.stdout),compare(BASE,SAME))
            after.write_text(CHANGED);result=run()
            self.assertEqual(result.returncode,1);self.assertFalse(json.loads(result.stdout)['allComparedMetadataMatches'])
            after.unlink();after.symlink_to(before);result=run()
            self.assertEqual(result.returncode,2);self.assertEqual(result.stdout,'')
            for private in (PRIVATE_LABEL,PRIVATE_URI,str(root)):
                self.assertNotIn(private,result.stderr)
            self.assertEqual(before.read_text(),BASE)

    def test_exact_staged_digest_and_boundary(self):
        raw=pair()
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);f=seed(root,raw)
            store=ApprovedPremiereXmlStore(root,(TOKEN,hashlib.sha256(raw).hexdigest()))
            try:
                self.assertEqual(store.get_approved_premiere_xml_comparison(TOKEN),compare(BASE,SAME))
                with self.assertRaisesRegex(ReadFault,'NOT_APPROVED'):store.get_approved_premiere_xml_comparison('a'*32)
                f.write_bytes(raw+b' ')
                with self.assertRaisesRegex(ReadFault,'DIGEST_MISMATCH'):store.get_approved_premiere_xml_comparison(TOKEN)
                f.write_bytes(raw);f.chmod(0o644)
                with self.assertRaisesRegex(ReadFault,'SOURCE_UNAVAILABLE'):store.get_approved_premiere_xml_comparison(TOKEN)
                f.chmod(0o600)
                other=root/'unapproved.json';other.write_bytes(raw);other.chmod(0o600)
                f.unlink();f.symlink_to(other)
                with self.assertRaises(ReadFault):store.get_approved_premiere_xml_comparison(TOKEN)
                f.unlink();f.hardlink_to(other)
                with self.assertRaises(ReadFault):store.get_approved_premiere_xml_comparison(TOKEN)
            finally:store.close()

    def test_actual_exclusive_sdk(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            async def run():
                seed(root,pair())
                async with stdio_client(parameters(root)) as (r,w):
                    async with ClientSession(r,w,read_timeout_seconds=8) as c:
                        await c.initialize();default={x.name for x in (await c.list_tools()).tools}
                        self.assertNotIn(TOOL,default)
                for after,known in ((SAME,True),(CHANGED,True),(BASE.replace('<!DOCTYPE xmeml>','<!DOCTYPE xmeml SYSTEM "file:///bad">'),False)):
                    raw=pair(after=after);f=seed(root,raw)
                    async with stdio_client(parameters(root,FLAG,TOKEN,hashlib.sha256(raw).hexdigest())) as (r,w):
                        async with ClientSession(r,w,read_timeout_seconds=8) as c:
                            await c.initialize();tools={x.name:x for x in (await c.list_tools()).tools}
                            self.assertEqual(set(tools),default|{TOOL})
                            self.assertTrue(tools[TOOL].annotations.read_only_hint)
                            self.assertFalse(tools[TOOL].annotations.open_world_hint)
                            for args in ({'approval_id':'a'*32},{'approval_id':TOKEN,'path':PRIVATE_PATH}):
                                bad=await c.call_tool(TOOL,args)
                                self.assertTrue(bad.is_error);self.assertNotIn(PRIVATE_PATH,bad.model_dump_json())
                            result=await c.call_tool(TOOL,{'approval_id':TOKEN})
                            self.assertEqual(result.is_error,not known)
                            if known:self.assertEqual(result.structured_content,compare(BASE,after))
                            else:self.assertIn('INVALID_OR_UNSUPPORTED',result.model_dump_json())
                            for secret in (PRIVATE_LABEL,PRIVATE_URI,str(root)):
                                self.assertNotIn(secret,result.model_dump_json())
                            f.write_bytes(raw+b' ')
                            bad=await c.call_tool(TOOL,{'approval_id':TOKEN})
                            self.assertTrue(bad.is_error);self.assertIn('DIGEST_MISMATCH',bad.model_dump_json())
                            f.write_bytes(raw)
                    self.assertEqual(f.read_bytes(),raw)
            asyncio.run(run())
            self.assertEqual({p.name for p in root.iterdir()},{'projects','mcp-media-import'})
            self.assertEqual(list((root/'projects').iterdir()),[])


if __name__=='__main__':unittest.main()
