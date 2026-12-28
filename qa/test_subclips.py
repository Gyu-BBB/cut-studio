import copy,unittest
import subclips as s

class SubclipQA(unittest.TestCase):
    def fixture(self,fps=24):
        aid='a'*32
        b={'assetId':aid,'fps':fps,'sourceFrames':fps*4,'sourceSha256':'b'*64,'metadataSha256':'c'*64}
        a={'id':aid,'type':'video'}
        rows=[{**b,'id':'sub1','name':'첫 장면','inFrame':1,'outFrame':fps},
              {**b,'id':'sub2','name':'Scene two','inFrame':fps,'outFrame':fps*3}]
        return b,a,rows
    def test_ranges(self):
        for fps in s.RATES:
            b,a,rows=self.fixture(fps);before=copy.deepcopy(rows)
            normalized=s.normalize(rows,[a],fps)
            self.assertEqual(normalized,before)
            self.assertEqual(s.insertion(normalized[0],b,fps),{'assetId':a['id'],'inFrame':1,'frameCount':fps-1})
            self.assertEqual(s.insertion(normalized[1],b,fps),{'assetId':a['id'],'inFrame':fps,'frameCount':fps*2})
            self.assertEqual(rows,before)
    def test_refuse_stale(self):
        b,a,rows=self.fixture()
        for patch in ({'sourceSha256':'d'*64},{'metadataSha256':'d'*64},{'sourceFrames':23},{'fps':25},{'assetId':'d'*32}):
            with self.assertRaises(ValueError):s.insertion(rows[0],{**b,**patch},24)
        for patch in ({'inFrame':-1},{'outFrame':0},{'outFrame':97},{'outFrame':True},{'fps':25},{'name':' x'},{'unexpected':1}):
            with self.assertRaises(ValueError):s.normalize([{**rows[0],**patch}],[a],24)
        with self.assertRaises(ValueError):s.normalize(rows,[],24)
        with self.assertRaises(ValueError):s.normalize([rows[0],{**rows[1],'name':rows[0]['name']}],[a],24)
        with self.assertRaises(ValueError):s.normalize([rows[0],rows[0]],[a],24)
    def test_native_scope(self):
        p={'version':3,'fps':24,'tracks':[],'clips':[],'subclips':[]}
        s.raw_scope(p)
        for issue in ({'version':1},{'clipGroups':[]},{'schema':'nested'},{'trackAdjustment':{}},{'fps':24.0},{'tracks':[{'role':'caption'}]},{'clips':[{'linkedSource':{}}]}):
            with self.assertRaises(ValueError):s.raw_scope({**p,**issue})
        self.assertNotEqual(s.revision(p),s.revision({**p,'subclips':[1]}))
