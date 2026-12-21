import hashlib, json, pathlib, sys, tempfile, threading, unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import lut_library as shelf
import visual_presets

def cube(invert=False):
    rows=[]
    for b in range(2):
        for g in range(2):
            for r in range(2):
                rows.append(' '.join(str(1-v if invert else v) for v in (r,g,b)))
    return 'LUT_3D_SIZE 2\n'+'\n'.join(rows)+'\n'

class TestLutLibrary(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.data=pathlib.Path(self.tmp.name)
    def tearDown(self):self.tmp.cleanup()
    def post(self,action,**values):return shelf.handle(self.data,{'action':action,**values})
    def file(self,i):return self.data/'luts'/(i+'.cube')
    def catalog(self):return shelf.entries(self.data)['items']

    def test_dedupe_rename_and_category(self):
        a=self.post('upload',cube=cube(),name=' Film  Grade ',category='A')["item"]
        duplicate=self.post('upload',cube='TITLE "not a path"\n'+cube(),name='Another label',category='B')
        self.assertTrue(duplicate['duplicate']);self.assertEqual(duplicate['item'],a)
        b=self.post('upload',cube=cube(True),name='Film Grade',category='B')['item']
        self.assertEqual(b['name'],'Film Grade (2)')
        self.assertEqual([v['category'] for v in self.catalog()],['A','B'])
        self.assertEqual(self.post('rename',id=a['id'],name='Natural',category='Cinema')['item']['category'],'Cinema')
        self.assertEqual(self.post('resolve',id=a['id'])['item']['name'],'Natural')
        with self.assertRaisesRegex(ValueError,'같은 이름'):self.post('rename',id=b['id'],name='ｎａｔｕｒａｌ',category='B')
        self.assertEqual(len(list((self.data/'luts').glob('*.cube'))),2)

    def test_remove_project_recovery_and_preset_integrity(self):
        a=self.post('upload',cube=cube(),name='Warm',category='A')["item"]
        ident=a['id'];blob=self.file(ident).read_bytes()
        p={'clips':[{'kind':'image','lutId':ident,'lutName':'Warm'}]}
        paths=[self.data/'project.json',self.data/'recovery.json']
        for path in paths:path.write_text(json.dumps(p))
        prior=[path.read_bytes() for path in paths]
        self.assertEqual(self.post('remove',id=ident),{'removed':ident})
        self.assertEqual(self.catalog(),[])
        self.assertEqual(self.file(ident).read_bytes(),blob)
        self.assertEqual(prior,[path.read_bytes() for path in paths])
        self.assertEqual(shelf.read_profile(self.data,ident)[0],2)
        exported=visual_presets.export_preset({'name':'Saved grade','clip':p['clips'][0],'fps':30},self.data,lambda val:val or [])
        self.assertEqual(exported['lut']['name'],'Warm')
        applied=visual_presets.apply_preset(exported,self.data,lambda val:val or [])
        self.assertEqual(applied['lutId'],ident);self.assertEqual(self.catalog(),[])
        with self.assertRaisesRegex(ValueError,'라이브러리에 없어요'):self.post('resolve',id=ident)
        recovered=self.post('remember',id=ident,name='Reactivated',category='Studio')
        self.assertEqual(recovered['item']['id'],ident)
        self.assertEqual(self.catalog(),[recovered['item']])

    def test_legacy_bootstrap_and_no_rediscovery_after_remove(self):
        payload=('LUT_3D_SIZE 2\n'+'\n'.join(' '.join(f'{float(c):.8f}' for c in line.split()) for line in cube().splitlines()[1:])+'\n').encode()
        identity=hashlib.sha256(payload).hexdigest()
        p=self.file(identity);p.parent.mkdir();p.write_bytes(payload)
        self.assertEqual(self.catalog()[0]['name'],'LUT '+identity[:12])
        updated=self.post('upload',cube=cube(),name='Original display name')['item']
        self.assertEqual(updated['id'],identity);self.assertEqual(updated['name'],'Original display name')
        self.post('remove',id=identity);self.assertEqual(self.catalog(),[])
        self.assertTrue(p.exists())

    def test_boundaries_bad_data_labels_and_ids(self):
        for data in ('LUT_1D_SIZE 2\n0 0 0',cube().replace('0 0 0','NaN 0 0',1),'#'+('x'*shelf.MAX_CUBE)):
            with self.assertRaises(ValueError):self.post('upload',cube=data,name='Bad')
        self.assertEqual(self.catalog(),[])
        row=self.post('upload',cube=cube(),name='../../Film\u202e',category='Cam\x00')["item"]
        self.assertIn('Film',row['name']);self.assertNotIn('\u202e',row['name']);self.assertEqual(row['category'],'Cam')
        for suspicious in ('../catalog','file:///etc/passwd',[]):
            with self.assertRaises(ValueError):self.post('remember',id=suspicious,name='No')
        self.file(row['id']).write_bytes(b'corrupted')
        with self.assertRaisesRegex(ValueError,'손상됐어요'):self.post('resolve',id=row['id'])

    def test_symlinks_and_concurrency(self):
        p=self.data/'luts';outside=self.data/'outside'
        outside.mkdir();p.symlink_to(outside,target_is_directory=True)
        with self.assertRaisesRegex(ValueError,'위치'):self.post('upload',cube=cube(),name='Test')
        self.assertEqual(list(outside.iterdir()),[])
        p.unlink()
        ans=[]
        def create(n):ans.append(self.post('upload',cube=cube(),name=str(n)))
        threads=[threading.Thread(target=create,args=(n,)) for n in range(8)]
        for a in threads:a.start()
        for a in threads:a.join()
        self.assertEqual(len(ans),8);self.assertEqual(len({x['item']['id'] for x in ans}),1)
        self.assertEqual(sum(not x['duplicate'] for x in ans),1);self.assertEqual(len(self.catalog()),1)

if __name__=='__main__':unittest.main()
