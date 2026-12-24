"""Native one-item source-chain sequences; independent typed metadata witnesses."""
import copy
import hashlib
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
from qa.test_aaf_multi_reference_binding import AUTHOR,VERIFY,refs,witnesses,shape

ROWS={'video':((0,1,10),),'audio':((0,2,6),)}
LENGTH=10
# Independently authored direct or single-child wrapper, never our writer.
WRAPPED_AUTHOR=AUTHOR.replace("refs=json.loads(sys.argv[2]);", """variant=sys.argv[6];which=sys.argv[7]
def wrap(f, child, medium, stage):
    if which not in (stage,'both'):return child
    seq=f.create.Sequence(media_kind='Sound' if variant=='wrong-kind' and stage=='master' else medium)
    if variant=='extra-child' and stage=='master':
        seq.components.append(f.create.Filler(medium,1))
    if variant=='wrong-child' and stage=='master':
        child=f.create.Filler(medium,child.length)
    if variant=='child-kind' and stage=='master':child.media_kind='Sound'
    if variant=='child-zero' and stage=='master':child.length=0
    if variant=='channel' and stage=='master':child['ChannelIDs'].value=[2]
    if variant=='fade' and stage=='master':
        child['FadeInLength'].value=1;child['FadeInType'].value='FadeLinearAmp'
    if variant=='nonzero-link' and stage=='master':child.start=1
    seq.components.append(child)
    seq.length=child.length+(1 if variant in ('length','extra-child') and stage=='master' else 0)
    if variant=='wrapped-comment' and stage=='master':
        seq['UserComments'].append(f.create.TaggedValue('note','authored'))
    if variant=='child-comment' and stage=='source':
        child['UserComments'].append(f.create.TaggedValue('note','authored'))
    return seq
refs=json.loads(sys.argv[2]);""").replace(
    "ss.segment=f.create.Filler(medium,ref['span']);",
    "ss.segment=wrap(f,f.create.Filler(medium,ref['span']),medium,'source');\n            if variant=='source-origin':ss.origin=1\n            if variant=='source-rate':ss.edit_rate=clock+1\n            ").replace(
    "ms.segment=source.create_source_clip(ref['sourceSlot'],start=0,length=ref['span']);",
    "ms.segment=wrap(f,source.create_source_clip(ref['sourceSlot'],start=0,length=ref['span']),medium,'master');\n            if variant=='master-origin':ms.origin=1\n            if variant=='master-rate':ms.edit_rate=clock+1\n            ")

@unittest.skipUnless(os.environ.get('CUT_STUDIO_AAF_PYTHON'),'isolated pinned pyaaf2 needed')
class AafWrappedSources(unittest.TestCase):
    def work(self,root,script,*args):
        return subprocess.run([os.environ['CUT_STUDIO_AAF_PYTHON'],'-I','-B','-c',script,*map(str,args)],
                              cwd=root,env={'PATH':'/usr/bin:/bin','LC_ALL':'C'},timeout=5,check=True,capture_output=True)

    def author(self,root,variant,which,refs_,rows=ROWS,origin=0,length=LENGTH):
        path=Path(root)/'authored.aaf'
        self.work(root,WRAPPED_AUTHOR,path,json.dumps(refs_),json.dumps(rows),origin,length,variant,which)
        return path,path.read_bytes()

    def test_exact_one_item_wrapper_and_canonical_direct_reexport(self):
        from server import validate
        refs_=refs((1,1));mapping,assets,binding=witnesses(refs_)
        native=lambda d:validate(d,isolated_assets=assets)
        for which in ('master','source','both'):
            with self.subTest(which=which),tempfile.TemporaryDirectory(prefix='aaf-wrapped-') as root:
                path,raw=self.author(root,'valid',which,refs_)
                report=aaf_relink.check(raw);private=aaf_inspect.inspect(raw,offline=True,bindings=True)
                expected=(['master','source'] if which=='both' else [which])
                self.assertEqual(report['sourceSequenceWrappers'],{k:expected for k in mapping})
                self.assertEqual(private['referenceBindings'],shape(refs_))
                self.assertNotIn('referenceBindings',report)
                # Isolation of this structural marker from the old narrow MCP profile.
                old=copy.deepcopy(private);old.pop('sourceSequenceWrappers')
                mcp_approved_aaf_import._scope(old)
                with self.assertRaisesRegex(ReadFault,'AAF_IMPORT_SCOPE'):mcp_approved_aaf_import._scope(private)
                project=aaf_relink.relink(raw,'v1','a1','1280x720',report['revision'],assets.__getitem__,native)
                self.assertEqual(project['aafReferenceBinding'],binding)
                self.assertEqual(native(copy.deepcopy(project))['aafReferenceBinding'],binding)
                expected_cuts=[(kind,kind[0]+'1',at/25,src/25,span/25)
                               for kind,rows in ROWS.items() for at,src,span in rows]
                self.assertEqual([(x['kind'],x['assetId'],x['start'],x['sourceIn'],x['duration']) for x in project['clips']],expected_cuts)
                exported=aaf_export.export(aaf_export.ready(project,native,preserve_references=True))
                target=Path(root)/'canonical.aaf';target.write_bytes(exported)
                exact={k:[{'frames':row,'ref':refs_[k][0]} for row in ROWS[k]] for k in ROWS}
                self.assertEqual(self.work(root,VERIFY,target,json.dumps(exact),0,LENGTH).stdout,b'canonical-ok\n')
                self.assertNotIn('sourceSequenceWrappers',aaf_relink.check(exported))
                self.assertEqual(path.read_bytes(),raw)

    def test_wrappers_without_semantic_parity_refuse_before_relink(self):
        refs_=refs((1,1))
        for variant in ('wrong-kind','extra-child','wrong-child','child-zero','length','channel','fade',
                        'nonzero-link','wrapped-comment','child-comment','source-origin','source-rate',
                        'master-origin','master-rate'):
            with self.subTest(variant=variant),tempfile.TemporaryDirectory(prefix='aaf-wrapped-refusal-') as root:
                path,raw=self.author(root,variant,'both',refs_)
                read,validate=Mock(),Mock()
                with self.assertRaisesRegex(aaf_inspect.InspectorError,'^(offline|structure)$'):aaf_relink.check(raw)
                with self.assertRaisesRegex(aaf_inspect.InspectorError,'^(offline|structure)$'):
                    aaf_relink.relink(raw,'v1','a1','1280x720',hashlib.sha256(raw).hexdigest(),read,validate)
                read.assert_not_called();validate.assert_not_called();self.assertEqual(path.read_bytes(),raw)

if __name__=='__main__':unittest.main()
