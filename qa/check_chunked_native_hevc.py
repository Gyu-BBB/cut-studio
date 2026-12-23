"""QA-only segmented HEVC candidate on generated non-sensitive clips.
No scheduling, real projects, retries, or long/4K rendering.
"""
import hashlib
import json
import math
import pathlib
import subprocess
import sys
import tempfile
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import bounded_cut_mix

FF='ffmpeg'
W,H=1280,720
DURATION=3
VIDEO=['-c:v','hevc_videotoolbox','-allow_sw','0','-profile:v','main','-q:v','65','-tag:v','hvc1']
AUDIO=['-c:a','aac','-b:a','192k']
FORMAT=['-movflags','+faststart']
FIELDS=('codec_name','profile','width','height','pix_fmt','color_range','color_space','color_transfer','color_primaries','chroma_location','sample_aspect_ratio','r_frame_rate','avg_frame_rate','time_base','codec_tag_string','extradata_hash')

def run(args):
    return subprocess.run([FF,'-v','error','-nostdin','-filter_complex_threads','1',*map(str,args)],capture_output=True,check=True,timeout=30).stdout

def probe(path):
    p=subprocess.run(['ffprobe','-v','error','-show_streams','-show_packets','-show_frames',
        '-show_data_hash','sha256','-of','json',str(path)],capture_output=True,check=True,timeout=10)
    val=json.loads(p.stdout)
    mixed=val.pop('packets_and_frames',[])
    val.setdefault('frames',[x for x in mixed if x['type']=='frame'])
    val.setdefault('packets',[x for x in mixed if x['type']=='packet'])
    return val

def input_args(paths):
    args=['-f','lavfi','-i',f'color=black:s={W}x{H}:r=30:d={DURATION}',
        '-f','lavfi','-i',f'anullsrc=r=48000:cl=stereo:d={DURATION}']
    for path in paths:args+=['-threads','1','-i',path]
    return args

def full_graph(paths):
    g=[]
    bounded_cut_mix.graph_filters([{'duration':1} for p in paths],(320,180),W,H,
        list(range(2,2+len(paths))),g,direct_opaque=True)
    video=[row for row in g if 'smallv' in row or 'boundedv' in row]
    audio=[row for row in g if 'smalla' in row or 'boundeda' in row]
    video+=['[boundedcanvas]format=yuv420p[outv]']
    audio+=['[1:a][boundeda]amix=inputs=2:duration=first:normalize=0,alimiter=limit=.97:latency=1[outa]']
    return video,audio

def info(path):
    raw=probe(path)
    v,a=raw['streams']
    assert (v['codec_name'],a['codec_name'])==('hevc','aac')
    assert int(v['nb_frames'])==90
    vf=[x for x in raw['frames'] if x['media_type']=='video']
    vp=[x for x in raw['packets'] if x['codec_type']=='video']
    assert len(vf)==len(vp)==90
    assert len({p['pts'] for p in vp})==90
    assert [k['best_effort_timestamp'] for k in vf]==[512*i for i in range(90)]
    assert int(a['duration_ts'])==144000
    return {'videoMetadata':{k:v.get(k) for k in FIELDS},
        'framePTS':[k['best_effort_timestamp'] for k in vf],
        'packetPTS':sorted((k['pts'],k['duration']) for k in vp),
        'frameColor':[{k:x.get(k) for k in FIELDS[5:11]} for x in vf],
        'audioDurationSamples':int(a['duration_ts'])}

def psnr(video,ref,stats):
    # Independent comparison to rendered, uncompressed source reference rather
    # than treating the lossy continuous encode as ground truth.
    run(['-i',video,'-f','rawvideo','-pix_fmt','yuv420p','-s',f'{W}x{H}','-r','30','-i',ref,
        '-lavfi',f'[0:v][1:v]psnr=stats_file={stats}','-an','-f','null','-'])
    values=[]
    for line in stats.read_text().splitlines():
        row=dict(x.split(':') for x in line.split())
        values.append(float(row['mse_avg']))
    assert len(values)==90
    db=lambda x: math.inf if x==0 else 10*math.log10(255*255/x)
    return {'meanPSNRdB':round(db(sum(values)/len(values)),4),'minFramePSNRdB':round(db(max(values)),4)},[db(x) for x in values]

def main():
    with tempfile.TemporaryDirectory(prefix='qa03-chunks-') as td:
        root=pathlib.Path(td);sources=[]
        for i in range(3):
            out=root/f'source{i}.mp4';sources.append(out)
            run(['-f','lavfi','-i','testsrc2=s=320x180:r=30','-f','lavfi','-i',
                f'sine=frequency={250+i*100}:sample_rate=48000','-t','1',
                '-vf',f'hue=h={i*67}','-c:v','libx264','-preset','ultrafast','-threads','1','-pix_fmt','yuv420p',
                '-c:a','aac',*FORMAT,out])
        video,audio=full_graph(sources)
        baseline=root/'whole.mp4'
        run([*input_args(sources),'-filter_complex',';'.join(video+audio),'-map','[outv]','-map','[outa]',
            '-t','3','-r','30',*VIDEO,*AUDIO,*FORMAT,baseline])
        # For audio one encode over exact project sample clock and limiter
        # state. Do not segment/reset AAC, and do not use independent clip PCM
        # post-limiter, which would alter boundary transients.
        sound=root/'continuous.m4a'
        run([*input_args(sources),'-filter_complex',';'.join(audio),'-map','[outa]','-t','3',*AUDIO,*FORMAT,sound])
        chunks=[]
        for i,source in enumerate(sources):
            part=root/f'part{i}.mp4';chunks.append(part)
            run(['-threads','1','-i',source,'-vf',
                f'trim=end_frame=30,settb=1/30,setpts=N,scale={W}:{H}:flags=bicubic,setsar=1,format=rgba,format=yuv420p',
                '-an','-t','1','-r','30',*VIDEO,*FORMAT,part])
        manifest=root/'manifest.ffconcat'
        manifest.write_text('ffconcat version 1.0\n'+''.join(f'file {part.name}\nduration 1.000000\n' for part in chunks))
        segmented=root/'joined.mp4'
        run(['-f','concat','-safe','1','-i',manifest,'-i',sound,'-map','0:v','-map','1:a','-c','copy','-tag:v','hvc1',*FORMAT,segmented])
        whole=info(baseline);joined=info(segmented)
        # A new HEVC encoder session may change VPS/SPS/PPS, so check its
        # hash explicitly before considering a stream-copy join candidate.
        metadata_same=whole['videoMetadata']==joined['videoMetadata']
        assert metadata_same
        assert whole['framePTS']==joined['framePTS']
        assert whole['packetPTS']==joined['packetPTS']
        assert whole['frameColor']==joined['frameColor']
        assert whole['audioDurationSamples']==joined['audioDurationSamples']
        pcm=lambda f:run(['-i',f,'-vn','-ac','2','-ar','48000','-f','s16le','-'])
        a,b=pcm(baseline),pcm(segmented)
        assert a==b
        vhash=lambda f:hashlib.sha256(run(['-i',f,'-an','-pix_fmt','yuv420p','-f','framemd5','-'])).hexdigest()
        chunk_hashes=[probe(p)['streams'][0].get('extradata_hash') for p in chunks]
        assert all(chunk_hashes) and len(set(chunk_hashes))==1
        reference=root/'reference.yuv'
        run([*input_args(sources),'-filter_complex',';'.join(video),'-map','[outv]','-an','-t','3',
            '-threads','1','-pix_fmt','yuv420p','-f','rawvideo',reference])
        old,old_frames=psnr(baseline,reference,root/'whole.stats')
        new,new_frames=psnr(segmented,reference,root/'joined.stats')
        deltas=[b-a for a,b in zip(old_frames,new_frames)]
        stats={'monolithic':old,'segmented':new,'minFrameDeltaDB':round(min(deltas),4),
            'framesWorseBy1dB':sum(d< -1 for d in deltas)}
        print(json.dumps({'frames':90,'videoPTSExact':True,'videoPacketPTSExact':True,'decodedPCMSamplesStereo':len(a)//4,
            'declaredAudioSamples':144000,'audioPCMExact':True,'frameColorSame':True,
            'streamMetadataSame':metadata_same,'chunkHeadersSame':len(set(chunk_hashes))==1,
            'decodedVideoHashesSame':vhash(baseline)==vhash(segmented),'quality':stats}))
if __name__=='__main__':main()
