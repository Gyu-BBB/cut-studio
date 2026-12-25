"""Declared composition slot order: independently authored, typed metadata only."""
import hashlib
import itertools
import json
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
from qa.test_aaf_multi_reference_binding import AUTHOR, VERIFY, refs, witnesses, shape, ROWS, ORIGIN, LENGTH


# The independent AAF author reserves actual CompositionMob slots in the
# requested vector order, then fills each slot with its own exact source chain.
AUTHOR_ORDER=AUTHOR.replace(
    "comp=f.create.CompositionMob('Synthetic multi-original references');f.content.mobs.append(comp)",
    """comp=f.create.CompositionMob('Synthetic multi-original references');f.content.mobs.append(comp)
    order=json.loads(sys.argv[6]);variant=sys.argv[7]
    slots={}
    for key in order:
        clock,slot={'video':(25,21),'audio':(48000,22),'timecode':(25,23)}[key]
        slots[key]=comp.create_timeline_slot(clock,slot)""").replace(
    "lane=comp.create_timeline_slot(clock,slot);seq=f.create.Sequence(media_kind=medium);lane.segment=seq",
    "lane=slots[kind];seq=f.create.Sequence(media_kind=medium);lane.segment=seq").replace(
    "tc=comp.create_timeline_slot(25,23);tc.segment=f.create.Timecode(25,False,length);tc.segment.start=origin",
    """tc=slots['timecode'];tc.segment=f.create.Timecode(25,variant=='drop',length);tc.segment.start=origin
    if variant=='duplicateKind': slots['video'].segment.media_kind='Sound'
    if variant=='duplicateSlot': slots['video'].slot_id=slots['audio'].slot_id
    if variant=='origin': slots['video'].origin=1
    if variant=='rate': slots['audio'].edit_rate=44100
    assert [s.slot_id for s in comp.slots]==[slots[k].slot_id for k in order]""")


@unittest.skipUnless(os.environ.get('CUT_STUDIO_AAF_PYTHON'),'isolated pinned pyaaf2 needed')
class AafSlotOrder(unittest.TestCase):
    def worker(self,root,script,*args):
        return subprocess.run([os.environ['CUT_STUDIO_AAF_PYTHON'],'-I','-B','-c',script,*map(str,args)],
            cwd=root,env={'PATH':'/usr/bin:/bin','LC_ALL':'C'},timeout=5,check=True,capture_output=True)

    def author(self,root,order,variant,refs_,rows=ROWS,origin=ORIGIN,length=LENGTH):
        p=Path(root)/'input.aaf'
        self.worker(root,AUTHOR_ORDER,p,json.dumps(refs_),json.dumps(rows),origin,length,json.dumps(order),variant)
        return p,p.read_bytes()

    def test_reordered_two_source_lanes_preserve_original_clocks_ids_and_canonical_export(self):
        from server import validate
        refs_=refs();mapping,assets,binding=witnesses(refs_)
        native=lambda d:validate(d,isolated_assets=assets)
        with tempfile.TemporaryDirectory(prefix='cut-aaf-slot-order-') as root:
            order=['timecode','audio','video']
            path,raw=self.author(root,order,'valid',refs_)
            report=aaf_relink.check(raw);private=aaf_inspect.inspect(raw,offline=True,bindings=True)
            self.assertEqual(report['compositionSlotOrder'],['timecode','sound','picture'])
            self.assertEqual(private['referenceBindings'],shape(refs_));self.assertNotIn('referenceBindings',report)
            self.assertEqual(report['compositionStartFrame'],ORIGIN)
            project=aaf_relink.relink(raw,'','','1280x720',report['revision'],assets.__getitem__,native,
                                     source_map=json.dumps(mapping))
            self.assertEqual(project['aafReferenceBinding'],binding)
            self.assertEqual(native(project)['aafReferenceBinding'],binding)
            self.assertEqual(project['aafTimecode'],{'fps':25,'startFrame':ORIGIN})
            expected=[(k,mapping[k+'-'+str(i%2+1)],at/25,src/25,span/25)
                      for k,rows in ROWS.items() for i,(at,src,span) in enumerate(rows)]
            self.assertEqual([(c['kind'],c['assetId'],c['start'],c['sourceIn'],c['duration']) for c in project['clips']],expected)
            exported=aaf_export.export(aaf_export.ready(project,native,preserve_references=True))
            target=Path(root)/'canonical.aaf';target.write_bytes(exported)
            oracle={k:[dict(frames=row,ref=refs_[k][i%2]) for i,row in enumerate(rows)] for k,rows in ROWS.items()}
            self.assertEqual(self.worker(root,VERIFY,target,json.dumps(oracle),ORIGIN,LENGTH).stdout,b'canonical-ok\n')
            self.assertNotIn('compositionSlotOrder',aaf_relink.check(exported))
            self.assertEqual(path.read_bytes(),raw)

    def test_canonical_old_mcp_scope_and_reordered_native_only_marker(self):
        refs_=refs((1,1));rows={'video':((0,1,10),),'audio':((0,2,6),)}
        with tempfile.TemporaryDirectory(prefix='cut-aaf-order-legacy-') as root:
            _,raw=self.author(root,['video','audio','timecode'],'valid',refs_,rows,0,10)
            old=aaf_inspect.inspect(raw,offline=True,bindings=True)
            self.assertNotIn('compositionSlotOrder',old);mcp_approved_aaf_import._scope(old)
            names={'audio':'sound','video':'picture','timecode':'timecode'}
            for order in itertools.permutations(('video','audio','timecode')):
                if order==('video','audio','timecode'):continue
                with self.subTest(order=order):
                    _,raw=self.author(root,list(order),'valid',refs_,rows,0,10)
                    reordered=aaf_inspect.inspect(raw,offline=True,bindings=True)
                    self.assertEqual(reordered['compositionSlotOrder'],[names[k] for k in order])
                    self.assertEqual({k:v for k,v in reordered.items() if k!='compositionSlotOrder'},old)
                    with self.assertRaisesRegex(ReadFault,'AAF_IMPORT_SCOPE'):
                        mcp_approved_aaf_import._scope(reordered)

    def test_ambiguous_kind_duplicate_slot_and_timing_fail_before_relink(self):
        refs_=refs((1,1));rows={'video':((0,1,10),),'audio':((0,2,6),)}
        for variant in ('duplicateKind','duplicateSlot','origin','rate','drop'):
            with self.subTest(variant=variant),tempfile.TemporaryDirectory(prefix='cut-aaf-order-refuse-') as root:
                path,raw=self.author(root,['audio','timecode','video'],variant,refs_,rows,0,10)
                read,validate=Mock(),Mock()
                with self.assertRaisesRegex(aaf_inspect.InspectorError,'^(offline|structure)$'):aaf_relink.check(raw)
                with self.assertRaisesRegex(aaf_inspect.InspectorError,'^(offline|structure)$'):
                    aaf_relink.relink(raw,'v1','a1','1280x720',hashlib.sha256(raw).hexdigest(),read,validate)
                read.assert_not_called();validate.assert_not_called();self.assertEqual(path.read_bytes(),raw)


if __name__=='__main__':unittest.main()
