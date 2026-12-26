"""Prepared pure graph, archive, digest and refusal tests (no actual media)."""
import copy,hashlib,json,tempfile,time,unittest,zipfile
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

    def test_special_and_malformed_metadata_refuse(self):
        for field in ('reverseSource','reverseAudioSamples','rgbVideoSource','aafPcmSource','aafMonoSource','aafStereoPcmSource','appleEqPcmSource','nativeWebmClock','nativeWebmAudioClock','nativeWavSamples','nativeAacSamples','originalClockPreview','integerVfrSeek'):
            for index in (0,2):
                raw=graph();raw['assets'][index][field]=True
                with self.assertRaises(ValueError):p.graph(raw)
        for v in ({'unknown':'unused'},{'reel':{}},{'audio':[{'index':0,'channels':2,'codec':'aac','layout':'stereo','sourceId':'unused'}]},{'timecode':'bad'}):
            with self.assertRaises(ValueError):p.ordinary_metadata({'sourceMetadata':v})
        for v in (None,{}, {'declaredRate':'25/1'}):
            with self.assertRaises(ValueError):p.ordinary_metadata({'sourceTechnical':v})
        with self.assertRaises(ValueError):p.ordinary_metadata({'sourceColor':{'sourceId':'unused'}})
        with self.assertRaisesRegex(ValueError,p.ERROR):p.decode(b'['*2000+b']'*2000)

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
            # Postclose independent member checking: actual schema and CRC,
            # plus hash even when an archive is re-authored with a valid CRC.
            with zipfile.ZipFile(output) as z:
                manifest=json.loads(z.read('manifest.json'));body=z.read('manifest.json')
                good_members={row['file']:z.read(row['file']) for row in manifest['media']}
            files={row['id']:(None,len(good_members[row['file']]),hashlib.sha256(good_members[row['file']]).hexdigest(),None,None,None) for row in manifest['media']}
            p.verify_archive(output,body,manifest,files,time.monotonic()+3)
            for mutation in ('extra','validCRCwrongBytes','manifest'):
                forged=root/(mutation+'.zip')
                with zipfile.ZipFile(forged,'x') as z:
                    z.writestr('manifest.json',body if mutation!='manifest' else b'{}')
                    for name,value in good_members.items():
                        z.writestr(name,(b'X'+value[1:]) if mutation=='validCRCwrongBytes' else value)
                    if mutation=='extra':z.writestr('media/999.png',b'bad')
                with self.assertRaises(ValueError):p.verify_archive(forged,body,manifest,files,time.monotonic()+3)
            damaged=root/'damaged.zip';damaged.write_bytes(output.read_bytes())
            with zipfile.ZipFile(damaged) as z:info=z.getinfo('media/000.mp4')
            with damaged.open('r+b') as f:
                f.seek(info.header_offset+30+len(info.filename.encode())+len(info.extra));old=f.read(1);f.seek(-1,1);f.write(bytes([old[0]^1]))
            with self.assertRaises(zipfile.BadZipFile):p.verify_archive(damaged,body,manifest,files,time.monotonic()+3)
            # Registry metadata on an omitted source is checked too.
            path=media/'unused.json';record=json.loads(path.read_bytes());record['aafPcmSource']={'samples':12};path.write_text(json.dumps(record))
            with self.assertRaises(ValueError):p.preview(raw,media,validate,dependency)
            path.write_bytes(before['unused.json'])
            for bad in ({**request,'approved':False},{**request,'revision':'0'*64},{**request,'project':{**raw,'name':'changed'}}):
                path=root/'refused.zip'
                with self.assertRaises(ValueError):p.export(path,bad,media,validate,dependency)
                self.assertFalse(path.exists())
            (media/'video.mp4').write_bytes(b'changed')
            with self.assertRaises(ValueError):p.export(root/'stale.zip',request,media,validate,dependency)
            self.assertFalse((root/'stale.zip').exists())
if __name__=='__main__':unittest.main()
