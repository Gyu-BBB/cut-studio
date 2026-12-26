import json, tempfile, time, unittest
from pathlib import Path
from unittest.mock import patch
import core as c
import proof as p
import mot9

class Proof(unittest.TestCase):
    def test_frozen(self):
        raw=(p.HERE/'manifest.json').read_bytes();d=c.parse_manifest(raw)
        self.assertEqual(tuple(d),c.CASES);self.assertEqual(tuple(x for group in p.GROUPS for x in group),c.CASES)
        self.assertEqual(sum(len(rows) for _,rows in d.values()),140)
        self.assertEqual(sum(r['size'] for _,rows in d.values() for _,r in rows),138953609)
        with self.assertRaises(ValueError):c.parse_manifest(raw[:-1]+b' ')
    def test_transport(self):
        d=c.parse_manifest((p.HERE/'manifest.json').read_bytes());_,rows=d[c.CASES[0]];j=rows[0][1];label=rows[12][1]
        self.assertEqual(c.endpoint('https://us.aws.cdn.hf.co/file?private=x',row=j)[0],'us.aws.cdn.hf.co')
        for u in ['https://us.aws.cdn.hf.co.evil.test/a','http://us.aws.cdn.hf.co/a','https://user@us.aws.cdn.hf.co/a','https://us.aws.cdn.hf.co:443/a']:
            with self.assertRaises(ValueError):c.endpoint(u,row=j)
        prefix='/api/resolve-cache/datasets/gorilla-watch/Gorilla-SPAC-MoT/'+c.REV+'/'
        self.assertEqual(c.endpoint(prefix+label['path']+'?secret=x',row=label)[0],'huggingface.co')
        with self.assertRaises(ValueError):c.endpoint(prefix+'other?secret=x',row=label)
        raw=b'abc';row={'path':label['path'],'size':3,'gitBlob':p.blob(raw)}
        class Response:
            status=200
            def getheader(self,k,d=None):return '3' if k=='Content-Length' else d
            def read1(self,n):return raw
            def read(self,n):return b''
        class Connection:
            def __init__(self,h,**kwargs):self.host=h
            def request(self,*args,**kwargs):pass
            def getresponse(self):return Response()
            def close(self):pass
        self.assertEqual(p.get(row,time.monotonic()+10,Connection),raw)
        with self.assertRaises(ValueError):p.get({**row,'gitBlob':'0'*40},time.monotonic()+10,Connection)
        with self.assertRaises(ValueError):p.get(row,time.monotonic()-1,Connection)
    def test_seed_and_score(self):
        rows=mot9.parse_mot9(b'1,7,100,100,120,120,1,1,1\n1,2,100,100,120,120,1,1,1\n5,2,100,100,120,120,1,1,1\n',47)
        seed=c.first_seed(rows);self.assertEqual(seed.track_id,2)
        self.assertAlmostEqual(c.box(seed,'zeroBased')[0]-c.box(seed,'oneBased')[0],1/6)
        refs={o:c.sample_refs(rows,2,o) for o in c.ORIGINS};self.assertEqual(len(refs['zeroBased'][1]),10)
        scores={o:c.score({'status':'refused','reason':'weakSeed','failedSample':0},c.box(seed,o),*refs[o]) for o in c.ORIGINS}
        self.assertEqual(c.conservative(scores)['unionMissFrames'],[1,5]);self.assertIsNone(c.conservative(scores)['minimumMedianIoU'])
    def test_receipt_and_no_follow(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);case='fixed';q=root/case;q.mkdir(mode=0o700)
            rows=tuple((f'f{i}',{'size':3,'gitBlob':p.blob(b'abc')}) for i in range(14))
            files=[]
            for name,r in rows:p.write(q/name,b'abc');files.append({'name':name,'size':3,'sha256':c.sha(b'abc'),'gitBlob':r['gitBlob']})
            p.write(q/'receipt.json',json.dumps({'case':case,'manifest':c.MANIFEST_SHA,'revision':c.REV,'length':47,'files':files}).encode())
            self.assertEqual(len(p.case_receipt(q,case,rows,47)[0]),14)
            (q/'f0').unlink();(q/'f0').symlink_to(q/'f1')
            with self.assertRaises(OSError):p.case_receipt(q,case,rows,47)
    def test_jpeg_envelope_and_mock_decoder(self):
        # Marker-only synthetic bytes, never decoded by Pillow.
        sof=b'\xff\xc0\x00\x0b\x08\x04\x38\x07\x80\x01\x01\x11\x00'
        sos=b'\xff\xda\x00\x08\x01\x01\x00\x00\x3f\x00'
        b=b'\xff\xd8'+sof+sos+b'\x00\xff\xd9';self.assertEqual(c.jpeg_geometry(b),(1920,1080))
        for bad in [b+b'x',b'\xff\xd8\xff\xe1\x00\x04xx'+b[2:],b[:-2]]:
            with self.assertRaises(ValueError):c.jpeg_geometry(bad)
        class Fake:
            format='JPEG';size=(1920,1080);mode='RGB';n_frames=1
            def __enter__(self):return self
            def __exit__(self,*a):pass
            def load(self):pass
            def convert(self,mode):return self
            def resize(self,*args,**kwargs):return self
            def tobytes(self):return bytes(13824)
        class Image:
            class Resampling:BOX=1
            @staticmethod
            def open(*a,**k):return Fake()
        data={f'{n:06d}.jpg':b for n in c.FRAMES};raw,pins=p.decode(data,Image);self.assertEqual(len(raw),165888);self.assertEqual(len(pins),12)
        Fake.size=(1,1)
        with self.assertRaises(ValueError):p.decode(data,Image)
    def test_group_refusal(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);d=c.parse_manifest((p.HERE/'manifest.json').read_bytes())
            with patch.object(p,'get',side_effect=ValueError):p.ingest(root,p.GROUPS[0],d)
            data=json.loads((root/'admission.json').read_bytes());self.assertEqual([r['case'] for r in data],list(p.GROUPS[0]));self.assertEqual({r['status'] for r in data},{'admissionRefused'})
if __name__=='__main__':unittest.main()
