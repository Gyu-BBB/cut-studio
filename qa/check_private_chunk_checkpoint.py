"""QA-only private, resumable 3-second synthetic experiment.
No external paths/arguments, production routes, scheduling or long output.
"""
import hashlib
import json
import os
import pathlib
import platform
import stat
import subprocess
import tempfile
from check_chunked_native_hevc import (W,H,VIDEO,AUDIO,FORMAT,FIELDS,run,probe,
    input_args,full_graph,info)

LIMIT=16*1024*1024
PROFILE='qa.experimental.chunked-hevc-v1'
FILTER=f'trim=end_frame=30,settb=1/30,setpts=N,scale={W}:{H}:flags=bicubic,setsar=1,format=rgba,format=yuv420p'


def need(ok,message='CHECKPOINT_REFUSED'):
    if not ok:raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encoded(value):
    return json.dumps(value,sort_keys=True,separators=(',',':')).encode()


def file_bytes(path,cap=LIMIT):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
    with os.fdopen(fd,'rb') as file:
        s=os.fstat(file.fileno())
        need(stat.S_ISREG(s.st_mode) and s.st_uid==os.getuid() and s.st_nlink==1
            and not s.st_mode&0o077 and 0<s.st_size<=cap,'PRIVATE_FILE_INVALID')
        data=file.read(cap+1)
        need(len(data)==s.st_size,'FILE_CHANGED')
        return data


def file_sha(path):
    return digest(file_bytes(path))


def sync_dir(path):
    fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:os.fsync(fd)
    finally:os.close(fd)


def atomic_json(path,value):
    tmp=path.with_suffix('.new')
    fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'wb') as f:
        f.write(encoded(value));f.flush();os.fsync(f.fileno())
    os.replace(tmp,path);sync_dir(path.parent)


def certify_part(path):
    sha=file_sha(path)
    raw=probe(path)
    need(len(raw['streams'])==1,'CHUNK_STREAMS')
    v=raw['streams'][0]
    need((v.get('codec_name'),v.get('codec_tag_string'),v.get('width'),v.get('height'),
        v.get('pix_fmt'),v.get('time_base'),v.get('avg_frame_rate'))==
        ('hevc','hvc1',W,H,'yuv420p','1/15360','30/1'),'CHUNK_FORMAT')
    frames=raw['frames'];packets=raw['packets']
    ticks=[512*i for i in range(30)]
    need(len(frames)==len(packets)==30 and frames[0].get('key_frame')==1
        and 'K' in packets[0].get('flags','')
        and [x.get('best_effort_timestamp') for x in frames]==ticks
        and sorted((x.get('pts'),x.get('duration')) for x in packets)==[(t,512) for t in ticks],
        'CHUNK_CLOCK')
    # Independent full standalone decode, not packet metadata alone.
    hashes=run(['-i',path,'-an','-pix_fmt','yuv420p','-f','framemd5','-'])
    need(len([r for r in hashes.splitlines() if r.startswith(b'0,')])==30,'CHUNK_DECODE')
    header=v.get('extradata_hash')
    need(type(header) is str and header.startswith('SHA256:'),'CHUNK_HEADER')
    need(file_sha(path)==sha,'CHUNK_CHANGED')
    return {'sha256':sha,'size':path.stat().st_size,'header':header,'frames':30,
        'durationTicks':15360,'decodedSha256':digest(hashes),
        'stream':{k:v.get(k) for k in FIELDS},
        'frameColor':digest(encoded([{k:x.get(k) for k in FIELDS[5:11]} for x in frames]))}


def fingerprint(sources,project,config):
    return digest(encoded({'profile':PROFILE,'sourceHashes':[file_sha(p) for p in sources],
        'project':project,'config':config}))


class Checkpoint:
    def __init__(self,root,sources,project,config,*,resume=False):
        self.root=root;self.sources=sources;self.project=project;self.config=config
        self.path=root/'state.json'
        if resume:
            s=root.lstat()
            need(stat.S_ISDIR(s.st_mode) and s.st_uid==os.getuid() and not s.st_mode&0o077,'PRIVATE_ROOT_INVALID')
            self.state=json.loads(file_bytes(self.path,65536))
        else:
            root.mkdir(mode=0o700)
            self.state={'profile':PROFILE,'binding':fingerprint(sources,project,config),'parts':[]}
            atomic_json(self.path,self.state)
        self._validate()
    def _validate(self):
        need(type(self.state) is dict and set(self.state)=={'profile','binding','parts'}
            and self.state['profile']==PROFILE and type(self.state['parts']) is list and len(self.state['parts'])<=3,
            'STATE_SCHEMA')
        need(self.state['binding']==fingerprint(self.sources,self.project,self.config),'BINDING_MISMATCH')
        # Only contiguous certified entries may be reused. Refuse corrupt
        # committed segments rather than silently regenerating them.
        for i,p in enumerate(self.state['parts']):
            need(p==certify_part(self.root/f'part{i}.mp4'),'CHUNK_CERTIFICATE_MISMATCH')
            if i:need(p['stream']==self.state['parts'][0]['stream'],'CHUNK_STREAM_MISMATCH')
    def next(self):
        self._validate()
        i=len(self.state['parts']);need(i<3,'ALREADY_COMPLETE')
        result=self.root/f'part{i}.mp4';tmp=self.root/f'part{i}.pending.mp4'
        # A failed encoder or power loss before record publication leaves an
        # uncommitted artifact; never use it as a checkpoint.
        for orphan in (tmp,result):
            if orphan.exists() or orphan.is_symlink():orphan.unlink()
        run(['-threads','1','-i',self.sources[i],'-vf',FILTER,'-an','-t','1','-r','30',*VIDEO,*FORMAT,tmp])
        receipt=certify_part(tmp)
        if i:need(receipt['stream']==self.state['parts'][0]['stream'],'CHUNK_STREAM_MISMATCH')
        need(self.state['binding']==fingerprint(self.sources,self.project,self.config),'BINDING_MISMATCH')
        # Atomic part rename before manifest publication. A crash between the
        # two leaves an orphan which next() will discard, not accept.
        with tmp.open('rb') as f:os.fsync(f.fileno())
        os.replace(tmp,result);sync_dir(self.root)
        self.state['parts'].append(receipt)
        atomic_json(self.path,self.state)
    def finish(self,reference):
        self._validate();need(len(self.state['parts'])==3,'INCOMPLETE')
        audio=self.root/'continuous.m4a';manifest=self.root/'manifest.ffconcat';temp=self.root/'output.pending.mp4';final=self.root/'output.mp4'
        for p in (audio,manifest,temp,final):need(not p.exists() and not p.is_symlink(),'OUTPUT_ALREADY_EXISTS')
        _,audio_graph=full_graph(self.sources)
        run([*input_args(self.sources),'-filter_complex',';'.join(audio_graph),'-map','[outa]','-t','3',*AUDIO,*FORMAT,audio])
        manifest.write_text('ffconcat version 1.0\n'+''.join(f'file part{i}.mp4\nduration 1.000000\n' for i in range(3)))
        run(['-f','concat','-safe','1','-i',manifest,'-i',audio,'-map','0:v','-map','1:a','-c','copy','-tag:v','hvc1',*FORMAT,temp])
        # The QA proof has the exact native reference. Product code would
        # need a separately specified acceptance certificate, not this comparison.
        expected,actual=info(reference),info(temp)
        need(expected==actual,'FINAL_CLOCK_METADATA')
        pcm=lambda f:run(['-i',f,'-vn','-ac','2','-ar','48000','-f','s16le','-'])
        a,b=pcm(reference),pcm(temp);need(a==b,'FINAL_PCM_MISMATCH')
        need(self.state['binding']==fingerprint(self.sources,self.project,self.config),'BINDING_MISMATCH')
        need(file_bytes(temp),'FINAL_INVALID')
        with temp.open('rb') as f:os.fsync(f.fileno())
        os.replace(temp,final);sync_dir(self.root)
        return {'frames':len(actual['framePTS']),'declaredAudioSamples':144000,
            'decodedStereoPCMSamples':len(a)//4,'videoPTSAndMetadataExact':True,'PCMExact':True,
            'finalSHA256':file_sha(final)}


def refused(fn,reason):
    try:fn()
    except (ValueError,OSError) as e:
        need(str(e)==reason,'UNEXPECTED_REFUSAL')
    else:raise AssertionError('unexpected acceptance')


def main():
    # Keep all synthetic artifacts private and delete the QA directory on exit.
    old=os.umask(0o077)
    try:
        with tempfile.TemporaryDirectory(prefix='qa-private-checkpoint-') as d:
            root=pathlib.Path(d);parts=root/'checkpoint';sources=[]
            for i in range(3):
                p=root/f'source{i}.mp4';sources.append(p)
                run(['-f','lavfi','-i','testsrc2=s=320x180:r=30','-f','lavfi','-i',
                    f'sine=frequency={250+i*100}:sample_rate=48000','-t','1','-vf',f'hue=h={i*67}',
                    '-c:v','libx264','-preset','ultrafast','-threads','1','-pix_fmt','yuv420p','-c:a','aac',*FORMAT,p])
            graph=full_graph(sources)
            project={'version':1,'width':W,'height':H,'fps':30,
                'clips':[{'asset':i,'startFrame':30*i,'length':30,'sourceFrame':0} for i in range(3)]}
            config={'codec':VIDEO,'audio':AUDIO,'format':FORMAT,'videoFilter':FILTER,'graphs':graph,
                'ffmpegVersion':digest(subprocess.check_output(['ffmpeg','-version'])),
                'platform':platform.mac_ver()[0]}
            baseline=root/'reference.mp4'
            run([*input_args(sources),'-filter_complex',';'.join(graph[0]+graph[1]),'-map','[outv]','-map','[outa]',
                '-t','3','-r','30',*VIDEO,*AUDIO,*FORMAT,baseline])
            first=Checkpoint(parts,sources,project,config);first.next()
            saved=file_bytes(first.path);one=file_sha(parts/'part0.mp4')
            refused(lambda:first.finish(baseline),'INCOMPLETE')
            first=None
            # Simulated interruption between native chunks: an incomplete
            # uncommitted file and no final/continuous audio artifacts.
            (parts/'part1.pending.mp4').write_bytes(b'not a completed video')
            need(not (parts/'output.mp4').exists() and not (parts/'continuous.m4a').exists())
            refused(lambda:Checkpoint(parts,sources,project|{'fps':25},config,resume=True),'BINDING_MISMATCH')
            refused(lambda:Checkpoint(parts,sources,project,config|{'codec':['invalid']},resume=True),'BINDING_MISMATCH')
            original=file_bytes(sources[0]);sources[0].write_bytes(original+b'x')
            refused(lambda:Checkpoint(parts,sources,project,config,resume=True),'BINDING_MISMATCH')
            sources[0].write_bytes(original)
            corrupt=parts/'part0.mp4';video=file_bytes(corrupt);corrupt.write_bytes(video+b'x')
            # Valid container prefix may still decode. Immutable hash rejects.
            refused(lambda:Checkpoint(parts,sources,project,config,resume=True),'CHUNK_CERTIFICATE_MISMATCH')
            corrupt.write_bytes(video);stamp=corrupt.stat().st_mtime_ns
            need(file_bytes(parts/'state.json')==saved)
            resumed=Checkpoint(parts,sources,project,config,resume=True)
            need(len(resumed.state['parts'])==1)
            resumed.next();resumed.next()
            need(file_sha(corrupt)==one and corrupt.stat().st_mtime_ns==stamp,'REENCODED_CHECKPOINT')
            result=resumed.finish(baseline)
            result.pop('finalSHA256')
            print(json.dumps({**result,'reusedVerifiedSegments':1,'newSegments':2,
                'mismatchRefusals':3,'incompleteFinalizeRefused':True,'corruptChunkRefused':True,'uncommittedChunkDiscarded':True,
                'audioEncodedOnceAfterResume':True,'atomicFinalPublished':True,
                'nativeReferencePixelIdentityClaimed':False}))
    finally:os.umask(old)

if __name__=='__main__':main()
