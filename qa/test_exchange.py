import re, sys, unittest
from pathlib import Path
import xml.etree.ElementTree as ET

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import exchange

def item(id_,type_,name, audio=False):
    return dict(id=id_,type=type_,name=name,width=1920,height=1080,duration=6.,hasAudio=audio),Path('/tmp')/(id_+Path(name).suffix)

FILES={'cam1':item('cam1','video','Front angle.mp4',True),'photo':item('photo','image','Overlay.png'),
       'sound':item('sound','audio','Music.wav',True),'copy':item('copy','video','Front angle.mp4',True),
       'plain':item('plain','video','Muted source.mp4',True)}
def read_asset(uid):return FILES[uid]
def clip(id_,track,asset,start,dur,source=0):
    return dict(id=id_,trackId=track,assetId=asset,start=start,duration=dur,sourceIn=source,kind=FILES[asset][0]['type'])
def fixture():
    data=dict(name='테스트 · Sequence',fps=30,width=1920,height=1080,tracks=[
        dict(id='v1',type='visual',name='Bottom',muted=False),dict(id='v2',type='visual',name='Hidden',muted=True),dict(id='audio',type='audio',name='Music',muted=False)],
        clips=[clip('v1c','v1','cam1',.5,1.5,1.25-1/60),clip('v2c','v2','photo',1.,2.25-1/60),
               clip('voc','v1','plain',2.75+1/60,1.,.5),clip('ac','audio','sound',1.5,1.,.5)])
    data['clips'][2]['volume']=0
    return data
def reimport(xml, assets=['cam1','photo','sound','plain']):
    return exchange.import_xml({'xml':xml,'assetIds':assets},read_asset,lambda v:v)['project']
class ExchangeTest(unittest.TestCase):
    def test_roundtrip(self):
        given=fixture(); result=exchange.export_xml(given,read_asset)
        parsed=ET.fromstring(result['xml']);self.assertTrue(parsed.findall('./sequence/media/audio/track/clipitem/link'))
        self.assertIn('file:///tmp/cam1.mp4',result['xml'])
        back=reimport(result['xml'])
        self.assertEqual((back['name'],back['width'],back['height'],back['fps']),(given['name'],1920,1080,30))
        by_id={c['assetId']:c for c in back['clips']}
        self.assertEqual(set(by_id),{'cam1','photo','sound','plain'})
        for c in given['clips']:
            r=by_id[c['assetId']]
            self.assertEqual(tuple(round(r[k]*30) for k in ('start','duration','sourceIn')),tuple(round(c[k]*30) for k in ('start','duration','sourceIn')))
        self.assertEqual(by_id['cam1']['volume'],1);self.assertEqual(by_id['plain']['volume'],0)
        self.assertTrue(next(x for x in back['tracks'] if x['id']==by_id['photo']['trackId'])['muted'])
    def test_named_point_markers_exact_and_other_annotations_disclosed(self):
        given=fixture()
        given['markers']=[{'id':f'm{frame}','name':name,'time':frame/30}
                          for frame,name in [(0,'시작'),(19,'색 & 컷'),(113,'마지막'),(999,'밖')]]
        result=exchange.export_xml(given,read_asset)
        self.assertEqual(result['omittedItems']['xml-point-markers'],1)
        seq=ET.fromstring(result['xml']).find('sequence')
        rows=seq.findall('marker')
        self.assertEqual([(x.findtext('name'),x.findtext('in'),x.findtext('out')) for x in rows],
                         [('시작','0','-1'),('색 & 컷','19','-1'),('마지막','113','-1')])
        ET.SubElement(rows[1],'comment').text='Retain only name and frame'
        rng=ET.SubElement(seq,'marker')
        for k,v in [('name','Range'),('in','9'),('out','21')]:ET.SubElement(rng,k).text=v
        ET.SubElement(seq.find('.//clipitem'),'marker')
        verified=exchange.import_xml({'xml':'<xmeml version="4">'+ET.tostring(seq,encoding='unicode')+'</xmeml>',
            'assetIds':['cam1','photo','sound','plain']},read_asset,lambda v:v)
        self.assertEqual(verified['omittedItems'],{'xml-clip-markers':1,'xml-marker-annotations':1,'xml-point-markers':1})
        self.assertEqual([(m['name'],round(m['time']*30)) for m in verified['project']['markers']],
                         [('시작',0),('색 & 컷',19),('마지막',113)])

    def test_linked_source_audio_preserves_explicit_pairs_and_gain_only_in_opt_in(self):
        project=fixture()
        picture=project['clips'][0]
        picture.update(audioDetached=True,avPeerId='mate')
        project['clips'].append({**picture,'id':'mate','trackId':'audio','kind':'audio','audioFromVideo':True,
           'avOriginId':picture['id'],'avPeerId':picture['id'],'volume':.5})
        xml=exchange.export_xml(project,read_asset,{'cam1':1})['xml']
        root=ET.fromstring(xml)
        self.assertEqual(root.findtext(".//file[@id='cs-cam1']/media/audio/channelcount"),'1')
        legacy=reimport(xml)
        self.assertFalse(any(c.get('audioFromVideo') for c in legacy['clips']))
        request={'xml':xml,'assetIds':['cam1','photo','sound','plain'],'preserveLinkedAudio':True}
        linked=exchange.import_xml(request,read_asset,lambda x:x)['project']
        audio=next(c for c in linked['clips'] if c.get('audioFromVideo'))
        picture=next(c for c in linked['clips'] if c.get('avPeerId')==audio['id'])
        self.assertEqual(audio['volume'],.5)
        self.assertEqual(audio['avOriginId'],picture['id'])
        self.assertEqual(picture['avPeerId'],audio['id'])
        self.assertEqual([(c['start'],c['duration'],c['sourceIn']) for c in [audio,picture]],[(.5,1.5,37/30)]*2)
        for tag,val in [('out','999'),('trackindex','2')]:
            test=ET.fromstring(xml)
            if tag=='out':target=test.find(".//clipitem[@id='cut-mate']/out")
            else:target=test.find(".//clipitem[@id='cut-mate']/sourcetrack/trackindex")
            target.text=val
            with self.assertRaisesRegex(ValueError,'한 쌍'):
                exchange.import_xml({**request,'xml':ET.tostring(test,encoding='unicode')},read_asset,lambda x:x)

    def test_foreign_paths_are_hints_not_opened(self):
        xml=exchange.export_xml(fixture(),read_asset)['xml'].replace('file:///tmp/cam1.mp4','https://never-contact.invalid/Front%20angle.mp4')
        self.assertEqual(len(reimport(xml)['clips']),4)
        with self.assertRaisesRegex(ValueError,'같은 이름'):
            reimport(xml,['cam1','copy','photo','sound','plain'])
        with self.assertRaisesRegex(ValueError,'원본 미디어'):
            reimport(xml,['photo','sound','plain'])
    def test_bounded_unsafe_xml(self):
        for xml in ('<!DOCTYPE xmeml SYSTEM "https://example.invalid/test.dtd"><xmeml/>',
                    '<!DOCTYPE xmeml [<!ENTITY external SYSTEM "file:///etc/passwd">]><xmeml>&external;</xmeml>',
                    'x'*1_500_001, '<!DOCTYPE xmeml><xmeml><broken></xmeml>'):
            with self.assertRaises(ValueError): reimport(xml)
    def test_losses_explicit(self):
        given=fixture()
        given['clips'].append(dict(id='title',trackId='v2',kind='text',start=2,duration=1))
        given['clips'][0]['fadeIn']=.5
        d=exchange.export_xml(given,read_asset)
        self.assertEqual(d['titlesOmitted'],1)
        self.assertEqual(d['effectsOmitted'],2)  # fade and per-clip volume
    def test_ordinary_xml_native_registered_mono_channel_metadata(self):
        given=fixture()
        def mono(uid):
            asset,path=read_asset(uid)
            return ({**asset,'aafMonoSource':True} if uid=='sound' else asset,path)
        root=ET.fromstring(exchange.export_xml(given,mono)['xml'])
        self.assertEqual(root.findtext(".//file[@id='cs-sound']/media/audio/channelcount"),'1')
        self.assertEqual(root.findtext(".//file[@id='cs-cam1']/media/audio/channelcount"),'2')
        verified=ET.fromstring(exchange.export_xml(given,mono,{'sound':2})['xml'])
        self.assertEqual(verified.findtext(".//file[@id='cs-sound']/media/audio/channelcount"),'2')

    def test_title_and_audio_static_fields_roundtrip(self):
        given=fixture()
        given['clips'].append(dict(id='title',trackId='v1',kind='text',start=2,duration=1,
            text='제목 & title\nline 2',fontFamily='Georgia',fontSize=52,color='#0066aa',textAlign='right',y=.7))
        given['clips'][3]['volume']=0.42
        result=exchange.export_xml(given,read_asset)
        self.assertEqual(result['omittedItems']['title-layout'],1)
        self.assertNotIn('audio-filter',result['omittedItems'])
        root=ET.fromstring(result['xml'])
        self.assertEqual(root.findtext('.//generatoritem/effect/effectid'),'Text')
        self.assertEqual(root.findtext('.//filter/effect/effectid'),'audiolevels')
        back=reimport(result['xml'])
        title=next(c for c in back['clips'] if c['kind']=='text')
        compare=['start','duration','text','fontFamily','fontSize','color','textAlign']
        self.assertEqual([title[k] for k in compare],[given['clips'][-1][k] for k in compare])
        audio=next(c for c in back['clips'] if c.get('assetId')=='sound')
        self.assertEqual(audio['volume'],0.42)

    def test_unhandled_gain_warned_without_application(self):
        given=fixture();given['clips'][3]['volume']=.5
        wire=exchange.export_xml(given,read_asset)['xml']
        for value in ('NaN','3','-0.1'):
            doc=exchange.import_xml({'xml':wire.replace('<value>0.5</value>',f'<value>{value}</value>'),
                'assetIds':['cam1','photo','sound','plain']},read_asset,lambda v:v)
            self.assertEqual(doc['omittedItems']['audio-filter'],1)
            self.assertNotIn('volume',next(c for c in doc['project']['clips'] if c.get('assetId')=='sound'))
        wire=wire.replace('<value>0.5</value>','<keyframe><when>0</when><value>0.5</value></keyframe>')
        doc=exchange.import_xml({'xml':wire,'assetIds':['cam1','photo','sound','plain']},read_asset,lambda v:v)
        self.assertEqual(doc['omittedItems']['audio-filter'],1)

    def test_bad_in_and_unsupported_rate(self):
        xml=exchange.export_xml(fixture(),read_asset)['xml']
        with self.assertRaises(ValueError):reimport(re.sub(r'<in>[^<]*</in>','<in>bogus</in>',xml,count=1))
        with self.assertRaises(ValueError):reimport(xml.replace('<ntsc>FALSE</ntsc>','<ntsc>TRUE</ntsc>',1))
if __name__=='__main__':unittest.main()
