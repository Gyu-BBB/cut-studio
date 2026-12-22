"""Private MP4 derivative and subprocess argument regression checks."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from mcp_approved_video_import import ApprovedVideoImportStore
from mcp_read_store import ReadFault
import server


class PrivateVideoImportGuard(unittest.TestCase):
    def test_sidecar_derivative_and_original_change_refuse_before_publication(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for name in ('projects','media','mcp-media-import'):
                (root/name).mkdir(mode=0o700)
            token='a'*32
            source=root/'mcp-media-import'/(token+'.mp4')
            raw=b'0000ftyp'  # Parser is mocked; only publication guard is exercised.
            source.write_bytes(raw)
            source.chmod(0o600)
            store=ApprovedVideoImportStore(root,(token,hashlib.sha256(raw).hexdigest()))
            try:
                for metadata_extra,payload in (({'previewFilename':'no.mp4'},raw),
                                               ({'previewUrl':'/preview/example'},raw),
                                               ({},b'different')):
                    def stage(_src,ident,_name,*,media_dir,**kwargs):
                        asset={'id':ident,'type':'video','duration':1,'width':128,'height':96}
                        (media_dir/(ident+'.mp4')).write_bytes(payload)
                        (media_dir/(ident+'.json')).write_text(json.dumps(
                            {**asset,'filename':ident+'.mp4',**metadata_extra}))
                        return asset
                    with patch('mcp_approved_video_import._probe'),patch('server.store_media',side_effect=stage):
                        with self.assertRaisesRegex(ReadFault,'VIDEO_IMPORT_UNSUPPORTED'):
                            store.apply_approved_video_import(token)
                    self.assertEqual(list((root/'media').iterdir()),[])
                    self.assertEqual(source.read_bytes(),raw)
            finally:
                store.close()

    def test_private_registration_probe_and_helper_arguments_use_same_guard(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            source=root/'source.mp4'
            source.write_bytes(b'fixture')
            v={'codec_type':'video','codec_name':'h264','pix_fmt':'yuv420p','width':128,'height':96,'duration':'1'}
            a={'codec_type':'audio','codec_name':'aac','profile':'LC','channels':2,'duration':'1'}
            class Probe:
                returncode=0
                stdout=json.dumps({'streams':[v,a],'format':{'duration':'1'}}).encode()
            for private in (False,True):
                expected=server.file_input('.mp4')
                if private:expected+=['-enable_drefs','0','-use_absolute_path','0']
                with patch('server.subprocess.run',return_value=Probe()) as probe, \
                     patch('server.native_aac_clock.eligible',return_value=True), \
                     patch('server.native_aac_clock.verify',return_value=None) as aac, \
                     patch('server.clip_retime.reverse_source_info',return_value={'fps':30,'frames':30}), \
                     patch('server.clip_retime.reverse_audio_proof',return_value=None) as reverse, \
                     patch('server.rgb_video_adjustment.proof',return_value=None) as rgb:
                    server.store_media(source,'fixture','proof.mp4',media_dir=root,private_mp4_import=private)
                    self.assertEqual(probe.call_args.args[0][3:3+len(expected)],expected)
                    self.assertEqual(aac.call_args.args[-1],expected)
                    for helper in (reverse,rgb):
                        self.assertEqual(helper.call_args.args[-1]('.mp4'),expected)


if __name__=='__main__':
    unittest.main()
