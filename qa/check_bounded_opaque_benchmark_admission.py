"""Generate 3 of the exact QA03 benchmark sources; proof only, no 4K render."""
import json
import pathlib
import subprocess
import tempfile
import sys
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import bounded_cut_mix as bounded
from test_bounded_cut_mix import fixture

def main():
    with tempfile.TemporaryDirectory() as directory:
        root=pathlib.Path(directory)
        p=fixture();p.update(width=3840,height=2160)
        files={}
        for i,(clip,asset) in enumerate(zip(p['clips'],p['assets'])):
            path=root/f'source{i}.mp4'
            subprocess.run(['ffmpeg','-v','error','-nostdin','-f','lavfi','-i',
                f'color={"blue" if i%2 else "red"}:s=320x180:r=30','-f','lavfi',
                '-i',f'sine=frequency={250+10*i}:sample_rate=48000','-t','12',
                '-c:v','libx264','-preset','ultrafast','-threads','1','-c:a','aac',
                '-movflags','+faststart',str(path)],check=True,timeout=20)
            clip.update(start=i*12,duration=12)
            asset.update(duration=12,nativeAacSamples=576000,reverseSource={'fps':30,'frames':360},filename=path.name)
            files[asset['id']]=(asset,path)
        def reader(command):
            return subprocess.run(command,capture_output=True,check=True,timeout=5).stdout
        verified=bounded.verify(p,files.__getitem__,'ffprobe',
            lambda ext:['-protocol_whitelist','file','-f','mov'],reader)
        assert verified is not None
        clips,dims,untagged=verified
        graph=[]
        direct=bounded.graph_filters(clips,dims,3840,2160,[2,3,4],graph,direct_opaque=untagged)
        assert direct and 'overlay=' not in ';'.join(graph)
        print(json.dumps({'exactBenchmarkGeneratorSources':3,'sourceDurationSeconds':12,
            'sourceWidth':dims[0],'sourceHeight':dims[1],'outputProfile':[3840,2160,30],
            'sourceMediaCertified':True,'untagged':untagged,'directGraph':direct,'renderSubmitted':False}))
if __name__=='__main__':main()
