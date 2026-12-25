"""Pure construction tests only. Never calls main/observe or actual Handler."""
import io
import json
from pathlib import Path
import unittest
import wave

from qa import audio_copy_interchange_data_witness as w

class DataWitness(unittest.TestCase):
    def test_silent_pcm_and_mock_registration(self):
        for bits in (16,24):
            raw=w.silent(bits)
            with wave.open(io.BytesIO(raw),'rb') as f:
                self.assertEqual((f.getnchannels(),f.getsampwidth(),f.getframerate(),f.getnframes()),(2,bits//8,48000,24000))
                self.assertEqual(f.readframes(24000),bytes(24000*2*(bits//8)))
        for i,key in enumerate(w.SPEC):
            record=w.registration('derived'+str(i),24,key)
            self.assertEqual(record[key]['sourceId'],'source')
            self.assertEqual(record['filename'],record['id']+'.wav')
            self.assertNotIn(key,w.registration('source',16))
            p=w.draft('fixture',['source',record['id']],record['id'])
            self.assertEqual(p['assets'],[{'id':'source'},{'id':record['id']}])
            self.assertEqual(p['clips'][0]['assetId'],record['id'])
        self.assertEqual(w.EXPECTED['missingDerivedRefused'],4)
        self.assertFalse(w.EXPECTED['workerExecuted'])
    def test_audit_no_socket_or_process_and_no_unowned_open(self):
        root=Path('/private/tmp/never-create-audio-witness')
        source=Path('/private/tmp/never-create-source')
        prefix=Path('/private/tmp/never-create-python')
        audit,denied=w.audit_policy(root,source,prefix)
        audit('open',(str(root/'fixture.wav'),'wb',2))
        audit('open',(str(source/'server.py'),'rb',0))
        for event,args in [('socket.__new__',()),('subprocess.Popen',()),('ctypes.dlopen',()),
                           ('open',('/private/tmp/never-open-external','rb',0)),
                           ('open',(str(source/'server.py'),'wb',2))]:
            with self.assertRaisesRegex(RuntimeError,w.ERROR):audit(event,args)
        self.assertEqual(len(denied),5)
    def test_adapter_refuses_unplanned_route_without_handler(self):
        with self.assertRaises(ValueError):w.call(None,'/api/render',{})
