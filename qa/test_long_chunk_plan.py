"""Pure structural/certificate tests, no subprocess, media or resource changes."""
import copy
import unittest
from dataclasses import replace

from qa import long_chunk_plan as q
from rec709_export import NEUTRAL


def fixture():
    assets=[];clips=[];sources=[]
    for i in range(q.SOURCE_COUNT):
        a=f'a{i}'
        assets.append(dict(id=a,type='video',duration=12,width=320,height=180,
                           hasAudio=True,nativeAacSamples=576000,
                           reverseSource={'fps':30,'frames':360}))
        clips.append(dict(NEUTRAL,id=f'c{i}',trackId='v1',assetId=a,kind='video',
                          start=i*12,duration=12,sourceIn=0))
        sources.append({'assetId':a,'metadataSha256':q.digest(f'meta{i}'.encode()),
                        'sourceSha256':q.digest(f'body{i}'.encode()),'size':100+i})
    doc=dict(id='fixture',version=1,name='QA03',width=3840,height=2160,fps=30,
             tracks=[dict(id='v1',type='visual',muted=False)],assets=assets,clips=clips)
    return doc,sources


def make_plan():
    d,s=fixture();return q.plan(q.canonical(d),s,'f'*64)


def observation(start=0,signature=None):
    s=q.SIGNATURE_EXPECTED|{'extradata_hash':'SHA256:'+'0'*64,'sample_aspect_ratio':'1:1'}
    if signature:s.update(signature)
    frames=[];packets=[];hashes=[]
    for i in range(30):
        tick=(start+i)*512
        frames.append(dict(media_type='video',width=3840,height=2160,pix_fmt='yuv420p',
                           best_effort_timestamp=tick,key_frame=int(i==0),sample_aspect_ratio='1:1'))
        packets.append(dict(codec_type='video',pts=tick,duration=512,flags='K_' if i==0 else '__'))
        hashes.append({'frame':start+i,'md5':f'{i:032x}'})
    return s,frames,list(reversed(packets)),hashes


def record(p,index,body=b'output'):
    source=p.sources[p.segment(index).source_index]
    return q.certify_chunk(p,index,source.metadata_sha256,source.body_sha256,source.size,
                          p.segment(index).source_start_frame,30,body,*observation())


class LongPlan(unittest.TestCase):
    def test_exact_timing_and_bound_snapshot(self):
        d,src=fixture();raw=q.canonical(d);p=q.plan(raw,src,'f'*64)
        self.assertEqual((q.TOTAL_FRAMES,q.TOTAL_SAMPLES,q.TOTAL_TICKS),(18000,28800000,9216000))
        self.assertEqual(p.segment(0).filename,'part000.mp4')
        self.assertEqual(p.segment(11).source_start_frame,330)
        self.assertEqual((p.segment(12).source_id,p.segment(12).source_start_frame,p.segment(12).project_start_frame),
                         ('a1',0,360))
        end=p.segment(599)
        self.assertEqual((end.source_id,end.source_start_frame,end.project_start_frame+end.frames,end.project_start_sample+48000),
                         ('a49',330,18000,28800000))
        self.assertEqual(q.plan(raw,list(reversed(src)),'f'*64),p)
        changed=copy.deepcopy(src);changed[-1]['metadataSha256']='a'*64
        self.assertNotEqual(q.plan(raw,changed,'f'*64).binding,p.binding)
        self.assertNotEqual(q.plan(raw,src,'e'*64).binding,p.binding)
        self.assertNotEqual(q.plan(raw+b' ',src,'f'*64).binding,p.binding)
        for bad in (-1,600,True,1.0):
            with self.assertRaises(ValueError):p.segment(bad)

    def test_reject_nonbenchmark_or_unbound_sources(self):
        d,s=fixture()
        edits=[('clips',2,'start',25),('clips',0,'duration',11),('clips',1,'sourceIn',.1),
               ('clips',2,'opacity',.8),('clips',2,'opacity',True),('clips',2,'assetId','a1'),('assets',2,'width',640),
               ('assets',2,'nativeAacSamples',575999),('assets',2,'hasAudio',False),
               ('assets',2,'id','a1'),('tracks',0,'muted',True)]
        for key,i,field,value in edits:
            x=copy.deepcopy(d);x[key][i][field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):q.plan(q.canonical(x),s,'f'*64)
        for x in (d|{'width':1920},d|{'fps':False},d|{'exportRange':{'in':0,'out':5}},
                  d|{'tracks':d['tracks']*2}):
            with self.assertRaises(ValueError):q.plan(q.canonical(x),s,'f'*64)
        for x in (s[:-1],s[:-1]+[s[0]],s[:-1]+[s[-1]|{'size':q.MAX_SOURCE_BYTES+1}],
                  s[:-1]+[s[-1]|{'sourceSha256':'no'}],s[:-1]+[s[-1]|{'path':'private'}]):
            with self.assertRaises(ValueError):q.plan(q.canonical(d),x,'f'*64)

    def test_certificate_rejects_malformed_source_and_observations(self):
        p=make_plan();a=p.sources[0]
        args=(p,0,a.metadata_sha256,a.body_sha256,a.size,0,30,b'output')
        with self.assertRaisesRegex(ValueError,'QA03_SOURCE_CHANGED'):
            q.certify_chunk(p,0,a.metadata_sha256,'a'*64,a.size,0,30,b'output',*observation())
        with self.assertRaisesRegex(ValueError,'QA03_SOURCE_RANGE_CHANGED'):
            q.certify_chunk(p,1,a.metadata_sha256,a.body_sha256,a.size,0,30,b'output',*observation())
        for group,i,key,val in [('frames',0,'key_frame',0),('frames',4,'best_effort_timestamp',0),
                                ('frames',6,'pix_fmt','rgba'),('packets',1,'duration',511),
                                ('packets',0,'pts',0),('decoded',2,'frame',1),('decoded',3,'md5','X')]:
            obs=list(observation());k={'frames':1,'packets':2,'decoded':3}[group]
            obs[k][i][key]=val
            with self.subTest(key=key),self.assertRaises(ValueError):q.certify_chunk(*args,*obs)
        with self.assertRaises(ValueError):q.certify_chunk(*args,*observation(signature={'width':1920}))
        self.assertEqual(record(p,0).file_sha256,q.digest(b'output'))

    def test_append_and_exact_resume(self):
        p=make_plan();empty=q.initial(p);a=record(p,0);one=q.append(p,empty,a)
        self.assertEqual(empty.records,())
        self.assertEqual(one.total_bytes,len(b'output'))
        raw=q.encode(p,one);self.assertEqual(q.reopen(p,raw,q.digest(raw)),one)
        for other in (record(p,2),a,replace(record(p,1),stream=('wrong',)),
                      replace(a,index=1),replace(record(p,1),binding='a'*64)):
            with self.assertRaises(ValueError):q.append(p,one,other)
        changed=list(a.stream);changed[-1]='SHA256:'+'1'*64
        with self.assertRaisesRegex(ValueError,'QA03_STREAM_CHANGED'):
            q.append(p,one,replace(record(p,1),stream=tuple(changed)))
        with self.assertRaisesRegex(ValueError,'QA03_STATE_CHANGED'):
            q.reopen(p,raw+b' ',q.digest(raw))
        with self.assertRaises(ValueError):q.reopen(p,raw+b' ',q.digest(raw+b' '))
        with self.assertRaises(ValueError):q.reopen(replace(p,binding='a'*64),raw,q.digest(raw))
        q.verify_part_body(p,one,0,b'output')
        with self.assertRaisesRegex(ValueError,'QA03_CHUNK_CHANGED'):q.verify_part_body(p,one,0,b'outpuT')
        with self.assertRaisesRegex(ValueError,'QA03_CHECKPOINT_INCOMPLETE'):q.concat_expectations(p,one)

    def test_byte_budget(self):
        p=make_plan();ledger=q.initial(p)
        for i in range(16):
            ledger=q.append(p,ledger,replace(record(p,i),size=q.MAX_SEGMENT_BYTES))
        self.assertEqual(ledger.total_bytes,q.MAX_TOTAL_BYTES)
        with self.assertRaisesRegex(ValueError,'QA03_TOTAL_BYTES_EXCEEDED'):q.append(p,ledger,record(p,16))
        with self.assertRaises(ValueError):q.append(p,q.initial(p),replace(record(p,0),size=q.MAX_SEGMENT_BYTES+1))

    def test_full_metadata_plan_and_global_certification(self):
        p=make_plan();ledger=q.initial(p)
        for i in range(q.SEGMENT_COUNT):
            ledger=q.append(p,ledger,record(p,i))
        self.assertTrue(ledger.complete)
        raw=q.encode(p,ledger);self.assertLessEqual(len(raw),q.MAX_LEDGER_BYTES)
        self.assertEqual(q.reopen(p,raw,q.digest(raw)),ledger)
        final=q.concat_expectations(p,ledger)
        self.assertEqual((final['partCount'],final['files'][0],final['files'][-1]),(600,'part000.mp4','part599.mp4'))
        self.assertFalse(final['finalMuxVerified'])
        self.assertFalse(final['continuousAudioVerified'])
        for i in (0,12,599):
            q.verify_final_window(p,ledger,i,*observation(i*30))
        bad=list(observation(12*30));bad[3][0]['md5']='f'*32
        with self.assertRaisesRegex(ValueError,'QA03_JOIN_MISMATCH'):
            q.verify_final_window(p,ledger,12,*bad)
        with self.assertRaises(ValueError):q.verify_final_window(p,ledger,12,*observation(0))
        q.verify_audio_expectation(q.TOTAL_SAMPLES,q.TOTAL_SAMPLES+384,'1'*64,'1'*64)
        for declared,actual,a,b in ((q.TOTAL_SAMPLES-1,q.TOTAL_SAMPLES,'1'*64,'1'*64),
                                     (q.TOTAL_SAMPLES,q.TOTAL_SAMPLES+1025,'1'*64,'1'*64),
                                     (q.TOTAL_SAMPLES,q.TOTAL_SAMPLES,'1'*64,'2'*64)):
            with self.assertRaisesRegex(ValueError,'QA03_AUDIO_MISMATCH'):
                q.verify_audio_expectation(declared,actual,a,b)


    def test_streamed_full_observations_require_every_window_and_part(self):
        p=make_plan()
        # Build fixed immutable metadata fixtures, not media.
        ledger=q.Ledger(p.binding,tuple(record(p,i) for i in range(q.SEGMENT_COUNT)))
        q.verify_all_part_bodies(p,ledger,((i,b'output') for i in range(600)))
        for parts in (((i,b'output') for i in range(599)),((1,b'output'),),
                      ((0,b'tamper'),)):
            with self.assertRaises(ValueError):q.verify_all_part_bodies(p,ledger,parts)
        summary={'size':6000,'sha256':'a'*64,'videoFrames':18000,'videoPackets':18000,
                 'streamCount':2,'audioCodec':'aac','audioSampleRate':'48000','audioChannels':2,
                 'audioTimeBase':'1/48000','declaredAudioSamples':28800000,
                 'decodedAudioSamples':28800384,'referenceDecodedAudioSamples':28800384,
                 'outputPcmSha256':'1'*64,'referencePcmSha256':'1'*64}
        def windows(n=600):
            for i in range(n):yield (i,*observation(i*30))
        result=q.validate_final_observations(p,ledger,summary,windows())
        self.assertTrue(result['suppliedObservationsValid'])
        self.assertFalse(result['independentMediaVerificationPerformed'])
        with self.assertRaisesRegex(ValueError,'QA03_FINAL_WINDOW_SET_CHANGED'):
            q.validate_final_observations(p,ledger,summary,windows(599))
        with self.assertRaisesRegex(ValueError,'QA03_FINAL_WINDOW_SET_CHANGED'):
            q.validate_final_observations(p,ledger,summary,iter([(1,*observation(30))]))
        for change in ({'videoFrames':17999},{'videoPackets':18001},
                       {'size':q.MAX_TOTAL_BYTES+1},{'streamCount':3},
                       {'referenceDecodedAudioSamples':28800383}):
            with self.assertRaises(ValueError):q.validate_final_observations(p,ledger,summary|change,windows())


if __name__=='__main__':
    unittest.main()
