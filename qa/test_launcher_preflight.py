"""No user HOME, existing server, network changes, or dependency installs."""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class LauncherPreflightTest(unittest.TestCase):
    def setUp(self):
        scratch=tempfile.TemporaryDirectory(prefix='cut-offline-launch-')
        self.addCleanup(scratch.cleanup)
        self.working=Path(scratch.name)
        self.bin=self.working/'bin'; self.bin.mkdir()
        self.home=self.working/'plain-home'; self.home.mkdir()
        self.env={**os.environ,'HOME':str(self.home),'PATH':str(self.bin),
                  'PYTHONDONTWRITEBYTECODE':'1','http_proxy':'http://127.0.0.1:9',
                  'https_proxy':'http://127.0.0.1:9','ALL_PROXY':'http://127.0.0.1:9',
                  'CUT_STUDIO_DATA':str(self.working/'must-not-create')}

    def run_check(self,*args):
        return subprocess.run([sys.executable,'-B',str(ROOT/'launcher_preflight.py'),*args],
                              cwd=self.working,env=self.env,capture_output=True,text=True,timeout=20)

    def executable(self,name,text):
        tool=self.bin/name
        tool.write_text('#!/bin/sh\n'+text,encoding='utf-8')
        tool.chmod(0o755)
        return tool

    def report(self,result):
        self.assertEqual(list(self.home.iterdir()), [])
        self.assertFalse((self.working/'must-not-create').exists())
        return result.stdout+result.stderr

    def test_actual_finder_launcher_in_fresh_home_does_not_start_server_or_make_data(self):
        if sys.platform!='darwin':
            self.skipTest('macOS Finder launcher')
        for filename in ('컷 스튜디오 열기.command','launcher_preflight.py','media_toolchain.py','offline_media_routes.py'):
            shutil.copy2(ROOT/filename,self.working/filename)
        launch=subprocess.run([str(self.working/'컷 스튜디오 열기.command'),'--check-dependencies'],
                              env=self.env,cwd=self.working,capture_output=True,text=True,timeout=25)
        self.assertEqual(launch.returncode,0,self.report(launch))
        self.assertIn('32×32 H.264/AAC MP4 인코딩 및 FFprobe 확인',launch.stdout)
        self.assertNotIn('준비 완료: http',launch.stdout)
        self.assertFalse((self.working/'data').exists())
        self.assertFalse((self.working/'__pycache__').exists())

    def test_reports_both_absent_executables_in_controlled_path(self):
        r=self.run_check('--detail'); self.assertEqual(r.returncode,1)
        text=self.report(r)
        self.assertIn('[필수 없음] ffmpeg 실행 파일',text)
        self.assertIn('[필수 없음] ffprobe 실행 파일',text)

    def test_reports_broken_executable_separately(self):
        f=self.executable('ffmpeg','exit 126\n')
        self.executable('ffprobe',"printf 'ffprobe version fixture\\n'\n")
        r=self.run_check();self.assertEqual(r.returncode,1)
        self.assertIn(f'[실행 불가] ffmpeg: {f}',self.report(r))

    def test_exact_missing_audio_and_video_encoders_not_container_generic(self):
        self.executable('ffprobe',"printf 'ffprobe version fixture\\n'\n")
        f=self.executable('ffmpeg',"""case "$1" in
          -version) printf 'ffmpeg version fixture\n';;
          -hide_banner) printf 'Encoders:\n V..... libx265 optional\n A..... pcm_s24le optional\n';;
          *) exit 3;;
        esac
        """)
        r=self.run_check();self.assertEqual(r.returncode,1)
        text=self.report(r)
        self.assertIn(f'[확인] ffmpeg: {f}',text)
        self.assertIn('[필수 인코더 없음] libx264',text)
        self.assertIn('[필수 인코더 없음] aac',text)

    def test_encoder_listing_is_not_reported_as_functional_smoke(self):
        self.executable('ffprobe',"printf 'ffprobe version fixture\\n'\n")
        self.executable('ffmpeg',"""case "$1" in
          -version) printf 'ffmpeg version fixture\n';;
          -hide_banner) printf 'Encoders:\n V..... libx264\n A..... aac\n';;
          *) exit 3;;
        esac
        """)
        quick=self.run_check();self.assertEqual(quick.returncode,0,self.report(quick))
        detail=self.run_check('--detail');self.assertEqual(detail.returncode,1)
        self.assertIn('[실행 불가] 32×32 H.264/AAC MP4',self.report(detail))


if __name__=='__main__':
    unittest.main()
