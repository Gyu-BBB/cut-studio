from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import media_bin
import server


class MediaBinTests(unittest.TestCase):
    def test_folder_normalization_retains_only_current_assets(self):
        value={
            'folders':[{'id':'one','name':'Cafe\u0301  '},{'id':'dupe','name':'CAFÉ'},
              {'id':'all','name':'reserved'},{'id':'../path','name':'unsafe'},
              {'id':'two','name':'Footage'},{'id':'two','name':'Duplicate ID'}],
            'assignments':{'oneAsset':'one','twoAsset':'two','foreign':'two','stale':'missing','wrongType':['two']},
        }
        self.assertEqual(media_bin.normalize(value,['twoAsset','oneAsset','stale','wrongType']),{
            'folders':[{'id':'one','name':'Café'},{'id':'two','name':'Footage'}],
            'assignments':{'oneAsset':'one','twoAsset':'two'},
        })
        self.assertEqual(media_bin.normalize({},[]),{})
        self.assertEqual(media_bin.normalize({'folders':[{'id':'all','name':'invalid'}]},['x']),{})
        folder=[{'id':f'f{i}','name':str(i)} for i in range(100)]
        self.assertEqual(len(media_bin.normalize({'folders':folder},[])['folders']),40)

    def test_validate_recovery_and_relink_keep_bin_on_project_only(self):
        with tempfile.TemporaryDirectory() as dir:
            base=Path(dir); media=base/'media'; projects=base/'projects'; recovery=base/'recovery'
            for folder in (media,projects,recovery):folder.mkdir()
            with patch.multiple(server, MEDIA=media, PROJECTS=projects, RECOVERY=recovery):
                def stub(aid):
                    item={'id':aid,'name':aid+'.png','filename':aid+'.png','type':'image','url':'/media/'+aid,
                          'duration':5,'width':64,'height':32,'hasAudio':False}
                    server.write_json(media/(aid+'.json'),item)
                    (media/item['filename']).write_bytes(aid.encode())
                    return server.asset_public(item)
                old,new=stub('old'),stub('new')
                raw={'version':1,'id':'sample','name':'Sample','fps':30,'width':1280,'height':720,
                     'tracks':[{'id':'v1','name':'Video','type':'visual'}],
                     'assets':[old],'clips':[{'id':'used','trackId':'v1','assetId':'old','kind':'image','start':0,'duration':1}],
                     'mediaBin':{'folders':[{'id':'footage','name':'Camera'}],'assignments':{'old':'footage'}}}
                validated=server.validate(raw)
                self.assertEqual(validated['mediaBin'],raw['mediaBin'])
                self.assertNotIn('mediaBin',server.validate(dict(raw,mediaBin={})))
                draft=server.draft_save({'writer':'a'*32,'project':raw})
                self.assertEqual(server.load(server.draft_path(draft['id']))['project']['mediaBin'],raw['mediaBin'])
                server.write_json(projects/'sample.cutstudio.json',validated)
                (media/'old.png').unlink()  # Simulate missing media, in this synthetic test directory only.
                relinked=server.relink_copy({'id':'sample','mapping':{'old':'new'}})
                self.assertEqual(relinked['mediaBin']['assignments'],{'new':'footage'})
                self.assertEqual(relinked['clips'][0]['assetId'],'new')
                self.assertEqual(relinked['assets'],[new])
                self.assertEqual(server.load(projects/'sample.cutstudio.json'),validated)
                self.assertEqual((media/'new.png').read_bytes(),b'new')


if __name__=='__main__':unittest.main()
