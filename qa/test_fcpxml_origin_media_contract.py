"""Pure receipt-shape tests; hashes are synthetic test values only."""
import copy
import hashlib
import json
import unittest

from qa import fcpxml_origin_media_contract as c

class FixedReceipt(unittest.TestCase):
    def setUp(self):
        self.tool='1'*64
        self.sources=dict(zip(c.NAMES,('2'*64,'3'*64)))
        self.probes=dict(zip(c.NAMES,('4'*64,'5'*64)))
        self.data=dict(format=c.FORMAT,runtimePlanSha256=c.PLAN,runtimeReceiptSha256=c.RUNTIME,
                       ffprobeSha256=self.tool,sources={})
        self.data['sources'][c.NAMES[0]]=dict(sourceSha256=self.sources[c.NAMES[0]],
             probeSha256=self.probes[c.NAMES[0]],stream=copy.deepcopy(c.VIDEO),
             spans=[[i*1000,1000] for i in range(100)])
        self.data['sources'][c.NAMES[1]]=dict(sourceSha256=self.sources[c.NAMES[1]],
             probeSha256=self.probes[c.NAMES[1]],stream=copy.deepcopy(c.AUDIO),
             spans=[[0,24000,96000],[24000,24000,96000]])
    def verify(self,data=None,**overrides):
        body=json.dumps(self.data if data is None else data).encode()
        pins=dict(approved_receipt_sha=hashlib.sha256(body).hexdigest(),approved_tool_sha=self.tool,
                  approved_source_sha=self.sources,approved_probe_sha=self.probes)
        return c.receipt(body,**(pins|overrides))
    def test_exact_scope_no_execution_claim(self):
        self.assertEqual(self.verify(),dict(contractValid=True,videoFrames=100,audioSamples=48000,
                  actualSourceVerified=False,actualProbeVerified=False,nativeHttpVerified=False))
    def test_independent_pins_required(self):
        for key,val in [('approved_receipt_sha','a'*64),('approved_tool_sha','b'*64),
                        ('approved_source_sha',{}),('approved_probe_sha',self.sources)]:
            with self.subTest(key=key),self.assertRaises(ValueError):self.verify(**{key:val})
    def test_wrong_geometry_stream_or_extra_source_refused(self):
        def mutate(row,index,value):
            row['sources'][c.NAMES[index]]['stream'].update(value)
        for index,fields in ((0,{'frames':99}),(0,{'fps':True}),(0,{'fps':30}),(0,{'rotation':90}),
                             (1,{'channels':1}),(1,{'codec':'pcm_s24le'}),(1,{'durationTicks':47999})):
            row=copy.deepcopy(self.data);mutate(row,index,fields)
            with self.subTest(fields=fields),self.assertRaises(ValueError):self.verify(row)
        row=copy.deepcopy(self.data);row['sources']['other.mp4']=row['sources'][c.NAMES[0]]
        with self.assertRaises(ValueError):self.verify(row)
    def test_wrong_packet_coverage_refused(self):
        for i,spans in [(0,[[j*1000,1000] for j in range(99)]),
                        (0,[[True,1000]]+[[j*1000,1000] for j in range(1,100)]),
                        (1,[[0,24000,96000],[24001,23999,95996]]),
                        (1,[[0,48000,192001]]),(1,[[0,47999,191996]])]:
            doc=copy.deepcopy(self.data);doc['sources'][c.NAMES[i]]['spans']=spans
            with self.subTest(i=i),self.assertRaises(ValueError):self.verify(doc)
