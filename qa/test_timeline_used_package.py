"""Prepared pure graph, archive, digest and refusal tests (no actual media)."""
import copy,json,tempfile,unittest,zipfile
from pathlib import Path
import timeline_used_package as p
import project_package as native

def graph():
    return {'version':1,'id':'p','name':'Fixed','width':1280,'height':720,'fps':25,
        'tracks':[{'id':'v','name':'visual','type':'visual'},{'id':'a','name':'audio','type':'audio'}],
        'assets':[{'id':x} for x in ('video','still','unused')],
        'clips':[{'id':'v1','trackId':'v','kind':'video','assetId':'video','start':0,'sourceIn':0,'duration':1,'audioDetached':True,'avPeerId':'a1'},
                 {'id':'a1','trackId':'a','kind':'audio','assetId':'video','start':0,'sourceIn':0,'duration':1,'audioFromVideo':True,'avOriginId':'v1','avPeerId':'v1'},
                 {'id':'i1','trackId':'v','kind':'image','assetId':'still','start':1,'sourceIn':0,'duration':1},
                 {'id':'t1','trackId':'v','kind':'text','start':2,'sourceIn':0,'duration':1,'text':'Fixed title'}]}

def validate(raw,*,isolated_assets):
    out=copy.deepcopy(raw)
    out['assets']=[isolated_assets[a['id']][0] for a in raw['assets']]
    return out

class Used(unittest.TestCase):
    def test_graph_and_loss_refusal(self):
        raw=graph();self.assertEqual(p.graph(raw),(['video','still','unused'],{'video','still'}))
        for key,val in [('linkedSource',{'originalId':'unused'}),('maskSourceSpan',{'assetId':'unused'}),('multicamGroup',{'angles':[{'assetId':'unused'}]}),('regionDocument',{'originalId':'unused'}),('futureRef','unused')]:
            bad=copy.deepcopy(raw);bad['clips'][0][key]=val
            with self.assertRaises(ValueError):p.graph(bad)
        for k,v in [('mediaBin',{'assignments':{'unused':'folder'}}),('projectNotes',[]),('groups',[]),('aafReferenceBinding',{})]:
            with self.assertRaises(ValueError):p.graph({**raw,k:v})
        bad=copy.deepcopy(raw);bad['assets'].append({'id':'video'})
        with self.assertRaises(ValueError):p.graph(bad)

    def test_zip_inventory_and_revision(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td).resolve();media=root/'media';media.mkdir(mode=0o700)
            for aid,ext,kind,data in [('video','.mp4','video',b'fictional-video'),('still','.png','image',b'fictional-still'),('unused','.wav','audio',b'fictional-unused')]:
                a={'id':aid,'name':aid,'type':kind,'url':'/media/'+aid,'filename':aid+ext,'width':1280,'height':720,'duration':5,'hasAudio':kind!='image'}
                (media/(aid+'.json')).write_text(json.dumps(a));(media/(aid+ext)).write_bytes(data)
            raw=graph();before={x.name:x.read_bytes() for x in media.iterdir()}
            dependency=lambda _:None
            summary=p.preview(raw,media,validate,dependency)
            self.assertEqual((summary['included'],summary['omitted'],summary['includedBytes']),(2,1,30))
            output=root/'used.zip'
            request={'project':raw,'revision':summary['revision'],'approved':True}
            p.export(output,request,media,validate,dependency)
            with zipfile.ZipFile(output) as z:
                self.assertEqual(z.namelist(),['manifest.json','media/000.mp4','media/001.png'])
                doc=native._check(z,p.EXT)
                self.assertEqual(doc['project']['clips'],raw['clips'])
                self.assertEqual(doc['project']['assets'],[{'id':'video'},{'id':'still'}])
                self.assertEqual(z.read('media/000.mp4'),before['video.mp4'])
                self.assertEqual(z.read('media/001.png'),before['still.png'])
            self.assertEqual(before,{x.name:x.read_bytes() for x in media.iterdir()})
            for bad in ({**request,'approved':False},{**request,'revision':'0'*64},{**request,'project':{**raw,'name':'changed'}}):
                path=root/'refused.zip'
                with self.assertRaises(ValueError):p.export(path,bad,media,validate,dependency)
                self.assertFalse(path.exists())
            (media/'video.mp4').write_bytes(b'changed')
            with self.assertRaises(ValueError):p.export(root/'stale.zip',request,media,validate,dependency)
            self.assertFalse((root/'stale.zip').exists())
if __name__=='__main__':unittest.main()
