"""Pure held-FD synthetic registration/probe doubles and adversarial replacement."""
import copy,json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from qa.test_fcpxml_opacity import authored,FPS,ROWS
import fcpxml_opacity as f
import server

class Registry(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.media=Path(self.temp.name).resolve();self.source=self.media/'a.mp4';self.src=b'independent mock media bytes'
        self.source.write_bytes(self.src)
        self.asset={'id':'a','type':'video','name':'a.mp4','duration':2.,'width':1280,'height':720,'hasAudio':False,'url':'/media/a','filename':'a.mp4'}
        self.meta=self.media/'a.json';self.meta.write_text(json.dumps(self.asset));self.probes=[];self.validations=[]
    def probe(self,fd,ffprobe,deadline,packets):
        self.assertEqual(ffprobe,'not-executed');os.lseek(fd,0,os.SEEK_SET);self.assertEqual(os.read(fd,65536),self.src)
        self.probes.append((fd,packets))
        if packets:return b''.join(f'{i*1000},1000\n'.encode() for i in range(50))
        return json.dumps({'streams':[{'codec_type':'video','codec_name':'h264','width':1280,'height':720,'nb_frames':'50',
            'r_frame_rate':'25/1','avg_frame_rate':'25/1','sample_aspect_ratio':'1:1','field_order':'progressive',
            'time_base':'1/25000','duration_ts':50000,'duration':'2','start_pts':0,'start_time':'0'}],'format':{'start_time':'0'}}).encode()
    def validate(self,p,*,isolated_assets):
        self.validations.append(copy.deepcopy(isolated_assets))
        self.assertEqual(set(isolated_assets),{'a'});self.assertNotIn('filename',isolated_assets['a'][0])
        with patch.object(server,'read_asset',side_effect=AssertionError('global registry reread')):
            return server.validate(p,isolated_assets=isolated_assets)
    def load(self,probe=None,validate=None,payload=None):
        return f.import_registered(payload or {'profile':f.PROFILE,'xml':authored(),'assetIds':['a']},self.media,'not-executed',validate or self.validate,probe=probe or self.probe)
    def out(self,p,probe=None,validate=None):
        return f.export_registered({'profile':f.PROFILE,'project':p},self.media,'not-executed',validate or self.validate,probe=probe or self.probe)
    def test_same_fd_snapshot_import_export_and_uri(self):
        before={p.name:p.read_bytes() for p in self.media.iterdir()}
        # The XML is deliberately a different local basename-matched path;
        # the held registry file alone is read/probed.
        result=self.load();self.assertTrue(result['selectedRegistryClockVerified']);self.assertFalse(result['originalSourceIdentityVerified'])
        p=result['project'];self.assertEqual([c['opacity'] for c in p['clips']],[0,.375,1])
        self.assertEqual(len(self.probes),2);self.assertEqual(self.probes[0][0],self.probes[1][0])
        out=self.out(p);self.assertIn(self.source.as_uri(),out['xml']);self.assertNotIn('/not-opened/a.mp4',out['xml'])
        self.assertEqual(len(self.probes),4);self.assertEqual(self.probes[2][0],self.probes[3][0])
        self.assertEqual(before,{p.name:p.read_bytes() for p in self.media.iterdir()})
        self.assertTrue(out['selectedRegistryClockVerified'])
    def test_malformed_streams_packets_and_metadata_refuse(self):
        def malformed(fd,ffprobe,deadline,packets):
            if packets:return b'0,1000\n'
            return self.probe(fd,ffprobe,deadline,packets)
        with self.assertRaises(ValueError):self.load(probe=malformed)
        def wrong_stream(fd,ffprobe,deadline,packets):
            raw=self.probe(fd,ffprobe,deadline,packets)
            if packets:return raw
            info=json.loads(raw);info['streams'][0]['codec_name']='mpeg2video';return json.dumps(info).encode()
        with self.assertRaises(ValueError):self.load(probe=wrong_stream)
        with self.assertRaises(ValueError):self.load(probe=lambda *a:b'invalid json')
        self.meta.write_text(json.dumps(self.asset|{'filename':'../outside.mp4'}))
        with self.assertRaises(ValueError):self.load()
    def test_media_path_replacement_during_probe_refuses_no_unrelated_write(self):
        def changed(fd,ffprobe,deadline,packets):
            raw=self.probe(fd,ffprobe,deadline,packets)
            if not packets:
                self.source.rename(self.media/'displaced.mp4');self.source.write_bytes(b'unrelated sentinel')
            return raw
        with self.assertRaises(ValueError):self.load(probe=changed)
        self.assertEqual(self.source.read_bytes(),b'unrelated sentinel');self.assertEqual((self.media/'displaced.mp4').read_bytes(),self.src)
    def test_metadata_replaced_during_validation_refuses_import_and_export(self):
        p=self.load()['project']
        original=self.meta.read_bytes()
        def changed(q,*,isolated_assets):
            result=self.validate(q,isolated_assets=isolated_assets)
            self.meta.write_text(json.dumps(self.asset|{'name':'Unrelated'}))
            return result
        with self.assertRaises(ValueError):self.load(validate=changed)
        self.assertEqual(json.loads(self.meta.read_bytes())['name'],'Unrelated')
        self.meta.write_bytes(original)
        with self.assertRaises(ValueError):self.out(p,validate=changed)
        self.assertEqual(json.loads(self.meta.read_bytes())['name'],'Unrelated')
    def test_same_length_bytes_modified_and_symlink_refusal(self):
        def changed(fd,ffprobe,deadline,packets):
            raw=self.probe(fd,ffprobe,deadline,packets)
            if packets:self.source.write_bytes(b'z'*len(self.src))
            return raw
        with self.assertRaises(ValueError):self.load(probe=changed)
        self.source.unlink();self.source.symlink_to(self.meta)
        with self.assertRaises(ValueError):self.load()
    def test_shared_metadata_contradictions_refused_in_both_directions(self):
        p=self.load()['project']
        cases=[('stream',{'color_transfer':'smpte2084'}),('stream',{'color_primaries':'bt2020'}),
               ('stream',{'tags':{'timecode':'01:00:00:00'}}),('format',{'tags':{'TIMEcode':'01:00:00:00'}}),
               ('format',{'start_time':'0.04'}),('stream',{'start_time':'0.04'}),
               ('stream',{'side_data_list':[{'rotation':90}]}),('stream',{'duration_ts':49000}),
               ('format',{'start_time':'not-a-time'})]
        for where,change in cases:
            def contradictory(fd,ffprobe,deadline,packets):
                raw=self.probe(fd,ffprobe,deadline,packets)
                if packets:return raw
                info=json.loads(raw);(info['streams'][0] if where=='stream' else info['format']).update(change)
                return json.dumps(info).encode()
            with self.subTest(where=where,change=change):
                with self.assertRaises(ValueError):self.load(probe=contradictory)
                with self.assertRaises(ValueError):self.out(p,probe=contradictory)
        def missing_format(fd,ffprobe,deadline,packets):
            raw=self.probe(fd,ffprobe,deadline,packets)
            if packets:return raw
            info=json.loads(raw);info.pop('format');return json.dumps(info).encode()
        with self.assertRaises(ValueError):self.load(probe=missing_format)
        with self.assertRaises(ValueError):self.out(p,probe=missing_format)
    def test_fixed_stream_container_probe_command_no_actual_execution(self):
        fd=os.open(self.source,os.O_RDONLY)
        try:
            import time
            with patch.object(f.subprocess,'Popen',side_effect=OSError('mock only')) as launch:
                with self.assertRaises(OSError):f.probe_opacity_fd(fd,'fixed-ffprobe',time.monotonic()+2,False)
                cmd=launch.call_args.args[0];kw=launch.call_args.kwargs
                self.assertEqual(cmd,['fixed-ffprobe','-v','error','-f','mov','-protocol_whitelist','file','-enable_drefs','0','-use_absolute_path','0','-show_streams','-show_format','-of','json',f'/dev/fd/{fd}'])
                self.assertEqual(kw['pass_fds'],(fd,));self.assertTrue(kw['close_fds'])
            with patch.object(f.held,'probe_fd',return_value=b'fixed') as packet:
                self.assertEqual(f.probe_opacity_fd(fd,'fixed-ffprobe',123,True),b'fixed')
                packet.assert_called_once_with(fd,'fixed-ffprobe',123,True)
        finally:os.close(fd)
    def test_source_caps_before_probe(self):
        with patch.object(f.held,'MAX_BYTES',2):
            with self.assertRaises(ValueError):self.load()
        self.assertFalse(self.probes)

if __name__=='__main__':unittest.main()
