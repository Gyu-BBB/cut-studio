"""Pure synthetic objects only; no successful or failed fixture root reads."""
import copy
import hashlib
import json
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

from qa import fcpxml_origin_adopted_data_contract as c
from qa import fcpxml_origin_media_contract as m
def fixture(video):
    name=m.NAMES[0 if video else 1]
    s=dict(index=0,start_pts=0,start_time='0.000000')
    f=dict(filename=str(c.ROOT/name),nb_streams=1,start_time='0.000000')
    if video:
        s.update(codec_type='video',codec_name='h264',width=1280,height=720,r_frame_rate='25/1',
            avg_frame_rate='25/1',time_base='1/25000',duration_ts=100000,nb_frames='100',
            pix_fmt='yuv420p',field_order='progressive',sample_aspect_ratio='1:1',
            color_space='bt709',color_transfer='bt709',color_primaries='bt709')
        f.update(format_name='mov,mp4,m4a,3gp,3g2,mj2',duration='4.000000')
        rows=[dict(media_type='video',stream_index=0,width=1280,height=720,pix_fmt='yuv420p',
                   pts=i*1000,best_effort_timestamp=i*1000,duration=1000) for i in range(100)]
        return name,dict(streams=[s],format=f,frames=rows)
    s.update(codec_type='audio',codec_name='pcm_s16le',sample_rate='48000',channels=2,
         sample_fmt='s16',bits_per_sample=16,time_base='1/48000',duration_ts=48000)
    f.update(format_name='wav',duration='1.000000')
    return name,dict(streams=[s],format=f,packets=[dict(codec_type='audio',stream_index=0,
                 pts=0,dts=0,duration=48000,size='192000')])


def sha(x):return hashlib.sha256(x).hexdigest()
def js(x):return json.dumps(x,sort_keys=True,separators=(',',':')).encode()


class AdoptedContract(unittest.TestCase):
    def setUp(self):
        # Deliberately non-real bytes: this tests the contract algorithm, never
        # the published fixed actual pin or a real media source.
        self.xml=(Path(__file__).parent/'fixtures'/'fcpxml-ndf-origin-proof.fcpxml').read_bytes()
        self.assertEqual(sha(self.xml),c.XML_SHA)
        self.sources={m.NAMES[0]:b'synthetic non-media test sentinel'}
        pcm=struct.pack('<hh',4096,-4096)*48000
        fmt=struct.pack('<HHIIHH',1,2,48000,192000,4,16)
        riff=b'WAVEfmt '+struct.pack('<I',len(fmt))+fmt+b'data'+struct.pack('<I',len(pcm))+pcm
        self.sources[m.NAMES[1]]=b'RIFF'+struct.pack('<I',len(riff))+riff
        self.probes={n:js(d) for n,d in (fixture(True),fixture(False))}
        self.pins=dict(SOURCE_SHA={n:sha(v) for n,v in self.sources.items()},
                       PROBE_SHA={n:sha(v) for n,v in self.probes.items()})
        self.doc={'format':m.FORMAT,'runtimePlanSha256':m.PLAN,'runtimeReceiptSha256':m.RUNTIME,
                  'ffprobeSha256':c.FFPROBE_SHA,'sources':{}}
        for n in m.NAMES:
            self.doc['sources'][n]=dict(c.prepare.normalize_probe(n,self.probes[n]),
                                      sourceSha256=self.pins['SOURCE_SHA'][n],probeSha256=self.pins['PROBE_SHA'][n])
        self.receipt=js(self.doc);self.pins['RECEIPT_SHA']=sha(self.receipt)

    def adopt(self,receipt=None,sources=None,probes=None,xml=None,**override):
        with patch.multiple(c,**(self.pins|override)):
            return c.adopt(self.receipt if receipt is None else receipt,
                           self.sources if sources is None else sources,
                           self.probes if probes is None else probes,self.xml if xml is None else xml)

    def test_public_fixed_pins_reject_mock_inputs(self):
        with self.assertRaises(ValueError):c.adopt(self.receipt,self.sources,self.probes,self.xml)
        self.assertEqual(c.RECEIPT_SHA,'e546bbf0f06ae3f5c8b80d4301900f67ece2b68574b9bbf590647ef6c0e6e44a')

    def test_each_changed_byte_or_inventory_refused(self):
        for n in m.NAMES:
            with self.subTest(source=n),self.assertRaises(ValueError):
                self.adopt(sources=self.sources|{n:self.sources[n]+b'0'})
            with self.subTest(probe=n),self.assertRaises(ValueError):
                self.adopt(probes=self.probes|{n:self.probes[n]+b' '})
        for kw in ({'sources':{}},{'probes':self.probes|{'other':b'x'}},
                   {'receipt':self.receipt+b' '},{'xml':self.xml+b' '}):
            with self.subTest(kind=next(iter(kw))),self.assertRaises(ValueError):self.adopt(**kw)

    def test_rehashed_raw_probe_still_must_match_normalization(self):
        n=m.NAMES[0]
        doc=json.loads(self.probes[n]);doc['frames'][17]['pts']=999
        altered=js(doc);probes=self.probes|{n:altered}
        pins=self.pins['PROBE_SHA']|{n:sha(altered)}
        receipt=copy.deepcopy(self.doc);receipt['sources'][n]['probeSha256']=pins[n]
        raw=js(receipt)
        with self.assertRaises(ValueError):
            self.adopt(probes=probes,receipt=raw,PROBE_SHA=pins,RECEIPT_SHA=sha(raw))

    def test_exact_raw_pcm_must_match_even_with_new_mock_pins(self):
        n=m.NAMES[1];changed=self.sources[n][:-1]+b'\0'
        pins=self.pins['SOURCE_SHA']|{n:sha(changed)}
        receipt=copy.deepcopy(self.doc);receipt['sources'][n]['sourceSha256']=pins[n]
        raw=js(receipt)
        with self.assertRaises(ValueError):
            self.adopt(sources=self.sources|{n:changed},receipt=raw,SOURCE_SHA=pins,RECEIPT_SHA=sha(raw))

    def test_native_roundtrip_data_only_and_no_os_proof_claim(self):
        before=copy.deepcopy((self.sources,self.probes))
        with patch.multiple(c,**self.pins):
            result=c.roundtrip(self.receipt,self.sources,self.probes,self.xml)
        self.assertEqual((result['ndfStartFrame'],result['pictureCuts'],result['wavCuts']),(90000,2,1))
        self.assertTrue(result['nativeDataExportReimportExact'])
        self.assertEqual(result['unrepresentedBindingRefusalsBeforeMedia'],6)
        for key in ('liveProbeVerified','actualRegistrationVerified','diskSaveReopenVerified','nativeHttpVerified',
                    'browserVerified','rendererVerified','mcpVerified','externalHostVerified','osContainmentVerified'):
            self.assertIs(result[key],False)
        self.assertEqual((self.sources,self.probes),before)
        self.assertNotIn(str(c.ROOT),json.dumps(result))


if __name__=='__main__':unittest.main()
