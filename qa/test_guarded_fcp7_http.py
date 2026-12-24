"""Pure validation of guarded FCP7 HTTP acceptance; never launches fixture."""
import copy
import json
from pathlib import Path
import tempfile
import unittest

from qa import fcp7_http_fixture as fixture
from qa import guarded_fcp7_http as guard
from mcp_approved_fcp7 import render_relink_xml


def xml():
    p=dict(width=1280,height=720,fps=30,name='Cut Studio relink',
           tracks=[dict(id='v1',type='visual',name='Video')],
           clips=[dict(id=f'clip-{i}',kind='video',trackId='v1',assetId='source',
                       start=s/30,sourceIn=src/30,duration=d/30)
                  for i,(s,src,d) in enumerate(fixture.ROWS,1)])
    return render_relink_xml(p,dict(type='video',hasAudio=True,width=1280,height=720),12)


def positive_log(evidence=None):
    suffix=guard.PROOF+json.dumps(guard.EXPECTED if evidence is None else evidence)
    return '\n'.join([guard.PREFIX+s for s in guard.STAGES]+[suffix])


def project():
    clips=[]
    for i,(s,src,d) in enumerate(fixture.ROWS):
        rows=dict(assetId='owned',start=s/30,sourceIn=src/30,duration=d/30,volume=1)
        clips.extend([dict(rows,id=f'v{i}',kind='video',avPeerId=f'a{i}',audioDetached=True),
                      dict(rows,id=f'a{i}',kind='audio',avPeerId=f'v{i}',avOriginId=f'v{i}',audioFromVideo=True)])
    return dict(width=1280,height=720,fps=30,tracks=[{},{}],clips=clips)


class GuardedFcp7HttpTests(unittest.TestCase):
    def test_positive_marker_and_http_only_claim(self):
        result=guard.diagnostic(positive_log())
        self.assertTrue(result['stageSequenceValid'])
        self.assertEqual(result['proof'],guard.EXPECTED)
        for field in ('nativeMcpGraphExact','sdkSaveReopen','adobeHostVerified','renderVerified'):
            self.assertIs(result['proof'][field],False)

    def test_incomplete_or_reordered_stages_fail_closed(self):
        log=positive_log()
        for changed in (log.replace(guard.PREFIX+'upload\n',''),
                        log.replace(guard.PREFIX+'upload',guard.PREFIX+'native',1),
                        log.replace(guard.PREFIX+'accepted',guard.PREFIX+'cleanup',1)):
            self.assertIsNone(guard.diagnostic(changed)['proof'])

    def test_duplicate_wrong_types_and_extra_scope_refused(self):
        for key,value in (('cutsPerLane',True),('renderVerified',True),
                          ('sdkSaveReopen',True),('extra','private')):
            ev={**guard.EXPECTED,key:value}
            self.assertIsNone(guard.diagnostic(positive_log(ev))['proof'])
        log=positive_log()
        self.assertIsNone(guard.diagnostic(log+'\n'+guard.PROOF+json.dumps(guard.EXPECTED))['proof'])
        repeated=log.replace('"cutsPerLane": 2','"cutsPerLane": 2,"cutsPerLane": 2',1)
        self.assertIsNone(guard.diagnostic(repeated)['proof'])

    def test_mismatch_fixed_fields_no_raw(self):
        value={'route':'import','expected':200,'actual':400}
        log=guard.PREFIX+'policy\n'+guard.MATCH+json.dumps(value)+'\nprivate user data'
        report=guard.diagnostic(log)
        self.assertEqual(report['httpMismatch'],value)
        self.assertIsNone(report['proof'])
        self.assertNotIn('private user data',str(report))
        self.assertIsNone(guard.diagnostic(log.replace('import','other-private'))['httpMismatch'])
        self.assertIsNone(guard.diagnostic(positive_log()+'\n'+guard.MATCH+json.dumps(value))['proof'])

    def test_fixed_command_and_environment(self):
        owned=Path('/private/tmp/fcp7-http-owned-mock')
        command=guard.command(owned)
        self.assertEqual(command[:3],[guard.MAC,'-p',guard.FILTER])
        self.assertEqual(command[3:6],[guard.PY,'-I','-B'])
        self.assertEqual(command[-2:],['--fixture',str(owned)])
        env=guard.environment(owned)
        self.assertEqual(env['CUT_STUDIO_QA_OWNED_TEMP'],str(owned))
        self.assertEqual(env['CUT_STUDIO_QA_LOOPBACK_ONLY'],'1')
        for name in ('CUT_STUDIO_DATA','PYTHONPATH','DYLD_LIBRARY_PATH','HTTP_PROXY'):
            self.assertNotIn(name,env)

    def test_negative_mutations_pinned_and_targeted(self):
        raw=xml();bad_out,bad_alias=fixture.negative_xml(raw)
        self.assertEqual(raw.count(b'<out>6</out>'),2)
        self.assertEqual(bad_out.count(b'<out>6</out>'),1)
        self.assertEqual(bad_alias.count(b'file:///never-opened/alternate.mp4'),1)
        self.assertEqual(bad_alias.count(b'<name>source.mp4</name>'),raw.count(b'<name>source.mp4</name>'))
        with self.assertRaises(AssertionError):
            fixture.negative_xml(b'not-canonical')

    def test_graph_exact_timing_source_identity_and_peer(self):
        data=project()
        expected=fixture.exact_graph(data,'owned')
        self.assertEqual(len(expected),4)
        for field,value in [('sourceIn',1/60),('duration',1/30),('assetId','other'),('avPeerId','a1')]:
            bad=copy.deepcopy(data);bad['clips'][0][field]=value
            with self.assertRaises((AssertionError,KeyError)):
                fixture.exact_graph(bad,'owned')

    def test_owned_inventory_hashes_changes_and_refuses_symlink(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            (root/'media').mkdir(mode=0o700)
            file=root/'media'/'test.bin';file.write_bytes(b'owned')
            before=fixture.inventory(root)
            file.write_bytes(b'other')
            self.assertNotEqual(fixture.inventory(root),before)
            (root/'media'/'link').symlink_to(file)
            with self.assertRaises(AssertionError):fixture.inventory(root)


if __name__=='__main__':unittest.main()
