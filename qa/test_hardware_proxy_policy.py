"""Pure hardware proxy policy/provenance tests; no real media subprocesses."""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
import hardware_proxy as h


def fixture(dimensions=(1280,720),audio=True):
    v={'codec_type':'video','codec_name':'h264','codec_tag_string':'avc1','pix_fmt':'yuv420p',
       'width':dimensions[0],'height':dimensions[1],'avg_frame_rate':'30/1','r_frame_rate':'30/1',
       'nb_frames':'3','start_time':'0','duration':'.1','sample_aspect_ratio':'1:1'}
    a={'codec_type':'audio','codec_name':'aac','profile':'LC','channels':2,'sample_rate':'48000',
       'start_time':'0','duration':'.1'}
    return {'streams':[v]+([a] if audio else []),'format':{'duration':'.1'}}, {'frames':[{'best_effort_timestamp_time':x} for x in ('0','.033333','.066667')]}

class ProxyPolicy(unittest.TestCase):
    def test_proxy_inventory_includes_aac_not_just_video(self):
        def fixture(text,rc=0):return lambda args:SimpleNamespace(returncode=rc,stdout=text)
        table=b'Encoders:\n V..... h264_videotoolbox VT\n A..... aac LC\n'
        self.assertEqual(h.encoder_inventory('ffmpeg',fixture(table)),{'h264_videotoolbox','aac'})
        self.assertEqual(h.encoder_inventory('ffmpeg',fixture(b'Encoders:\n V..... h264_videotoolbox VT\n')),{'h264_videotoolbox'})
        self.assertIsNone(h.encoder_inventory('ffmpeg',fixture(table,1)))
        self.assertIsNone(h.encoder_inventory('ffmpeg',fixture(b'unknown listing')))

    def test_clock_and_scope(self):
        self.assertEqual(h.proof(*fixture(),(1280,720)),{'frames':3,'audioChannels':2})
        self.assertEqual(h.proof(*fixture(audio=False),(1280,720)),{'frames':3,'audioChannels':None})
        for key,value in [('pix_fmt','yuv420p10le'),('avg_frame_rate','24/1'),('nb_frames','91'),('color_transfer','smpte2084'),('side_data_list',[{}])]:
            raw,frames=fixture();raw['streams'][0][key]=value
            with self.assertRaises(ValueError):h.proof(raw,frames,(1280,720))
        raw,frames=fixture();frames['frames'][1]['best_effort_timestamp_time']='.05'
        with self.assertRaises(ValueError):h.proof(raw,frames,(1280,720))

    def test_separate_cache_and_explicit_hardware_no_fallback(self):
        with tempfile.TemporaryDirectory() as root:
            media=Path(root);src=media/'id.mp4';src.write_bytes(b'source bytes')
            software=media/'id.proxy.mp4';software.write_bytes(b'old x264 cache')
            ff=media/'ffmpeg';ff.write_bytes(b'fake executable');fp=media/'ffprobe';fp.touch()
            asset={'id':'id','type':'video','width':1280,'height':720,'duration':.1,'hasAudio':True}
            calls=[];fail=False
            def fake(args):
                calls.append(args)
                if args[0]==str(ff):
                    if fail:return SimpleNamespace(returncode=1,stdout=b'')
                    self.assertIn('h264_videotoolbox',args);self.assertEqual(args[args.index('-allow_sw')+1],'0');self.assertNotIn('libx264',args)
                    Path(args[-1]).write_bytes(b'result'*200)
                    return SimpleNamespace(returncode=0,stdout=b'')
                data,frames=fixture((960,540) if Path(args[-1]).name=='proxy.mp4' else (1280,720))
                return SimpleNamespace(returncode=0,stdout=json.dumps(frames if '-show_frames' in args else data).encode())
            def generate(listed={'h264_videotoolbox','aac'}):return h.generate(media,asset,src,str(ff),str(fp),[],listed,runner=fake)
            with self.assertRaises(ValueError):generate({'libx264','aac'})
            self.assertFalse(calls)
            r,reused=generate();self.assertFalse(reused);self.assertEqual(len(calls),5)
            self.assertEqual(h.serve(media,asset,src,r['cacheKey']),b'result'*200)
            self.assertEqual(generate(),(r,True));self.assertEqual(len(calls),5)
            self.assertEqual(software.read_bytes(),b'old x264 cache')
            video,meta=h.locations(h.cache_root(media),'id',r['cacheKey'])
            video.write_bytes(b'bad')
            with self.assertRaises(ValueError):generate()
            with self.assertRaises(ValueError):h.serve(media,asset,src,r['cacheKey'])
            video.write_bytes(b'result'*200)
            src.write_bytes(b'changed input')
            with self.assertRaises(ValueError):h.serve(media,asset,src,r['cacheKey'])
            fail=True
            with self.assertRaises(ValueError):generate()
            self.assertEqual(list(h.cache_root(media).glob('*.json')),[meta]);self.assertEqual(software.read_bytes(),b'old x264 cache')

    def test_source_scope_and_symlink(self):
        base={'type':'video','width':1280,'height':720,'duration':.1}
        h.source_scope(base,Path('a.mp4'))
        for update in ({'previewUrl':'/preview/x'},{'duration':4},{'height':1080},{'nativeHdr10':True}):
            with self.assertRaises(ValueError):h.source_scope({**base,**update},Path('a.mp4'))
        with tempfile.TemporaryDirectory() as root:
            root=Path(root);a=root/'a';a.write_bytes(b'a');b=root/'b';b.symlink_to(a)
            with self.assertRaises(OSError):h.read_regular(b)

if __name__=='__main__':unittest.main()
