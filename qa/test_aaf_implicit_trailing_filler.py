"""A bounded ordinary lane tail: import actual typed AAF metadata, no media I/O."""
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


APPEND = """
import sys, aaf2
with aaf2.open(sys.argv[1], 'rw') as f:
    comp=next(f.content.compositionmobs())
    index,span,new_tc=map(int,sys.argv[2:])
    lane=comp.slots[index]
    lane.segment.components.append(f.create.Filler(lane.media_kind,span))
    lane.segment.length+=span
    if new_tc: comp.slots[-1].segment.length=new_tc
"""


@unittest.skipUnless(os.environ.get('CUT_STUDIO_AAF_PYTHON'), 'isolated pinned pyaaf2 needed')
class AafImplicitTrailingFiller(unittest.TestCase):
    def fixture(self, root, kind, tail_frames, extend_tc=0, nonintegral=False):
        duration={'video':6 if kind=='video' else 10,'audio':6 if kind=='audio' else 10}
        data=aaf_export.export({'fps':25,'tracks':{
            'video':{'sourceTotal':25,'cuts':[[0,2,duration['video']]]},
            'audio':{'sourceTotal':48000,'cuts':[[0,1920,duration['audio']*1920]]},
        }})
        unit=1 if kind=='video' else 1920
        span=tail_frames*unit+int(nonintegral)
        p=Path(root)/'offline.aaf'
        p.write_bytes(data)
        subprocess.run([os.environ['CUT_STUDIO_AAF_PYTHON'],'-I','-B','-c',APPEND,str(p),
                        str(0 if kind=='video' else 1),str(span),str(extend_tc)],
                       cwd=root,env={'PATH':'/usr/bin:/bin','LC_ALL':'C'},check=True,timeout=5,capture_output=True)
        return p,span

    def test_shorter_lane_tail_within_real_other_lane_duration(self):
        from server import validate
        for kind,tail_frames in [('video',4),('audio',3),('audio',4)]:
            with self.subTest(kind=kind,tail=tail_frames),tempfile.TemporaryDirectory(prefix='cut-aaf-tail-') as root:
                path,span=self.fixture(root,kind,tail_frames)
                data=path.read_bytes()
                report=aaf_relink.check(data)
                self.assertEqual(report['length'],10)
                self.assertEqual(report['implicitTrailingFillers'],{kind:span})
                # Existing approved MCP exact narrow profile stays unchanged.
                with self.assertRaisesRegex(ReadFault,'AAF_IMPORT_SCOPE'):
                    mcp_approved_aaf_import._scope(report)
                assets={'v':({'id':'v','type':'video','duration':1,'hasAudio':False,'rgbVideoSource':{'fps':25,'frames':25}},None),
                        'a':({'id':'a','type':'audio','duration':1,'hasAudio':True,'aafPcmSource':{'samples':48000},'aafMonoSource':True},None)}
                p=aaf_relink.relink(data,'v','a','1280x720',report['revision'],assets.__getitem__,
                                    lambda d:validate(d,isolated_assets=assets))
                self.assertEqual(len(p['clips']),2)
                self.assertEqual(max(round((c['start']+c['duration'])*25) for c in p['clips']),10)
                self.assertEqual(next(c for c in p['clips'] if c['kind']==kind)['duration'],6/25)
                norm=aaf_export.ready(p,lambda d:validate(d,isolated_assets=assets))
                reexport=aaf_relink.check(aaf_export.export(norm))
                self.assertNotIn('implicitTrailingFillers',reexport)
                self.assertEqual(reexport['length'],report['length'])
                # Source identities are ordinarily re-minted; timeline/source
                # integer coordinates and clocks remain identical.
                fields=('offset','sourceStart','length','editRate','sourceTotal','unit')
                for lane in ('video','audio'):
                    self.assertEqual({k:reexport['tracks'][lane][k] for k in fields},
                                     {k:report['tracks'][lane][k] for k in fields})
                self.assertEqual(path.read_bytes(),data)

    def test_global_tail_or_nonintegral_tail_refused_before_selection(self):
        for kind,tail,tc,nonintegral in [('video',5,11,False),('audio',5,11,False),('audio',3,0,True)]:
            with self.subTest(kind=kind,tail=tail),tempfile.TemporaryDirectory(prefix='cut-aaf-tail-') as root:
                path,_=self.fixture(root,kind,tail,tc,nonintegral)
                data=path.read_bytes()
                read,validate=Mock(),Mock()
                with self.assertRaisesRegex(aaf_inspect.InspectorError,'offline'):
                    aaf_relink.relink(data,'v','a','1280x720',hashlib.sha256(data).hexdigest(),read,validate)
                read.assert_not_called()
                validate.assert_not_called()
                self.assertEqual(path.read_bytes(),data)


if __name__=='__main__':
    unittest.main()
