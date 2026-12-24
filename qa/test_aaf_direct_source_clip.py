"""Typed direct AAF SourceClip lanes: metadata only, no media or renderer."""
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock

import aaf_export
import aaf_inspect
import aaf_relink
import mcp_approved_aaf_import
from mcp_read_store import ReadFault


MUTATE = """
import sys, aaf2
assert aaf2.__version__=='1.7.1'
with aaf2.open(sys.argv[1], 'rw') as f:
    comp=next(f.content.compositionmobs())
    which,case=sys.argv[2:]
    for i in ([0,1] if which=='both' else [0] if which=='video' else [1]):
        lane=comp.slots[i]
        old,=lane.segment.components
        assert type(old) is aaf2.components.SourceClip
        direct=f.create.SourceClip(start=old.start,length=old.length,mob_id=old.mob_id,
                                   slot_id=old.slot_id,media_kind=old.media_kind)
        lane.segment=direct
        if case=='fade':
            direct['FadeInLength'].value=1920
            direct['FadeInType'].value='FadeLinearAmp'
        elif case=='channel':direct['ChannelIDs'].value=[2]
        elif case=='overrun':direct.start=1000000
        elif case=='misaligned':direct.length+=1
        elif case=='zero':direct.length=0
        elif case=='origin':lane.origin=1
        elif case=='timecode':comp.slots[-1].segment.length+=1
        elif case!='valid':raise AssertionError(case)
"""


def plan(fps,paired=False):
    unit=48000//fps
    audio={'sourceTotal':48000,'cuts':[[0,unit,6*unit]]}
    if paired:
        audio.update(pairedStereo=True,sourceTotals=[48000],sourceBits=[16])
        audio['cuts']=[[0,unit,6*unit,0]]
    return {'fps':fps,'tracks':{
        'video':{'sourceTotal':fps,'cuts':[[0,2,10]]},'audio':audio}}


@unittest.skipUnless(os.environ.get('CUT_STUDIO_AAF_PYTHON'),'isolated pinned pyaaf2 needed')
class AafDirectSourceClip(unittest.TestCase):
    def mutated(self,root,raw,which,case='valid'):
        path=Path(root)/'direct.aaf';path.write_bytes(raw)
        subprocess.run([os.environ['CUT_STUDIO_AAF_PYTHON'],'-I','-B','-c',MUTATE,str(path),which,case],
                       cwd=root,env={'PATH':'/usr/bin:/bin','LC_ALL':'C'},check=True,timeout=5,capture_output=True)
        data=path.read_bytes();self.assertNotEqual(data,raw)
        return path,data

    def test_three_integer_clocks_canonical_native_roundtrip(self):
        from server import validate
        fields=('editRate','unit','sourceTotal','offset','length','sourceStart','sourceId')
        for fps,which,direct in ((24,'video',['video']),(25,'both',['video','audio']),(30,'audio',['audio'])):
            with self.subTest(fps=fps),tempfile.TemporaryDirectory(prefix='cut-aaf-direct-') as root:
                raw=aaf_export.export(plan(fps));original=aaf_relink.check(raw)
                self.assertNotIn('directSourceClipLanes',original)
                path,data=self.mutated(root,raw,which)
                report=aaf_relink.check(data)
                self.assertEqual(report['directSourceClipLanes'],direct)
                self.assertEqual((report['fps'],report['length']),(fps,10))
                self.assertEqual(report['tracks'],original['tracks'])
                self.assertEqual(report['revision'],hashlib.sha256(data).hexdigest())
                if fps==25:
                    # Prove this file is outside the previously approved exact
                    # MCP profile specifically due to its new structure marker.
                    mcp_approved_aaf_import._scope(aaf_inspect.inspect(raw,offline=True,bindings=True))
                    with self.assertRaisesRegex(ReadFault,'AAF_IMPORT_SCOPE'):
                        mcp_approved_aaf_import._scope(aaf_inspect.inspect(data,offline=True,bindings=True))
                assets={'v':({'id':'v','type':'video','duration':1,'hasAudio':False,
                              'rgbVideoSource':{'fps':fps,'frames':fps}},None),
                        'a':({'id':'a','type':'audio','duration':1,'hasAudio':True,
                              'aafPcmSource':{'samples':48000},'aafMonoSource':True},None)}
                native=lambda p:validate(p,isolated_assets=assets)
                project=aaf_relink.relink(data,'v','a','1280x720',report['revision'],assets.__getitem__,native)
                self.assertEqual([(c['kind'],c['assetId'],c['start'],c['sourceIn'],c['duration']) for c in project['clips']],
                                 [('video','v',0,2/fps,10/fps),('audio','a',0,1/fps,6/fps)])
                self.assertEqual(set(project['aafReferenceBinding']),{'video','audio'})
                # Explicit supported reference-preserving export keeps original
                # mob identity as well as cut coordinates. Only the wrapper
                # becomes the ordinary canonical Sequence.
                canonical=aaf_export.export(aaf_export.ready(project,native,preserve_references=True))
                exported=aaf_relink.check(canonical)
                self.assertNotIn('directSourceClipLanes',exported)
                self.assertEqual((exported['fps'],exported['length']),(fps,10))
                for lane in ('video','audio'):
                    self.assertEqual({k:exported['tracks'][lane][k] for k in fields},
                                     {k:original['tracks'][lane][k] for k in fields})
                self.assertEqual(path.read_bytes(),data)

    def test_direct_clip_loss_and_clock_refusals_before_source_lookup(self):
        raw=aaf_export.export(plan(25))
        cases=(('audio','fade'),('video','channel'),('video','overrun'),('audio','misaligned'),
               ('video','zero'),('audio','origin'),('video','timecode'))
        for which,case in cases:
            with self.subTest(which=which,case=case),tempfile.TemporaryDirectory(prefix='cut-aaf-direct-denial-') as root:
                path,data=self.mutated(root,raw,which,case)
                read,validate=Mock(),Mock()
                # Zero-length segments are malformed under the existing
                # shared bounded(length, 1) guard; other unsupported metadata
                # or clock shapes hit the offline-profile guard.
                reason='structure' if case=='zero' else 'offline'
                with self.assertRaisesRegex(aaf_inspect.InspectorError,'^'+reason+'$'):
                    aaf_relink.check(data)
                with self.assertRaisesRegex(aaf_inspect.InspectorError,'^'+reason+'$'):
                    aaf_relink.relink(data,'v','a','1280x720',hashlib.sha256(data).hexdigest(),read,validate)
                read.assert_not_called();validate.assert_not_called()
                self.assertEqual(path.read_bytes(),data)

    def test_paired_stereo_structure_not_broadened(self):
        raw=aaf_export.export(plan(25,paired=True))
        self.assertTrue(aaf_relink.check(raw)['tracks']['audio']['pairedStereo'])
        with tempfile.TemporaryDirectory(prefix='cut-aaf-direct-paired-') as root:
            path,data=self.mutated(root,raw,'video')
            with self.assertRaisesRegex(aaf_inspect.InspectorError,'offline'):
                aaf_relink.check(data)
            self.assertEqual(path.read_bytes(),data)


if __name__=='__main__':unittest.main()
