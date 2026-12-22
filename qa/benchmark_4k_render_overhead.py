"""Short 4K benchmark; isolated app graph, no live editor or real assets."""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
FF='/opt/homebrew/bin/ffmpeg'
FP='/opt/homebrew/bin/ffprobe'
FPS=30
D=4
W,H=3840,2160


def cmd(args):
    return subprocess.run([str(x) for x in args],check=True,capture_output=True,timeout=90).stdout


def fixture(dest):
    cmd([FF,'-v','error','-nostdin','-f','lavfi','-i',
         'testsrc2=size=960x540:rate=30','-f','lavfi','-i','sine=frequency=421:sample_rate=48000',
         '-t',D,'-vf','scale=3840:2160:flags=fast_bilinear','-filter_threads','1',
         '-c:v','h264_videotoolbox','-allow_sw','0','-threads','2','-pix_fmt','yuv420p',
         '-b:v','2500k','-g','30','-c:a','aac','-movflags','+faststart',dest])


def inspect(file):
    detail=json.loads(cmd([FP,'-v','error','-show_streams','-show_format','-of','json',file]))
    v,a=(next(row for row in detail['streams'] if row['codec_type']==kind) for kind in ('video','audio'))
    assert [v['codec_name'],v['width'],v['height'],v['avg_frame_rate'],int(v['nb_frames']),a['codec_name'],int(a['sample_rate']),int(a['channels'])]==['hevc',W,H,'30/1',D*FPS,'aac',48000,2]
    assert abs(float(detail['format']['duration'])-D)<.035
    def digest(extra):
        raw=cmd([FF,'-v','error','-xerror','-nostdin','-threads','2','-i',file,*extra,'-f','framemd5','-'])
        rows=[line for line in raw.splitlines() if line and not line.startswith(b'#')]
        return len(rows),hashlib.sha256(b'\n'.join(rows)).hexdigest()
    frames,video=digest(['-map','0:v:0','-pix_fmt','yuv420p'])
    audio_frames,audio=digest(['-map','0:a:0','-c:a','pcm_s16le'])
    assert frames==D*FPS and audio_frames>0
    return {'frames':frames,'videoFrameTimestampHash':video,'pcmFrameTimestampHash':audio,'duration':float(detail['format']['duration'])}


def hardware_inputs(args,source):
    positions=[i for i,x in enumerate(args) if x=='-i' and args[i+1]==str(source)]
    assert len(positions)==2,positions
    out=args[:]
    for i in reversed(positions):out[i:i]=['-hwaccel','videotoolbox']
    return out


def full_frame_graph(original):
    parts=original.split(';')
    full0=next(s for s in parts if s.endswith('[clip0]'))
    full1=next(s for s in parts if s.endswith('[clip1]'))
    assert all('scale=3840:2160:flags=bicubic,setsar=1,format=rgba' in s and s.endswith('colorchannelmixer=aa=1.000000'+name)
               for s,name in ((full0,'[clip0]'),(full1,'[clip1]')))
    assert sum('overlay=' in s for s in parts)==2
    audio=[s for s in parts if '[2:a]' in s or '[3:a]' in s or s.endswith('[outa]')]
    assert len(audio)==3
    return ';'.join([full0,full1,'[clip0]setpts=PTS-STARTPTS[head]','[clip1]setpts=PTS-STARTPTS[tail]',
                     '[head][tail]concat=n=2:v=1:a=0,format=yuv420p[outv]',*audio])


def graph_null(args):
    # Map/composite/scale and audio mixing remain identical, including output t/r.
    # Remove only the final codec/container controls. Null avoids real encode/I/O.
    i=args.index('-c:v',args.index('-/filter_complex'))
    return args[:i]+['-c:v','wrapped_avframe','-c:a','pcm_s16le','-f','null','-']


def main():
    host=cmd(['/usr/sbin/sysctl','-n','machdep.cpu.brand_string']).decode().strip()
    assert host=='Apple M1',host
    repeats=int(os.environ.get('CUT_STUDIO_4K_REPEATS','3'))
    assert 1<=repeats<=5
    case=os.environ.get('CUT_STUDIO_4K_CASE','integer-seconds')
    cut,first_in,second_in={
        'integer-seconds':(60,0,60),
        'frame-59':(59,0,59),
        'frame-61':(61,0,61),
        'source-seek':(73,12,0),
    }[case]
    with tempfile.TemporaryDirectory(prefix='cut-4k-overhead-') as folder:
        work=Path(folder)
        os.environ['CUT_STUDIO_DATA']=str(work/'app')
        sys.path.insert(0,str(ROOT))
        import server
        for d in (server.MEDIA,server.PROJECTS,server.EXPORTS):d.mkdir(parents=True,exist_ok=True)
        native=work/'fixture.mp4'
        fixture(native)
        record=server.store_media(native,'fixture-4k','fixture.mp4')
        assert not record.get('previewUrl') and record['width']==W and record['height']==H
        _,source=server.read_asset('fixture-4k')
        project=server.validate({'version':1,'name':'4k-overhead','width':W,'height':H,'fps':FPS,'id':'benchmark',
          'tracks':[{'id':'v1','type':'visual','muted':False}],'assets':[{'id':'fixture-4k'}],
          'clips':[{'id':'c1','trackId':'v1','kind':'video','assetId':'fixture-4k','start':0,'sourceIn':first_in/FPS,'duration':cut/FPS},
                   {'id':'c2','trackId':'v1','kind':'video','assetId':'fixture-4k','start':cut/FPS,'sourceIn':second_in/FPS,'duration':(D*FPS-cut)/FPS,'brightness':.1}]})
        durations={k:[] for k in ('current','hardware','fullFrameConcat','graphNull','decodeOnly')}
        paths={}
        actual=[]
        def use_variant(which,index):
            token=f'{which}{index}'
            server.TASKS[token]={'state':'queued'}
            real=subprocess.Popen
            def captured(args,*a,**kw):
                assert '-/filter_complex' in args
                if not actual:
                    graph=Path(args[args.index('-/filter_complex')+1])
                    copied=work/'graph.txt';copied.write_bytes(graph.read_bytes())
                    actual.extend(args);actual[actual.index('-/filter_complex')+1]=str(copied)
                if which=='fullFrameConcat':
                    graph=Path(args[args.index('-/filter_complex')+1])
                    graph.write_text(full_frame_graph(graph.read_text()),encoding='utf-8')
                return real(hardware_inputs(args,source) if which=='hardware' else args,*a,**kw)
            start=time.perf_counter()
            with patch.object(subprocess,'Popen',new=captured):
                server.render(project,token,export_format='hevc')
            msg=server.TASKS[token]
            assert msg['state']=='complete',msg
            elapsed=time.perf_counter()-start
            durations[which].append(elapsed)
            paths[token]=server.EXPORTS/msg['filename']
            print(json.dumps({'variant':which,'run':index,'seconds':round(elapsed,3)}),flush=True)
        # Balanced order around clock changes rather than all current then all hw.
        for i in range(repeats):
            order=('current','hardware','fullFrameConcat')
            for kind in order[i%3:]+order[:i%3]:
                use_variant(kind,i)
        for i in range(repeats):
            for kind in ('graphNull','decodeOnly'):
                begin=time.perf_counter()
                if kind=='graphNull':
                    cmd(graph_null(actual))
                else:
                    cmd([FF,'-v','error','-xerror','-nostdin','-threads','2','-i',source,
                         '-map','0:v:0','-map','0:a:0','-f','null','-'])
                elapsed=time.perf_counter()-begin
                durations[kind].append(elapsed)
                print(json.dumps({'variant':kind,'run':i,'seconds':round(elapsed,3)}),flush=True)
        verified={token:inspect(file) for token,file in paths.items()}
        first=verified['current0']
        hardware_equal=all(v==first for k,v in verified.items() if not k.startswith('fullFrameConcat'))
        concat_equal=all(v==first for k,v in verified.items() if k.startswith('fullFrameConcat'))
        print(json.dumps({'git':cmd(['/usr/bin/git','-C',ROOT,'rev-parse','--short','HEAD']).decode().strip(),
            'host':host,'case':case,'seconds':D,'width':W,'height':H,'fps':FPS,'repeats':repeats,
            'medians':{k:round(statistics.median(v),3) for k,v in durations.items()},
            'samples':{k:[round(x,3) for x in v] for k,v in durations.items()},
            'hardwareDecodedVideoAndPcmHashesEqual':hardware_equal,'concatDecodedVideoAndPcmHashesEqual':concat_equal,
            'decodedOutput':first,'concatDecodedOutput':verified['fullFrameConcat0']}),flush=True)
        assert hardware_equal,verified


if __name__=='__main__':main()
