"""Mocked guard child responses, real tiny private stores; no real media/tools."""
import json
import os
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

from qa import long_chunk_plan as q
from qa import long_chunk_store as storage
from qa import long_chunk_worker as w
from qa.test_long_chunk_plan import fixture,observation,record
import chunk_export_resource_guard as guard


def source_probe():
    v=dict(index=0,codec_type='video',codec_name='h264',width=320,height=180,pix_fmt='yuv420p',
           field_order='progressive',sample_aspect_ratio='1:1',chroma_location='left',
           avg_frame_rate='30/1',r_frame_rate='30/1',time_base='1/15360',duration_ts=184320,start_pts=0)
    a=dict(index=1,codec_type='audio',codec_name='aac',profile='LC',sample_rate='48000',time_base='1/48000',
           channels=1,channel_layout='mono',duration_ts=576000,start_pts=0)
    frames=[dict(media_type='video',stream_index=0,width=320,height=180,pix_fmt='yuv420p',
                 best_effort_timestamp=i*512,interlaced_frame=0,sample_aspect_ratio='1:1',chroma_location='left')
            for i in range(360)]
    samples=0
    while samples<576000:
        frames.append(dict(media_type='audio',stream_index=1,best_effort_timestamp=samples,nb_samples=1024))
        samples+=1024
    packets=[dict(stream_index=0,pts=i*512,duration=512) for i in reversed(range(360))]
    return dict(streams=[v,a],frames=frames,packets=packets)


def md5_text(dims,hashes):
    lines=['#format: frame checksums','#version: 2','#hash: MD5',
           '#software: mock','#tb 0: 1/30','#media_type 0: video','#codec_id 0: rawvideo',
           '#dimensions 0: %dx%d'%dims,'#sar 0: 1/1','#stream#, dts, pts, duration, size, hash']
    for i,h in enumerate(hashes):lines.append(f'0, {i}, {i}, 1, {dims[0]*dims[1]*3//2}, {h}')
    return ('\n'.join(lines)+'\n').encode()


class MockChildren:
    def __init__(self):
        self.calls=[];self.source=source_probe();self.hashes=[f'{i:032x}' for i in range(360)]
        self.output_hashes=[f'{i:032x}' for i in range(30)]
        stream,frames,packets,_=observation()
        self.output=dict(streams=[stream|{'codec_type':'video','index':0}],
                         frames=[f|{'stream_index':0} for f in frames],
                         packets=[p|{'stream_index':0} for p in packets])
        self.range_changed=False;self.deny=None;self.mutate=None;self.output_bytes=b'synthetic-output'
        self.version_change=False

    def __call__(self,args,stage,timeout,cap):
        self.calls.append(tuple(args))
        if '-version' in args:
            return Path(args[0]).name.encode()+b' version mocked-'+(b'2' if self.version_change else b'1')
        if self.deny and self.deny(args):raise ValueError(guard.ERROR)
        if args[0]==w.FP:
            return json.dumps(self.source if args[-1].endswith('/source.mp4') else self.output).encode()
        name=Path(args[args.index('-i')+1]).name
        if '-f' in args and args[-1]=='pipe:1':
            if name=='part.mp4':
                if self.mutate:self.mutate()
                return md5_text(w.OUTPUT_DIMS,self.output_hashes)
            hashes=self.hashes
            if '-vf' in args:
                m=re.fullmatch(r'trim=start_frame=(\d+):end_frame=(\d+),settb=1/30,setpts=N',args[args.index('-vf')+1])
                assert m
                a,b=map(int,m.groups());hashes=hashes[a:b]
                if self.range_changed:hashes=hashes[:-1]+['f'*32]
            return md5_text(w.SOURCE_DIMS,hashes)
        assert args[args.index('-c:v')+1]=='hevc_videotoolbox'
        Path(args[-1]).write_bytes(self.output_bytes)
        return b''


class Worker(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.parent=Path(self.tmp.name);self.parent.chmod(0o700)
        for name in ('projects','media'):(self.parent/name).mkdir(mode=0o700)
        self.env=patch.dict(os.environ,{w.MODE:'1','CUT_STUDIO_QA_LOOPBACK_ONLY':'1'})
        self.env.start();self.addCleanup(self.env.stop)
        self.children=MockChildren()
        self.commands=patch.object(guard,'checked_run',side_effect=self.children)
        self.mock=self.commands.start();self.addCleanup(self.commands.stop)
        self.sample=patch.object(guard,'sample',return_value={'outsideCPU':0,'freePercent':90,
            'rssMiB':0,'outsideWorkers':False,'childNice':None,'diskGiB':50,'stageBytes':0,'maxStageFileBytes':0})
        self.sample.start();self.addCleanup(self.sample.stop)
        config=w.configuration(self.parent)
        doc,sources=fixture()
        # Actual tiny file bytes only for selected source; the other 49 pinned
        # records need not exist as files for one-window preparation.
        source_body=b'mock-source'
        metadata=doc['assets'][0]|{'filename':'a0.mp4'}
        meta_raw=q.canonical(metadata)
        self.write(self.parent/'media'/'a0.mp4',source_body)
        self.write(self.parent/'media'/'a0.json',meta_raw)
        sources[0]={'assetId':'a0','metadataSha256':q.digest(meta_raw),
                    'sourceSha256':q.digest(source_body),'size':len(source_body)}
        self.project=self.parent/'projects'/'fixture.cutstudio.json'
        self.write(self.project,q.canonical(doc))
        self.p=q.plan(self.project.read_bytes(),sources,config)
        self.anchor=q.digest(q.encode(self.p,q.initial(self.p)))
        self.store=storage.Store(self.parent,self.p,self.anchor,create=True)
        self.addCleanup(self.store.close)
        self.mock.reset_mock();self.children.calls.clear()

    def write(self,path,raw):
        path.write_bytes(raw);path.chmod(0o600)

    def assert_empty(self):
        self.assertEqual(self.store.snapshot()[0],q.initial(self.p))
        self.assertEqual(self.store.snapshot()[1],frozenset())

    def test_exact_two_phase_prepare_and_commit(self):
        before=self.store.anchor
        prepared=w.prepare_one(self.store,0,before)
        self.assert_empty()
        self.assertEqual(prepared.record.index,0)
        self.assertEqual(prepared.body,self.children.output_bytes)
        self.assertEqual(prepared.prior_sha256,before)
        self.assertEqual(prepared.record.file_sha256,q.digest(prepared.body))
        children=list(self.children.calls)
        self.assertEqual(len(children),10)  # config2+source probe+2 hashes+encode+output probe+hash+config2
        self.assertEqual(sum(any(v=='hevc_videotoolbox' for v in args) for args in children),1)
        for args in children:
            self.assertIn(args[0],(w.FF,w.FP))
            if '-version' not in args:
                self.assertIn('-enable_drefs',args);self.assertIn('-use_absolute_path',args)
        with self.assertRaisesRegex(ValueError,'QA03_NEXT_STATE_CHANGED'):
            w.commit_prepared(self.store,prepared,'a'*64)
        self.assert_empty()
        self.assertEqual(w.commit_prepared(self.store,prepared,prepared.next_sha256),prepared.next_sha256)
        self.assertEqual(list(self.store.iter_committed()),[(0,self.children.output_bytes)])
        with self.assertRaisesRegex(ValueError,'QA03_NEXT_STATE_CHANGED'):
            w.commit_prepared(self.store,prepared,prepared.next_sha256)
        self.assertNotEqual(self.store.anchor,before)

    def test_nonzero_window_exact_trim_only_one_source(self):
        # Populate tiny data-only prior certificate, not media.
        r=record(self.p,0,b'previous')
        pin=self.store.prospective(r,b'previous')
        self.store.commit(r,b'previous',pin)
        prepared=w.prepare_one(self.store,1,self.store.anchor)
        self.assertEqual(prepared.record.source_start_frame,30)
        trims=[a[a.index('-vf')+1] for a in self.children.calls if '-vf' in a]
        self.assertEqual(trims[0],'trim=start_frame=30:end_frame=60,settb=1/30,setpts=N')
        self.assertTrue(trims[1].startswith(trims[0]+',scale=3840:2160:'))
        self.assertEqual(len(self.store.snapshot()[0].records),1)

    def test_source_clock_and_range_refusal(self):
        self.children.source['packets'][2]['duration']=511
        with self.assertRaisesRegex(ValueError,'QA03_SOURCE_CLOCK_UNVERIFIED'):
            w.prepare_one(self.store,0,self.anchor)
        self.assert_empty()
        self.children.source=source_probe()
        self.children.range_changed=True
        with self.assertRaisesRegex(ValueError,'QA03_SOURCE_RANGE_CHANGED'):
            w.prepare_one(self.store,0,self.anchor)
        self.assert_empty()
        self.assertFalse(any('hevc_videotoolbox' in a for a in self.children.calls))

    def test_guard_deferral_never_advances_or_retries(self):
        self.children.deny=lambda a:'hevc_videotoolbox' in a
        with self.assertRaisesRegex(ValueError,guard.ERROR):
            w.prepare_one(self.store,0,self.anchor)
        self.assert_empty()
        self.assertEqual(sum('hevc_videotoolbox' in a for a in self.children.calls),1)

    def test_guard_denied_before_any_tool_or_store_advance(self):
        self.children.calls.clear()
        with patch.object(guard,'sample',return_value={'outsideCPU':201}):
            with self.assertRaisesRegex(ValueError,guard.ERROR):
                w.prepare_one(self.store,0,self.anchor)
        self.assertFalse(self.children.calls)
        self.assert_empty()

    def test_recovery_never_reencodes_same_pinned_prepare(self):
        prepared=w.prepare_one(self.store,0,self.anchor)
        with patch.object(storage.os,'replace',side_effect=OSError('simulated stop')):
            with self.assertRaises(OSError):
                w.commit_prepared(self.store,prepared,prepared.next_sha256)
        self.assertEqual(len(self.store.snapshot()[0].records),0)
        with self.assertRaisesRegex(ValueError,'QA03_STORE_RECOVERY_REQUIRED'):
            w.prepare_one(self.store,0,self.anchor)
        self.assertEqual(sum('hevc_videotoolbox' in a for a in self.children.calls),1)
        self.assertEqual(w.commit_prepared(self.store,prepared,prepared.next_sha256,recover=True),
                         prepared.next_sha256)
        self.assertEqual(list(self.store.iter_committed()),[(0,prepared.body)])
        self.assertEqual(sum('hevc_videotoolbox' in a for a in self.children.calls),1)

    def test_source_project_config_changes_and_proxy_fail_closed(self):
        source=self.parent/'media'/'a0.mp4'
        original=source.read_bytes()
        self.write(source,b'changed')
        with self.assertRaisesRegex(ValueError,'QA03_SOURCE_CHANGED'):
            w.prepare_one(self.store,0,self.anchor)
        self.write(source,original)
        proxy=self.parent/'media'/'a0.proxy.mp4';self.write(proxy,b'proxy')
        with self.assertRaisesRegex(ValueError,'QA03_SOURCE_PROXY_REFUSED'):
            w.prepare_one(self.store,0,self.anchor)
        proxy.unlink()
        raw=self.project.read_bytes();self.write(self.project,raw+b' ')
        with self.assertRaisesRegex(ValueError,'QA03_BINDING_CHANGED'):
            w.prepare_one(self.store,0,self.anchor)
        self.write(self.project,raw)
        self.children.version_change=True
        with self.assertRaisesRegex(ValueError,'QA03_CONFIG_CHANGED'):
            w.prepare_one(self.store,0,self.anchor)
        self.assert_empty()

    def test_midprepare_or_precommit_source_mutation_refused(self):
        source=self.parent/'media'/'a0.mp4';original=source.read_bytes()
        self.children.mutate=lambda:self.write(source,b'changed')
        with self.assertRaisesRegex(ValueError,'QA03_SOURCE_CHANGED'):
            w.prepare_one(self.store,0,self.anchor)
        self.assert_empty()
        self.write(source,original);self.children.mutate=None
        prepared=w.prepare_one(self.store,0,self.anchor)
        self.write(source,b'changed')
        with self.assertRaisesRegex(ValueError,'QA03_SOURCE_CHANGED'):
            w.commit_prepared(self.store,prepared,prepared.next_sha256)
        self.assert_empty()

    def test_malformed_output_probe_and_decoder_hash_clock(self):
        self.children.output['frames'][2]['best_effort_timestamp']=0
        with self.assertRaises(ValueError):w.prepare_one(self.store,0,self.anchor)
        self.assert_empty()
        self.children.output['frames'][2]['best_effort_timestamp']=1024
        self.children.output['streams'].append({'codec_type':'audio'})
        with self.assertRaises(ValueError):w.prepare_one(self.store,0,self.anchor)
        self.assert_empty()
        good=md5_text(w.OUTPUT_DIMS,self.children.output_hashes)
        for bad in (good.replace(b'1/30',b'1/60'),good.replace(b'0, 1, 1, 1',b'0, 1, 0, 1'),
                    good.replace(b'12441600',b'999'),good+b'junk\n'):
            with self.assertRaises(ValueError):w.parse_framemd5(bad,w.OUTPUT_DIMS,30)

    def test_default_disabled_and_wrong_index_no_tool(self):
        with patch.dict(os.environ,{w.MODE:'0'}):
            with self.assertRaisesRegex(ValueError,'QA03_LONG_WORKER_DISABLED'):
                w.prepare_one(self.store,0,self.anchor)
        with self.assertRaisesRegex(ValueError,'QA03_STORE_RECOVERY_REQUIRED'):
            w.prepare_one(self.store,1,self.anchor)
        self.assertFalse(self.children.calls)
        self.assert_empty()


if __name__=='__main__':unittest.main()
