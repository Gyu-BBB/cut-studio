"""Pure declared snapshot/export/import/plan checks; no plugin or host."""
import copy
import io
import json
import unittest
import audio_plugin_parameter_contract as c
import audio_plugin_parameter_snapshot as s

INV='1'*64
CID='A1B2C3D4A1B2C3D4A1B2C3D4A1B2C3D4'
OTHER='B1B2C3D4A1B2C3D4A1B2C3D4A1B2C3D4'


def declaration(count=3):
    rows=[{'id':i,'discreteSteps':3 if i==0 else 0,'defaultIndex':0,'readOnly':i==2,
           'automatable':i!=2} for i in range(count)]
    return {'schema':c.SCHEMA,'format':'vst3','addressScope':'global-only','inventorySHA256':INV,'parameters':rows}


def values(*nums):return [{'id':i,'valueIndex':v} for i,v in enumerate(nums)]


class Snapshot(unittest.TestCase):
    def fixture(self):
        d=declaration();return d,INV,c.prepare(d,INV)['declarationSHA256'],CID

    def test_exact_canonical_portable_bytes_and_input_immutability(self):
        bound=self.fixture();nums=values(1,125000,0);before=copy.deepcopy((bound,nums))
        raw=s.export_snapshot(*bound,list(reversed(nums)))
        self.assertEqual(raw,s.export_snapshot(*bound,nums));self.assertEqual((bound,nums),before)
        value=s.import_snapshot(raw,s.digest(raw),*bound)
        self.assertEqual(value['schema'],s.SCHEMA);self.assertEqual(value['processorClassId'],CID)
        self.assertEqual(value['provenance'],'operator-declared-only');self.assertEqual(value['values'],nums)
        reversed_d=copy.deepcopy(bound[0]);reversed_d['parameters'].reverse()
        self.assertEqual(raw,s.export_snapshot(reversed_d,*bound[1:],nums))
        for bad in (raw+b'\n',raw.replace(b'"operator-declared-only"',b'"host-discovered"'),
                    raw.replace(b'"values":',b'"extra":false,"values":'),
                    raw.replace(b'"values":',b'"values":[],"values":')):
            with self.assertRaises(ValueError):s.import_snapshot(bad,s.digest(bad),*bound)
        for pin in ('0'*64,'bad',None):
            with self.assertRaises(ValueError):s.import_snapshot(raw,pin,*bound)

    def test_class_inventory_and_declaration_binding_never_inferred(self):
        bound=self.fixture();nums=values(1,2,3);raw=s.export_snapshot(*bound,nums)
        for altered in ((bound[0],INV,bound[2],OTHER),(bound[0],INV,'2'*64,CID),
                        (bound[0],'2'*64,bound[2],CID)):
            with self.assertRaises(ValueError):s.import_snapshot(raw,s.digest(raw),*altered)
        for cid in ('0'*32,CID.lower(),CID[:-1],True,'some vendor name'):
            with self.assertRaises(ValueError):s.export_snapshot(*bound[:3],cid,nums)
        au=copy.deepcopy(bound[0]);au['format']='au'
        with self.assertRaises(ValueError):s.export_snapshot(au,INV,c.prepare(au,INV)['declarationSHA256'],CID,nums)

    def test_values_coverage_type_bounds_and_readonly(self):
        bound=self.fixture();base=values(1,2,3)
        for bad in (base[:-1],base+[{'id':3,'valueIndex':0}], [base[0],base[0],base[2]],
                    values(4,2,3),values(-1,2,3),values(1,1000001,3),values(True,2,3),values(1,2.0,3),
                    [dict(base[0],label='private'),*base[1:]]):
            with self.assertRaises(ValueError):s.export_snapshot(*bound,bad)
        old=s.export_snapshot(*bound,base);new=s.export_snapshot(*bound,values(1,2,4))
        with self.assertRaises(ValueError):s.transfer_plan(*bound,old,s.digest(old),new,s.digest(new))

    def test_exact_rational_transfer_and_noop_immutability(self):
        bound=self.fixture();old=s.export_snapshot(*bound,values(0,0,7));new=s.export_snapshot(*bound,values(1,125000,7));before=copy.deepcopy(bound)
        result=s.transfer_plan(*bound,old,s.digest(old),new,s.digest(new))
        self.assertEqual(result['changes'],[{'id':0,'valueIndex':1,'normalizedNumerator':1,'normalizedDenominator':3},
                                            {'id':1,'valueIndex':125000,'normalizedNumerator':1,'normalizedDenominator':8}])
        self.assertEqual(result['currentSnapshotSHA256'],s.digest(old));self.assertEqual(result['desiredSnapshotSHA256'],s.digest(new))
        self.assertEqual(result['processorClassId'],CID);self.assertEqual(bound,before)
        self.assertNotEqual(result['transferPlanSHA256'],s.transfer_plan(*bound,new,s.digest(new),old,s.digest(old))['transferPlanSHA256'])
        noop=s.transfer_plan(*bound,old,s.digest(old),old,s.digest(old));self.assertTrue(noop['noChanges']);self.assertEqual(noop['changes'],[])
        self.assertIsNone(noop['parameterPlanSHA256'])
        for flag in ('processorClassVerified','inventoryDigestRechecked','parameterDiscoveryVerified','actualStateVerified',
                     'hostSupported','automationSupported','workerExecuted','projectWritten','grantsApproval'):
            self.assertIs(result[flag],False)
        d=declaration(35);bound=(d,INV,c.prepare(d,INV)['declarationSHA256'],CID)
        a=s.export_snapshot(*bound,values(*([0]*35)));b=s.export_snapshot(*bound,values(*([1]*2+[0]+[1]*32)))
        with self.assertRaises(ValueError):s.transfer_plan(*bound,a,s.digest(a),b,s.digest(b))

    def test_cli_bytes_only_and_no_unapproved_read(self):
        bound=self.fixture();old=s.export_snapshot(*bound,values(0,0,0));new=s.export_snapshot(*bound,values(1,2,0))
        def invoke(args,body):
            out=io.BytesIO();err=io.StringIO();code=s.main(args,input_bytes=body,output_bytes=out,error=err)
            return code,out.getvalue(),err.getvalue()
        args=list(bound[1:]);approval='--approve-data-only-parameter-snapshot'
        code,raw,err=invoke(['export',*args,approval],io.BytesIO(c.canonical({'declaration':bound[0],'values':values(0,0,0)})))
        self.assertEqual((code,raw,err),(0,old,''))
        body=c.canonical({'declaration':bound[0],'current':old.decode(),'desired':new.decode()})
        code,raw,err=invoke(['compare',*args,s.digest(old),s.digest(new),approval],io.BytesIO(body))
        self.assertEqual(code,0);self.assertEqual(json.loads(raw)['desiredSnapshotSHA256'],s.digest(new))
        class NoRead:
            def read(self,*a):raise AssertionError('unapproved input read')
        self.assertEqual(invoke(['export',*args],NoRead()),(1,b'',s.ERROR+'\n'))
        self.assertEqual(invoke(['export','bad',*args[1:],approval],NoRead()),(1,b'',s.ERROR+'\n'))
        self.assertEqual(invoke(['export',*args,approval],io.BytesIO(b'x'*(s.CAP+1))),(1,b'',s.ERROR+'\n'))

if __name__=='__main__':unittest.main()
