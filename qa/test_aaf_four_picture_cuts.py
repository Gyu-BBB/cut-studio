"""Ordinary four-picture lane AAF native timing and exact relink; no media."""
import copy
import hashlib
import json
import os
import unittest
from unittest.mock import Mock

import aaf_export
import aaf_inspect
import aaf_relink
import mcp_approved_aaf_import
import mcp_approved_aaf_export
from mcp_read_store import ReadFault

# Relative integer output frame, source frame, length, source index.
PICTURE=((2,3,4,0),(8,5,3,1),(13,10,4,0),(19,6,5,1))
SOUND=((0,2,4,0),(6,8,4,1),(12,12,4,0),(18,16,6,1))


def project(fps):
    assets={}
    for kind in ('video','audio'):
        for index,duration in enumerate((2,3)):
            aid=kind[0]+str(index+1)
            meta={'rgbVideoSource':{'fps':fps,'frames':duration*fps}} if kind=='video' else {
                'aafPcmSource':{'samples':duration*48000},'aafMonoSource':True}
            assets[aid]=({'id':aid,'type':kind,'duration':duration,'hasAudio':kind=='audio',**meta},None)
    clips=[dict(id=kind[0]+'cut'+str(i),kind=kind,assetId=kind[0]+str(src+1),trackId=kind[0],
                start=at/fps,sourceIn=source/fps,duration=span/fps)
           for kind,rows in (('video',PICTURE),('audio',SOUND))
           for i,(at,source,span,src) in enumerate(rows)]
    # Timeline order, not array insertion order, defines the source numbering.
    draft=dict(version=1,id='picture-cut-fixture',name='AAF four picture cuts',width=1280,height=720,fps=fps,
               tracks=[dict(id='v',type='visual'),dict(id='a',type='audio')],
               assets=[dict(id=aid) for aid in assets],clips=clips[::-1])
    return draft,assets


def rows(doc,fps):
    return sorted((c['kind'],c['assetId'],*(round(c[k]*fps) for k in ('start','sourceIn','duration')))
                  for c in doc['clips'])


def expected(kind,fps):
    unit=1 if kind=='video' else 48000//fps
    cuts=PICTURE if kind=='video' else SOUND
    return [[at*unit,src*unit,span*unit,index] for at,src,span,index in cuts]


@unittest.skipUnless(os.environ.get('CUT_STUDIO_AAF_PYTHON'),'isolated pinned pyaaf2 needed')
class AafFourPictureCuts(unittest.TestCase):
    def test_eight_ordinary_cuts_two_explicit_sources_per_lane_three_clocks(self):
        from server import validate
        mapping=json.dumps({'video-1':'v1','video-2':'v2','audio-1':'a1','audio-2':'a2'})
        for fps in (24,25,30):
            with self.subTest(fps=fps):
                draft,assets=project(fps)
                original=copy.deepcopy(draft)
                native=lambda p:validate(p,isolated_assets=assets)
                plan=aaf_export.ready(draft,native)
                self.assertEqual(draft,original)
                for kind in ('video','audio'):
                    clock=fps if kind=='video' else 48000
                    self.assertEqual(plan['tracks'][kind],{
                        'sourceTotals':[2*clock,3*clock],'cuts':expected(kind,fps)})
                raw=aaf_export.export(plan)
                report=aaf_relink.check(raw)
                self.assertEqual((report['fps'],report['length']),(fps,24))
                self.assertEqual(report['revision'],hashlib.sha256(raw).hexdigest())
                for kind in ('video','audio'):
                    lane=report['tracks'][kind];clock=fps if kind=='video' else 48000
                    self.assertEqual(lane['editRate'],[clock,1])
                    self.assertEqual(lane['sources'],[{'key':kind+'-1','sourceTotal':2*clock},
                                                      {'key':kind+'-2','sourceTotal':3*clock}])
                    self.assertEqual([[c['offset'],c['sourceStart'],c['length'],c['sourceKey']] for c in lane['cuts']],
                                    [[at,src,span,kind+'-'+str(index+1)] for at,src,span,index in expected(kind,fps)])
                out=aaf_relink.relink(raw,'','','1280x720',report['revision'],assets.__getitem__,native,source_map=mapping)
                self.assertEqual(rows(out,fps),rows(draft,fps))
                self.assertEqual(len(out['clips']),8)
                for c in out['clips']:
                    self.assertEqual(tuple(c[k] for k in ('start','sourceIn','duration')),
                                     tuple(round(c[k]*fps)/fps for k in ('start','sourceIn','duration')))
                canonical=aaf_export.export(aaf_export.ready(out,native))
                reread=aaf_relink.check(canonical)
                self.assertEqual(reread['tracks'],report['tracks'])
                self.assertEqual(reread['length'],report['length'])
                self.assertEqual(reread['fps'],fps)
                if fps==25:
                    with self.assertRaisesRegex(ReadFault,'AAF_IMPORT_SCOPE'):
                        mcp_approved_aaf_import._scope(aaf_inspect.inspect(raw,offline=True,bindings=True))
                    with self.assertRaisesRegex(ReadFault,'AAF_EXPORT_SCOPE'):
                        mcp_approved_aaf_export.projection(draft,'v1','a1')
                # Explicit original mapping remains mandatory and injective.
                read,check=Mock(),Mock()
                alias=json.dumps({'video-1':'v1','video-2':'v1','audio-1':'a1','audio-2':'a2'})
                with self.assertRaisesRegex(aaf_inspect.InspectorError,'^selection$'):
                    aaf_relink.relink(raw,'','','1280x720',report['revision'],read,check,source_map=alias)
                read.assert_not_called();check.assert_not_called()

    def test_five_cut_and_third_source_typed_refusals_before_lookup(self):
        audio={'sourceTotal':48000,'cuts':[[0,0,1920]]}
        for picture in ({'sourceTotal':25,'cuts':[[i,2*i,1] for i in range(5)]},
                        {'sourceTotals':[25,50,75],'cuts':[[i,2*i,1,i] for i in range(3)]}):
            with self.subTest(picture=picture):
                raw=aaf_export.export({'fps':25,'tracks':{'video':picture,'audio':audio}})
                read,check=Mock(),Mock()
                with self.assertRaisesRegex(aaf_inspect.InspectorError,'^offline$'):
                    aaf_relink.check(raw)
                with self.assertRaisesRegex(aaf_inspect.InspectorError,'^offline$'):
                    aaf_relink.relink(raw,'v','a','1280x720',hashlib.sha256(raw).hexdigest(),read,check)
                read.assert_not_called();check.assert_not_called()

    def test_paired_stereo_picture_bound_remains_two(self):
        audio={'sourceTotals':[48000],'sourceBits':[16],'cuts':[[0,0,1920,0]],'pairedStereo':True}
        picture={'sourceTotal':25,'cuts':[[i,2*i,1] for i in range(3)]}
        raw=aaf_export.export({'fps':25,'tracks':{'video':picture,'audio':audio}})
        with self.assertRaisesRegex(aaf_inspect.InspectorError,'^offline$'):
            aaf_relink.check(raw)

    def test_native_export_rejects_bounds_overlap_and_paired_expansion(self):
        from server import validate
        draft,assets=project(25)
        native=lambda p:validate(p,isolated_assets=assets)
        fifth=copy.deepcopy(draft);fifth['clips'].append(dict(fifth['clips'][-1],id='fifth',start=0,duration=1/25))
        mocked=Mock()
        with self.assertRaisesRegex(aaf_export.ExportError,'^scope$'):
            aaf_export.ready(fifth,mocked)
        mocked.assert_not_called()
        third=copy.deepcopy(draft);third['assets'].append({'id':'v3'})
        more={**assets,'v3':({'id':'v3','type':'video','duration':1,'hasAudio':False,'rgbVideoSource':{'fps':25,'frames':25}},None)}
        third['clips'][-1]['assetId']='v3'
        with self.assertRaisesRegex(aaf_export.ExportError,'^scope$'):
            aaf_export.ready(third,lambda p:validate(p,isolated_assets=more))
        overlap=copy.deepcopy(draft);overlap['clips'][-2]['start']=3/25
        with self.assertRaisesRegex(aaf_export.ExportError,'^timing$'):
            aaf_export.ready(overlap,native)
        with self.assertRaisesRegex(aaf_export.ExportError,'^scope$'):
            aaf_export.ready(draft,mocked,paired_stereo=True)
        mocked.assert_not_called()


if __name__=='__main__':unittest.main()
