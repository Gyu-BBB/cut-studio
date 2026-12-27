"""Prepared deterministic group schema tests; run only after source review."""
import copy
import unittest
import clip_groups as g

class GroupSchema(unittest.TestCase):
    def fixture(self,fps=30):
        tracks=[{'id':'v','type':'visual'},{'id':'a','type':'audio'}]
        def c(id,kind,track,start,length,src,**extra):
            return dict(id=id,kind=kind,trackId=track,start=start/fps,duration=length/fps,sourceIn=src/fps,**extra)
        clips=[c('v','video','v',2,4,3,assetId='shared',avPeerId='a',audioDetached=True),
               c('a','audio','a',2,4,3,assetId='shared',avPeerId='v',audioFromVideo=True,avOriginId='v'),
               c('i','image','v',10,4,0,assetId='image')]
        members=[dict(clipId='a',trackId='a',kind='audio',assetId='shared',offsetFrames=0,durationFrames=4,sourceInFrame=3,avPeerId='v'),
                 dict(clipId='i',trackId='v',kind='image',assetId='image',offsetFrames=8,durationFrames=4,sourceInFrame=0,avPeerId=None),
                 dict(clipId='v',trackId='v',kind='video',assetId='shared',offsetFrames=0,durationFrames=4,sourceInFrame=3,avPeerId='a')]
        return [{'id':'g','members':members}],clips,tracks
    def test_exact_offsets_and_source_preservation(self):
        for fps in (24,25,30,50,60):
            groups,clips,tracks=self.fixture(fps)
            self.assertEqual(g.normalize(groups,clips,tracks,fps),groups)
            original=copy.deepcopy(clips)
            for c in clips:c['start']+=6/fps
            self.assertEqual(g.normalize(groups,clips,tracks,fps),groups)
            self.assertEqual(g.normalize([],clips,tracks,fps),[])
            self.assertEqual([round(c['start']*fps) for c in clips],[8,8,16])
            self.assertEqual([c['sourceIn'] for c in original],[c['sourceIn'] for c in clips])
    def test_exact_refusals(self):
        edits=(
          lambda gs,cs,ts:gs[0]['members'].pop(),
          lambda gs,cs,ts:gs[0]['members'].reverse(),
          lambda gs,cs,ts:gs[0]['members'][0].update(offsetFrames=True),
          lambda gs,cs,ts:cs[0].update(start=3/30),
          lambda gs,cs,ts:cs[0].update(avPeerId='bad'),
          lambda gs,cs,ts:cs[1].update(sourceIn=4/30),
          lambda gs,cs,ts:ts[0].update(psdRaster={'ordinaryExact':True}),
          lambda gs,cs,ts:cs[2].update(start=3/30),
          lambda gs,cs,ts:cs[2].update(transition={'fromId':'v'}),
          lambda gs,cs,ts:gs[0]['members'][0].update(extra=True))
        for edit in edits:
            groups,clips,tracks=self.fixture();edit(groups,clips,tracks)
            with self.assertRaises(ValueError):g.normalize(groups,clips,tracks,30)
        groups,clips,tracks=self.fixture();raw=copy.deepcopy(clips);raw[2]['start']=10.5/30
        with self.assertRaises(ValueError):g.normalize(groups,clips,tracks,30,raw_clips=raw)
    def test_raw_declaration_and_render_refusals(self):
        groups,clips,tracks=self.fixture()
        p=dict(version=2,id='p',clipGroups=groups,clips=clips,tracks=tracks,assets=[{'id':'shared'},{'id':'image'}])
        g.raw_scope(p);g.authored_safe(p,copy.deepcopy(p))
        for edit in (
            lambda d:d['clips'][2].update(transition=None),
            lambda d:d['clips'][2].update(audioCrossfade={'wrong':'discarded'}),
            lambda d:d['clips'][2].update(adjustmentLayer={}),
            lambda d:d['tracks'][0].update(role='unknown'),
            lambda d:d.update(trackGroups=[]),
            lambda d:d['clips'][2].update(multicamGroup=None)):
            raw=copy.deepcopy(p);edit(raw)
            with self.assertRaises(ValueError):g.raw_scope(raw)
        for edit in (lambda d:d['clips'][2].update(opacity=0.4),lambda d:d['tracks'][0].update(unknown='x'),
                     lambda d:d.update(ignored={'unknown':1}),lambda d:d['assets'].reverse()):
            raw=copy.deepcopy(p);edit(raw)
            with self.assertRaises(ValueError):g.authored_safe(raw,p)
        added=copy.deepcopy(p);added['clips'][0]['opacity']=1
        g.authored_safe(p,added)
        for fmt in g.FLAT_FORMATS:
            self.assertEqual(g.render_project({**p,'exportFormat':fmt}),p)
        for format in ('rec709Copy','rec709TrimCrop','rec709HardCuts','hdr10SourceCopy','hdr10SourceTrim','hdr10HardCuts','hdr10NativeCrop','wavTrackStems','missing'):
            with self.assertRaises(ValueError):g.render_project({**p,'exportFormat':format})
        with self.assertRaises(ValueError):g.render_project({**p,'exportFormat':'wavPcm24','measureProgramLoudness':True})
    def test_native_revision_exact_changes(self):
        groups,clips,tracks=self.fixture();p=dict(version=2,id='p',clipGroups=groups,clips=clips,tracks=tracks)
        expected=g.revision(p);self.assertEqual(len(expected),64)
        self.assertEqual(g.revision(dict(reversed(list(p.items())))),expected)
        edited=copy.deepcopy(p);edited['clipGroups']=[]
        self.assertNotEqual(g.revision(edited),expected)
        with self.assertRaises(ValueError):g.revision({**p,'version':1})

if __name__=='__main__':unittest.main()
