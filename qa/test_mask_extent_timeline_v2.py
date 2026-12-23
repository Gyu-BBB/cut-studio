import copy
import json
import unittest

import mask_extent_timeline_v2 as v2
from mcp_read_store import ReadFault,_snapshot

ASSET={'id':'a'*32,'type':'video','width':32,'height':24,'duration':8/30,'hasAudio':False,
       'reverseSource':{'fps':30,'frames':8},'filename':'only-protected.mp4'}
TOKEN='b'*64
KEYS=[dict(t=0,x=.5,y=.5,width=.25,height=.75),dict(t=2,x=.5,y=.5,width=.75,height=.25)]
def fixture(**kwargs):
    args=dict(project_id='1'*32,track_id='2'*32,clip_id='3'*32,name='Fresh creative alpha',
         protected_asset=ASSET,source_token=TOKEN,source_in_frame=2,duration_frames=3,
         shape='rectangle',keys=KEYS,approve=True,start_frame=7)
    return v2.create_project(**(args|kwargs))

class ExtentTimelineV2(unittest.TestCase):
    def setUp(self):
        self.doc=fixture();self.scope=dict(protected_asset=ASSET,source_token=TOKEN)
        self.rev=v2.revision(self.doc,**self.scope)
    def edit(self,request,**kwargs):
        return v2.apply_edit(self.doc,request,**(self.scope|dict(expected_revision=self.rev,approve=True)|kwargs))
    def test_new_contract_and_frame_clock(self):
        self.assertEqual(self.doc['version'],2)
        self.assertNotIn('filename',self.doc['assets'][0])
        self.assertNotIn('url',self.doc['assets'][0])
        self.assertIsNone(v2.sample_project_frame(self.doc,6,**self.scope))
        self.assertIsNone(v2.sample_project_frame(self.doc,10,**self.scope))
        self.assertEqual(v2.sample_project_frame(self.doc,8,**self.scope),
           dict(projectFrame=8,localFrame=1,sourceFrame=3,shape='rectangle',x=.5,y=.5,width=.5,height=.5))
        self.assertEqual(v2.validate_project(self.doc,**self.scope),self.doc)
        image={k:v for k,v in ASSET.items() if k!='reverseSource'}|{'type':'image','duration':5}
        doc=fixture(protected_asset=image,source_in_frame=0)
        self.assertEqual(v2.sample_project_frame(doc,9,protected_asset=image,source_token=TOKEN)['sourceFrame'],0)
    def test_explicit_command_gate_preserves_identity_and_geometry(self):
        before=copy.deepcopy(self.doc)
        moved=self.edit(dict(action='move',startFrame=40))
        self.assertEqual(v2.sample_project_frame(moved,41,**self.scope)['sourceFrame'],3)
        self.assertEqual(moved['clips'][0]['maskExtentKeys'],KEYS)
        changed=self.edit(dict(action='extent',shape='ellipse',keys=KEYS))
        self.assertEqual(changed['clips'][0]['maskShape'],'ellipse')
        self.assertNotEqual(v2.revision(changed,**self.scope),self.rev)
        self.assertEqual(self.edit(dict(action='rename',name='New name'))['name'],'New name')
        for bad in [dict(action='split',frame=8),dict(action='trim',durationFrames=2),dict(action='delete'),
                 dict(action='duplicate'),dict(action='extent',shape='none',keys=[]),dict(action='extent',shape='rectangle',keys=KEYS,maskInvert=True),
                 dict(action='move',startFrame=True),dict(action='move',startFrame=61),dict(action='rename',name=' x ')]:
            with self.assertRaises(v2.TimelineExtentError):self.edit(bad)
        with self.assertRaisesRegex(v2.TimelineExtentError,'REVISION_CHANGED'):self.edit(dict(action='move',startFrame=1),expected_revision='sha256:'+'1'*64)
        with self.assertRaisesRegex(v2.TimelineExtentError,'APPROVAL_REQUIRED'):self.edit(dict(action='move',startFrame=1),approve=False)
        self.assertEqual(self.doc,before)
    def test_no_existing_privacy_or_old_formats(self):
        for mutate in [lambda p:p.update(version=1),lambda p:p['clips'][0].update(maskShape='none'),
                       lambda p:p['clips'][0].update(effects=[{'type':'privacyMosaic'}]),
                       lambda p:p['clips'][0].update(maskKeys=[]),lambda p:p['clips'][0].update(maskInvert=False),
                       lambda p:p['clips'][0].update(cropLeft=.1),lambda p:p['clips'].append(p['clips'][0]),
                       lambda p:p['assets'][0].update(url='/ordinary/media'),lambda p:p['tracks'][0].update(muted=True),
                       lambda p:p['alphaSourceBinding'].update(sourceToken='0'*64)]:
            p=copy.deepcopy(self.doc);mutate(p)
            with self.assertRaises(v2.TimelineExtentError):v2.validate_project(p,**self.scope)
        for bad in (ASSET|{'previewUrl':'/proxy'},ASSET|{'hasAudio':True},ASSET|{'id':'c'*32}):
            with self.assertRaises(v2.TimelineExtentError):v2.validate_project(self.doc,protected_asset=bad,source_token=TOKEN)
        with self.assertRaises(v2.TimelineExtentError):fixture(approve=False)
        import server
        with self.assertRaises(ValueError):server.validate(self.doc)
        with self.assertRaises(ReadFault):_snapshot(json.dumps(self.doc).encode(),self.doc['id'])
        # Even v2 metadata without the known extent key must fail old version gate.
        stripped=copy.deepcopy(self.doc);stripped['clips'][0].pop('maskExtentKeys')
        with self.assertRaises(ValueError):server.validate(stripped)
        with self.assertRaises(ReadFault):_snapshot(json.dumps(stripped).encode(),stripped['id'])
    def test_output_allowlist_no_render(self):
        for kind in ['mp4','edl','xmeml','fcpxml','aaf','psd','psb','projectZip','otio','ordinary-save']:
            with self.assertRaisesRegex(v2.TimelineExtentError,'OUTPUT_UNSUPPORTED'):
                v2.plan_output(self.doc,kind,**self.scope,expected_revision=self.rev,approve=True)
        for kind in ['native-preview','native-rgba-png-sequence']:
            result=v2.plan_output(self.doc,kind,**self.scope,expected_revision=self.rev,approve=True)
            self.assertEqual((result['startFrame'],result['endFrameExclusive'],result['sourceInFrame']),(7,10,2))
            self.assertFalse(result['sourceFileChecked']);self.assertFalse(result['renderCreated'])
            self.assertEqual(result['workbench']['keys'],KEYS)
