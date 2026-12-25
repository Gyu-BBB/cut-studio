"""Independent typed metadata author/oracle, no media files or rendering."""
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import aaf_export
import aaf_inspect
import aaf_relink
import exchange_preflight
from mcp_approved_aaf_import import _scope
from mcp_read_store import ReadFault

FPS=25
UNIT=1920
TOTAL=48000
ORIGIN=375
ROWS=[(2,4,3),(8,10,4)]
AUDIO={'id':'audio','type':'audio','name':'fixture WAV','duration':1,'hasAudio':True,
       'width':0,'height':0,'aafMonoSource':True,'aafPcmSource':{'samples':TOTAL}}
AUTHOR="""
import sys,aaf2
assert aaf2.__version__=='1.7.1'
mode=sys.argv[2]
with aaf2.open(sys.argv[1],'w') as f:
    c=f.create.CompositionMob('Independently authored sound edit');f.content.mobs.append(c)
    source=f.create.SourceMob('offline sound');source.descriptor=f.create.ImportDescriptor()
    ss=source.create_timeline_slot(48000,11);ss.segment=f.create.Filler('Sound',48000);f.content.mobs.append(source)
    master=f.create.MasterMob('offline master');ms=master.create_timeline_slot(48000,7)
    ms.segment=source.create_source_clip(11,start=0,length=48000);f.content.mobs.append(master)
    slot=c.create_timeline_slot(48000 if mode!='rate' else 44100,5);seq=f.create.Sequence(media_kind='Sound');slot.segment=seq
    cursor=0
    for at,src,span in [(2,4,3),(8,10,4)]:
        if at*1920>cursor:seq.components.append(f.create.Filler('Sound',at*1920-cursor))
        cut=master.create_source_clip(7,start=src*1920+(1 if mode=='subframe' else 0),length=span*1920)
        if mode=='routing':cut['ChannelIDs'].value=[1]
        seq.components.append(cut);cursor=(at+span)*1920
    if mode=='tail':
        seq.components.append(f.create.Filler('Sound',1920));cursor+=1920
    seq.length=cursor
    if mode!='missing-timecode':
        tc=c.create_timeline_slot(25,9);tc.segment=f.create.Timecode(25,mode=='drop',cursor//1920);tc.segment.start=375
    if mode=='extra-slot':
        extra=c.create_timeline_slot(25,21);extra.segment=f.create.Filler('Picture',12)
"""
VERIFY="""
import json,sys,aaf2
assert aaf2.__version__=='1.7.1'
rows=json.loads(sys.argv[2])
with aaf2.open(sys.argv[1],'r') as f:
    assert len(f.content.mobs)==3 and not len(f.content.essencedata)
    comp,=list(f.content.compositionmobs());sound,tc=comp.slots
    assert sound.media_kind=='Sound' and sound.origin==0 and sound.edit_rate==48000
    seq=sound.segment;assert type(seq) is aaf2.components.Sequence
    parts=iter(seq.components);cursor=0;masters=set()
    for at,src,span in rows:
        if at*1920>cursor:
            gap=next(parts);assert type(gap)is aaf2.components.Filler and gap.media_kind=='Sound' and gap.length==at*1920-cursor
        clip=next(parts);assert type(clip)is aaf2.components.SourceClip and clip.media_kind=='Sound'
        assert (clip.start,clip.length)==(src*1920,span*1920)
        master=clip.mob;masters.add(str(master.mob_id));ms,=master.slots
        link=ms.segment;assert link.start==0 and link.length==48000
        source=link.mob;ss,=source.slots;assert type(ss.segment)is aaf2.components.Filler and ss.segment.length==48000
        assert ss.edit_rate==48000 and ms.edit_rate==48000 and clip.slot_id==ms.slot_id and link.slot_id==ss.slot_id
        assert type(source.descriptor)is aaf2.essence.ImportDescriptor
        loc=source.descriptor.get('Locator');assert loc is None or len(loc)==0
        cursor=(at+span)*1920
    assert next(parts,None) is None and seq.length==cursor and len(masters)==1
    assert tc.media_kind=='Timecode' and tc.origin==0 and tc.edit_rate==25
    assert tc.segment.start==375 and tc.segment.drop is False and tc.segment.fps==25 and tc.segment.length==cursor//1920
print('exact')
"""


def project():
    return {'id':'fixture','version':1,'name':'fixture','fps':FPS,'width':1280,'height':720,
            'assets':[{'id':'audio'}],'tracks':[{'id':'a1','type':'audio'}],
            'clips':[{'id':f'c{i}','kind':'audio','trackId':'a1','assetId':'audio','start':at/FPS,
                      'sourceIn':src/FPS,'duration':span/FPS} for i,(at,src,span) in enumerate(ROWS)],
            'aafTimecode':{'fps':FPS,'startFrame':ORIGIN}}


def validate(p):
    from server import validate
    return validate(p,isolated_assets={'audio':(dict(AUDIO),None)})


class AudioOnlyPure(unittest.TestCase):
    def test_explicit_profile_exact_and_old_refuses(self):
        p=project();expected={'fps':25,'audioOnly':True,'compositionStartFrame':ORIGIN,
                              'tracks':{'audio':{'sourceTotals':[TOTAL],
                              'cuts':[[at*UNIT,src*UNIT,span*UNIT,0] for at,src,span in ROWS]}}}
        self.assertEqual(aaf_export.ready(p,validate,audio_only=True),expected)
        with self.assertRaises(aaf_export.ExportError):aaf_export.ready(p,validate)
        for opts in ({'paired_stereo':True},{'preserve_references':True}):
            with self.assertRaises(aaf_export.ExportError):aaf_export.ready(p,validate,audio_only=True,**opts)
        for mutate in (lambda p:p.update(fps=30),lambda p:p.update(markers=[{}]),
                       lambda p:p['tracks'][0].update(locked=True),lambda p:p['tracks'][0].update(audioGainDb=2),
                       lambda p:p['clips'][0].update(volume=.5),lambda p:p['clips'][0].update(audioFadeIn=.1),
                       lambda p:p['clips'][0].update(start=.081),lambda p:p['clips'][1].update(start=.12),
                       lambda p:p['clips'][1].update(sourceIn=.96),lambda p:p['clips'].append(copy.deepcopy(p['clips'][1])),
                       lambda p:p['tracks'].append({'id':'visual','type':'visual'}),
                       lambda p:p.update(aafReferenceBinding={})):
            bad=copy.deepcopy(p);mutate(bad)
            with self.assertRaises(aaf_export.ExportError):aaf_export.ready(bad,validate,audio_only=True)
        for mutate in (lambda p:p['tracks']['audio'].update(trackGainPpm=10000),
                       lambda p:p['tracks']['audio']['cuts'][0].__setitem__(1,1),
                       lambda p:p['tracks']['audio']['cuts'][0].__setitem__(3,1),
                       lambda p:p['tracks'].update(video={}),
                       lambda p:p.update(compositionStartFrame=86400*25)):
            bad=copy.deepcopy(expected);mutate(bad)
            with self.assertRaises(aaf_export.ExportError):aaf_export.check_audio_only_plan(bad)

    def test_preflight_is_read_only_and_reports_no_video(self):
        with patch.object(aaf_export,'configured_worker',return_value=Path('/fixed/mock')):
            got=exchange_preflight.check({'format':'aaf-audio-only','project':project()},None,
                lambda raw,paired,**opts:aaf_export.preflight(raw,validate,paired,**opts))
        self.assertEqual(got,{'format':'aaf-audio-only','status':'review','worker':'configured-not-tested',
                              'videoCuts':0,'audioCuts':2,'manualRelink':True})


@unittest.skipUnless(os.environ.get('CUT_STUDIO_AAF_PYTHON'),'existing pinned pyaaf2 needed')
class TypedAudioOnly(unittest.TestCase):
    def worker(self,code,path,*args):
        return subprocess.run([os.environ['CUT_STUDIO_AAF_PYTHON'],'-I','-B','-c',code,str(path),*args],
            cwd=path.parent,env={'PATH':'/usr/bin:/bin','LC_ALL':'C'},timeout=5,check=True,capture_output=True)

    def test_independent_input_relink_edit_export_and_no_picture(self):
        with tempfile.TemporaryDirectory(prefix='cut-aaf-audio-only-') as root:
            path=Path(root)/'source.aaf';self.worker(AUTHOR,path,'valid');raw=path.read_bytes()
            report=aaf_relink.check(raw);self.assertTrue(report['audioOnly'])
            self.assertEqual((report['fps'],report['length'],report['compositionStartFrame']),(25,12,ORIGIN))
            self.assertEqual(set(report['tracks']),{'audio'})
            lane=report['tracks']['audio'];self.assertEqual(lane['editRate'],[48000,1])
            self.assertEqual([[c['offset'],c['sourceStart'],c['length']] for c in lane['cuts']],
                             [[at*UNIT,src*UNIT,span*UNIT] for at,src,span in ROWS])
            with self.assertRaises(ReadFault):_scope(report)
            reader=lambda aid:(dict(AUDIO),None)
            for wrong in ({'video-1':'audio','audio-1':'audio'},{'audio-1':'other'},{}):
                with self.assertRaises(aaf_inspect.InspectorError):
                    aaf_relink.relink(raw,'','','1280x720',report['revision'],
                        lambda aid:reader(aid) if aid=='audio' else (_ for _ in ()).throw(FileNotFoundError()),
                        validate,source_map=json.dumps(wrong))
            doc=aaf_relink.relink(raw,'','','1280x720',report['revision'],reader,validate,
                    source_map=json.dumps({'audio-1':'audio'}))
            self.assertEqual([t['type'] for t in doc['tracks']],['audio'])
            self.assertEqual(doc['aafTimecode'],{'fps':25,'startFrame':ORIGIN})
            self.assertNotIn('aafReferenceBinding',doc)
            bad=copy.deepcopy(AUDIO);bad['aafMonoSource']=False
            with self.assertRaises(aaf_inspect.InspectorError):
                aaf_relink.relink(raw,'','audio','1280x720',report['revision'],lambda _: (bad,None),validate)
            # Edit the native saved timeline, not the AAF oracle.
            doc['clips'][1].update(start=7/25,sourceIn=11/25,duration=3/25)
            doc=validate(doc)
            out=aaf_export.export(aaf_export.ready(doc,validate,audio_only=True))
            output=Path(root)/'edited.aaf';output.write_bytes(out)
            self.assertEqual(self.worker(VERIFY,output,json.dumps([ROWS[0],(7,11,3)])).stdout,b'exact\n')
            checked=aaf_relink.check(out);self.assertTrue(checked['audioOnly']);self.assertEqual(checked['length'],10)
            self.assertEqual(path.read_bytes(),raw)

    def test_unrepresented_input_refused(self):
        with tempfile.TemporaryDirectory(prefix='cut-aaf-audio-only-bad-') as root:
            for mode in ('rate','subframe','routing','tail','missing-timecode','drop','extra-slot'):
                with self.subTest(mode=mode):
                    path=Path(root)/(mode+'.aaf');self.worker(AUTHOR,path,mode)
                    with self.assertRaises(aaf_inspect.InspectorError):aaf_relink.check(path.read_bytes())


if __name__=='__main__':unittest.main()
