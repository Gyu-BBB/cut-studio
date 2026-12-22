"""Mac Finder launcher integration against fresh local ports and fixture-only HOME."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import queue
import shutil
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.request

import parallel_launcher

ROOT=Path(__file__).resolve().parents[1]
LAUNCH=ROOT/'컷 스튜디오 열기.command'
VERSION=(ROOT/'VERSION').read_text().strip()


def socket_slot():
    sock=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
    sock.bind(('127.0.0.1',0))
    return sock


class ParallelLauncherTest(unittest.TestCase):
    def setUp(self):
        if sys.platform!='darwin':
            self.skipTest('macOS Finder launcher')
        scratch=tempfile.TemporaryDirectory(prefix='cut-parallel-qa-')
        self.addCleanup(scratch.cleanup)
        self.working=Path(scratch.name)
        self.home=self.working/'home';self.home.mkdir()
        self.unrelated=self.working/'unrelated';self.unrelated.mkdir()
        self.sentinel=self.unrelated/'sentinel.txt';self.sentinel.write_text('ordinary store must not be used')
        self.env={**os.environ,'HOME':str(self.home),'TMPDIR':str(self.unrelated),
                  'CUT_STUDIO_DATA':str(self.unrelated),'PYTHONDONTWRITEBYTECODE':'1'}
        self.http=urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def get(self,port,route):
        with self.http.open(f'http://127.0.0.1:{port}/{route}',timeout=3) as response:
            return json.load(response)

    @contextmanager
    def launch(self,port):
        proc=subprocess.Popen([str(LAUNCH),'--parallel-test',str(port)],cwd=self.working,env=self.env,
                              stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                              text=True,start_new_session=True)
        messages=queue.Queue()
        def collect():
            for line in proc.stdout:
                messages.put(line)
            messages.put(None)
        thread=threading.Thread(target=collect,daemon=True);thread.start()
        data=None;seen=[]
        try:
            for _ in range(20):
                line=messages.get(timeout=10)
                if line is None:break
                seen.append(line)
                if line.startswith('테스트 워크스페이스: '):
                    data=Path(line.split(': ',1)[1].strip())
                    self.assertEqual(data.parent,Path('/tmp').resolve())
                    self.assertTrue(data.name.startswith('cut-studio-parallel-'))
                if line.startswith('컷 스튜디오 격리 테스트 준비 완료: '):
                    self.assertIn(f'http://127.0.0.1:{port}/',line)
                    break
            else:
                self.fail('unexpected launcher output: '+repr(seen))
            self.assertTrue(data,'no isolated launcher workspace: '+repr(seen))
            self.assertIsNone(proc.poll(),repr(seen))
            self.assertEqual(stat.S_IMODE(data.stat().st_mode),0o700)
            self.assertEqual(set(p.name for p in data.iterdir()),{'exports','media','projects','tmp'})
            self.assertEqual(self.get(port,'api/health')['version'],VERSION)
            self.assertEqual(self.get(port,'api/projects')['projects'],[])
            yield data,proc
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                self.assertEqual(proc.wait(timeout=5),0)
            self.assertTrue(data.is_dir(),'successful test data must survive shutdown')
        finally:
            if proc.poll() is None:
                proc.kill();proc.wait(timeout=5)
            thread.join(timeout=5)
            proc.stdout.close()
            if data and data.parent==Path('/tmp').resolve() and data.name.startswith('cut-studio-parallel-'):
                shutil.rmtree(data)

    def test_real_launcher_two_ports_two_fresh_stores_no_ordinary_store_or_migration(self):
        with socket_slot() as a,socket_slot() as b:
            first,second=a.getsockname()[1],b.getsockname()[1]
        with self.launch(first) as (one,left),self.launch(second) as (two,right):
            self.assertNotEqual(one,two)
            body={'version':1,'id':'parallel-qa','name':'Parallel-only scratch',
                  'width':1280,'height':720,'fps':30,'tracks':[{'id':'v','type':'visual','name':'Video'}],
                  'clips':[],'assets':[]}
            req=urllib.request.Request(f'http://127.0.0.1:{first}/api/save',json.dumps(body).encode(),
                                       {'Content-Type':'application/json','X-Cut-Studio':'local'},method='POST')
            with self.http.open(req,timeout=3) as response:self.assertEqual(response.status,200)
            self.assertTrue((one/'projects'/'parallel-qa.cutstudio.json').is_file())
            self.assertEqual(self.get(second,'api/projects')['projects'],[])
            self.assertEqual(list(self.unrelated.iterdir()),[self.sentinel])
            self.assertEqual(self.sentinel.read_text(),'ordinary store must not be used')
            self.assertIsNone(left.poll());self.assertIsNone(right.poll())
        self.assertEqual(list(self.home.iterdir()),[])

    def test_occupied_port_refused_without_contacting_or_stopping_listener(self):
        with socket_slot() as owned:
            owned.listen()
            port=owned.getsockname()[1]
            r=subprocess.run([str(LAUNCH),'--parallel-test',str(port)],cwd=self.working,env=self.env,
                             capture_output=True,text=True,timeout=15)
            self.assertEqual(r.returncode,1,r.stdout+r.stderr)
            self.assertIn(f'127.0.0.1:{port}',r.stderr)
            self.assertIn('포트 사용 중',r.stderr)
            self.assertNotIn('준비 완료',r.stdout)
            owned.settimeout(.2)
            with self.assertRaises(TimeoutError):owned.accept()
            # The same listener still accepts connections; no migration/stop.
            with socket.create_connection(('127.0.0.1',port),timeout=1) as client:
                connection,_=owned.accept()
                with connection:
                    client.sendall(b'unchanged')
                    self.assertEqual(connection.recv(9),b'unchanged')

    def test_invalid_and_normal_port_rejected_before_any_launch(self):
        for raw in ([],['8768'],['08768'],['1023'],['65536'],['0'],['127.0.0.1:9100'],['9000','--extra']):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                parallel_launcher.parse_port(raw)
        r=subprocess.run([str(LAUNCH),'--parallel-test','8768'],cwd=self.working,env=self.env,
                         capture_output=True,text=True,timeout=5)
        self.assertEqual(r.returncode,2)
        self.assertIn('8768 제외',r.stderr)


if __name__=='__main__':
    unittest.main()
