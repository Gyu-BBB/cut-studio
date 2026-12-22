import json
import stat
import tempfile
import unittest
import zipfile
from pathlib import Path
import project_package as package

class PackageValidation(unittest.TestCase):
    def test_exact_native_profile(self):
        manifest={'kind':'cut-studio-project-package','version':1,
                  'project':{'assets':[{'id':'asset-1'}]},
                  'media':[{'id':'asset-1','name':'source.png','file':'media/000.png'}]}
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/'sample.zip'
            for case in ('valid','missing','missing-extra','extra','link','compressed','comment','duplicate-fields'):
                with self.subTest(case=case):
                    with zipfile.ZipFile(path,'w',compression=zipfile.ZIP_DEFLATED if case=='compressed' else zipfile.ZIP_STORED) as z:
                        data=json.dumps(manifest)
                        if case=='duplicate-fields':data=data.replace('"version": 1','"version": 9, "version": 1')
                        z.writestr('manifest.json',data)
                        if case in ('extra','missing-extra'):z.writestr('undeclared.txt','test')
                        if case=='comment':z.comment=b'not in this format'
                        info=zipfile.ZipInfo('media/000.png')
                        if case=='link':info.create_system=3;info.external_attr=stat.S_IFLNK<<16
                        if not case.startswith('missing'):z.writestr(info,b'synthetic')
                    if case=='valid':
                        package._check_directory(path)
                        with zipfile.ZipFile(path) as z:self.assertEqual(package._check(z,{'.png'}),manifest)
                    elif case=='missing':
                        package._check_directory(path)
                        with self.assertRaises(ValueError) as raised, zipfile.ZipFile(path) as z:
                            package._check(z,{'.png'})
                        self.assertEqual(str(raised.exception),package.MISSING_MEDIA)
                    else:
                        with self.assertRaises(ValueError) as raised:
                            package._check_directory(path)
                            with zipfile.ZipFile(path) as z:package._check(z,{'.png'})
                        self.assertEqual(str(raised.exception),package.BAD)

    def test_v3_binds_one_hdr10_member_to_declared_mp4(self):
        asset='sdrcopy'
        good={'kind':'cut-studio-project-package','version':3,
              'project':{'assets':[{'id':asset}]},
              'media':[{'id':asset,'name':'copy.mp4','file':'media/000.mp4'}],
              'hdr10Source':{'file':'source/original-hdr10.mp4','assetId':asset,'sha256':'0'*64}}
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/'native.zip'
            for version,id_,member in [(3,asset,True),(3,'not-declared',True),(3,asset,False),(1,asset,True)]:
                row={'file':good['hdr10Source']['file'],'assetId':id_,'sha256':'0'*64}
                manifest={**good,'version':version,'hdr10Source':row}
                with zipfile.ZipFile(path,'w') as z:
                    z.writestr('manifest.json',json.dumps(manifest))
                    z.writestr('media/000.mp4',b'synthetic')
                    if member:z.writestr(row['file'],b'other synthetic payload')
                with zipfile.ZipFile(path) as z:
                    if version==3 and id_==asset and member:
                        self.assertEqual(package._check(z,{'.mp4'}),manifest)
                    else:
                        with self.assertRaises((ValueError,KeyError)):package._check(z,{'.mp4'})
