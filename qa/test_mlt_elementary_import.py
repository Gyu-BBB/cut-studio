"""Pure independent documented MLT XML fixture, packet witnesses and native validation."""
import base64,hashlib,json,unittest
from pathlib import Path
from unittest.mock import Mock,patch
import mlt_elementary_import as m

ROWS=((1,3,7,2,6),(2,10,13,1,4),(1,13,15,7,9))
TOTALS=(12,18);FPS=30

def fixture():
    # Independently authored public grammar: frame-index entries inclusive;
    # two disjoint blank runs and repeated producer, no host-sourced bytes.
    return b'''<?xml version="1.0" encoding="UTF-8"?>
<mlt>
 <profile width="1280" height="720" progressive="1" sample_aspect_num="1" sample_aspect_den="1" display_aspect_num="16" display_aspect_den="9" frame_rate_num="30" frame_rate_den="1" colorspace="709"/>
 <producer id="originalA"><property name="resource">privateA.mp4</property><property name="mlt_service">avformat</property><property name="length">12</property><property name="audio_index">-1</property><property name="video_index">0</property></producer>
 <producer id="originalB"><property name="resource">privateB.mov</property><property name="mlt_service">avformat</property><property name="length">18</property><property name="audio_index">-1</property><property name="video_index">0</property></producer>
 <playlist id="timeline"><blank length="3"/><entry producer="originalA" in="2" out="5"/><blank length="3"/><entry producer="originalB" in="1" out="3"/><entry producer="originalA" in="7" out="8"/></playlist>
</mlt>'''
def payload(raw=None,preview=False):
    raw=fixture() if raw is None else raw;body={'profile':m.PROFILE,'projectBase64':base64.b64encode(raw).decode(),'projectSha256':hashlib.sha256(raw).hexdigest()}
    if preview:body|={'mapping':[{'sourceOrdinal':2,'assetId':'chosen-B'},{'sourceOrdinal':1,'assetId':'chosen-A'}],'assetIds':['chosen-B','chosen-A','unused'],'acknowledged':True}
    return body
def enc(p):return json.dumps(p,separators=(',',':')).encode()

def refs():
    return {aid:({'id':aid,'type':'video','hasAudio':False,'name':aid+'.mp4','duration':total/FPS,'width':1280,'height':720},Path('/not-read-owner-registry')/(aid+'.mp4')) for aid,total in zip(('chosen-A','chosen-B'),TOTALS,strict=True)}
def stream(total):return {'streams':[{'codec_type':'video','codec_name':'h264','width':1280,'height':720,'sample_aspect_ratio':'1:1','field_order':'progressive','avg_frame_rate':'30/1','r_frame_rate':'30/1','nb_frames':str(total),'start_pts':0,'duration_ts':total*1000,'time_base':'1/30000'}]}
def packets(total):return b''.join(f'{i*1000},1000\n'.encode() for i in range(total))

def calls():
    records=refs();by_path={row[1]:TOTALS[i] for i,row in enumerate(records.values())}
    def validate(raw):
        from server import validate as native
        return native(raw,isolated_assets=records)
    return Mock(side_effect=records.__getitem__),Mock(side_effect=lambda p:stream(by_path[p])),Mock(side_effect=lambda p:packets(by_path[p])),validate

class ElementaryMlt(unittest.TestCase):
    def test_exact_ordinal_inclusive_ranges_and_private_resource_absent(self):
        raw=fixture();r=m.inspect(enc(payload(raw)))
        self.assertEqual(r['sources'],[{'sourceOrdinal':1,'declaredFrames':12},{'sourceOrdinal':2,'declaredFrames':18}]);self.assertEqual((r['width'],r['height'],r['fps'],r['gapCount'],r['frames']),(1280,720,30,2,15))
        self.assertEqual([tuple(c[k] for k in ('sourceOrdinal','startFrame','endFrameExclusive','sourceInFrame','sourceOutFrameExclusive')) for c in r['cuts']],list(ROWS))
        for key in ('originalPathsUsed','sourceIdentityVerified','hostVerified','renderParityVerified'):self.assertIs(r[key],False)
        for name in ('privateA.mp4','privateB.mov','originalA','originalB'):self.assertNotIn(name,json.dumps(r))
    def test_real_native_validate_and_exact_mapping(self):
        read,probe,packet,validate=calls();r=m.preview(enc(payload(preview=True)),read,probe,packet,validate)
        self.assertTrue(r['selectedSourceClockVerified'] and r['sourceMappingOperatorDeclared']);self.assertFalse(r['projectSaved']);p=r['project']
        actual=[(1 if c['assetId']=='chosen-A' else 2,round(c['start']*FPS),round((c['start']+c['duration'])*FPS),round(c['sourceIn']*FPS),round((c['sourceIn']+c['duration'])*FPS)) for c in p['clips']]
        self.assertEqual(actual,list(ROWS));self.assertEqual({a['id'] for a in p['assets']},{'chosen-A','chosen-B'});self.assertEqual([c.args[0] for c in read.call_args_list],['chosen-A','chosen-B']);self.assertEqual(probe.call_count,2);self.assertEqual(packet.call_count,2)
        # Revalidate normalized editable native output without source reads.
        self.assertEqual(validate(p),p)
    def test_reject_malformed_or_rich_xml_before_registry(self):
        base=fixture();variants=[base.replace(b'<mlt>',b'<mlt root="/private" >'),base.replace(b'privateA.mp4',b'../privateA.mp4'),base.replace(b'privateA.mp4',b'https://privateA.mp4'),base.replace(b'privateA.mp4',b'/privateA.mp4'),base.replace(b'privateB.mov',b'privateA.mp4'),base.replace(b'<property name="length">12',b'<property name="length">11',1).replace(b'out="8"',b'out="11"'),base.replace(b'<producer id="originalB">',b'<producer id="originalA">'),base.replace(b'producer="originalB"',b'producer="originalA"'),base.replace(b'<playlist id="timeline">',b'<playlist id="timeline"><entry producer="unknown" in="0" out="0"/>'),base.replace(b'</playlist>',b'<blank length="1"/></playlist>'),base.replace(b'<blank length="3"/>',b'<blank length="3"/><blank length="1"/>',1),base.replace(b'</playlist>',b'<filter/></playlist>'),base.replace(b'</playlist>',b'<transition/></playlist>'),base.replace(b'</mlt>',b'<tractor/></mlt>'),base.replace(b'<entry producer="originalA"',b'<entry hidden="1" producer="originalA"',1),base.replace(b'<property name="audio_index">-1',b'<property name="audio_index">0',1),base.replace(b'<property name="length">12</property>',b'<property name="length">12</property><property name="length">12</property>',1),base.replace(b'colorspace="709"',b'colorspace="601"'),base.replace(b'frame_rate_den="1"',b'frame_rate_den="1001"'),base.replace(b'in="2"',b'in="00:00:00.067"',1),base.replace(b'<mlt>',b'<!DOCTYPE mlt><mlt>'),base.replace(b'<mlt>',b'<?bad x?><mlt>'),base.replace(b'<mlt>',b'<mlt xmlns="urn:test">'),base.replace(b'privateA.mp4',b'private&amp;A.mp4')]
        for v in variants:
            read,probe,packet,validate=calls()
            with self.subTest(pin=hashlib.sha256(v).hexdigest()),self.assertRaisesRegex(ValueError,m.ERROR):m.preview(enc(payload(v,True)),read,probe,packet,validate)
            read.assert_not_called();probe.assert_not_called();packet.assert_not_called()
    def test_wrong_binding_and_clock_refused(self):
        variants=[];base=payload(preview=True)
        variants.extend([base|{'acknowledged':False},base|{'projectSha256':'0'*64},base|{'path':'/private'},base|{'mapping':[base['mapping'][0]]},base|{'mapping':[base['mapping'][0],base['mapping'][0]]},base|{'mapping':[{'sourceOrdinal':True,'assetId':'chosen-A'},base['mapping'][0]]},base|{'mapping':[{'sourceOrdinal':1,'assetId':'chosen-B'},base['mapping'][0]]},base|{'mapping':[{'sourceOrdinal':1,'assetId':'missing'},base['mapping'][0]]}])
        for bad in variants:
            read,probe,packet,validate=calls()
            with self.assertRaisesRegex(ValueError,m.ERROR):m.preview(enc(bad),read,probe,packet,validate)
            read.assert_not_called()
        for mutate in ('swapped','vfr','audio','pts','extent','geometry'):
            read,probe,packet,validate=calls();p=payload(preview=True)
            if mutate=='swapped':p['mapping']=[{'sourceOrdinal':1,'assetId':'chosen-B'},{'sourceOrdinal':2,'assetId':'chosen-A'}]
            elif mutate=='vfr':packet.side_effect=lambda _:packets(12).replace(b'1000,1000',b'1001,1000',1)
            elif mutate=='audio':probe.side_effect=lambda _:{'streams':stream(12)['streams']+[{'codec_type':'audio'}]}
            elif mutate=='pts':probe.side_effect=lambda _:{'streams':[stream(12)['streams'][0]|{'start_pts':1}]}
            elif mutate=='extent':probe.side_effect=lambda _:stream(11)
            else:probe.side_effect=lambda _:{'streams':[stream(12)['streams'][0]|{'width':1920}]}
            with self.assertRaisesRegex(ValueError,m.ERROR):m.preview(enc(p),read,probe,packet,validate)
    def test_fixed_mov_demuxer_probe_commands_and_refusal(self):
        from types import SimpleNamespace
        path=Path('/not-read-owner-registry/chosen-A.mp4');ffprobe='/fixed/ffprobe'
        prefix=[ffprobe,'-v','error','-f','mov','-protocol_whitelist','file','-enable_drefs','0','-use_absolute_path','0']
        with patch.object(m.time,'monotonic',return_value=10),patch.object(m.subprocess,'run',return_value=SimpleNamespace(stdout=b'{"streams":[]}')) as run:
            self.assertEqual(m.stream_probe(path,ffprobe,25),{'streams':[]})
            run.assert_called_once_with(prefix+['-show_streams','-of','json',str(path)],capture_output=True,check=True,timeout=5)
            run.reset_mock();run.return_value=SimpleNamespace(stdout=b'0,1000\n')
            self.assertEqual(m.packet_probe(path,ffprobe,12),b'0,1000\n')
            run.assert_called_once_with(prefix+['-read_intervals','%+#10801','-select_streams','v:0','-show_entries','packet=pts,duration','-of','csv=p=0',str(path)],capture_output=True,check=True,timeout=2)
            run.reset_mock()
            for bad,deadline in ((Path('relative.mp4'),25),(Path('/not-read-owner-registry/unknown.m3u'),25),(path,10)):
                with self.assertRaisesRegex(ValueError,m.ERROR):m.stream_probe(bad,ffprobe,deadline)
            run.assert_not_called()
            run.return_value=SimpleNamespace(stdout=b'x'*(512*1024+1))
            with self.assertRaisesRegex(ValueError,m.ERROR):m.packet_probe(path,ffprobe,25)
    def test_route_and_consent_contract_static(self):
        root=Path(__file__).resolve().parents[1];src=(root/'server.py').read_text();ui=(root/'static/exchange.js').read_text()
        block=src.split("if self.path=='/api/exchange/mlt-elementary/inspect':",1)[1].split("if self.path=='/api/exchange/otio/import-preview':",1)[0]
        self.assertIn('mlt.preview(self.data(mlt.MAX_REQUEST),read_asset',block);self.assertIn('lambda path:mlt.stream_probe(path,FFPROBE,deadline)',block);self.assertIn('lambda path:mlt.packet_probe(path,FFPROBE,deadline)',block);self.assertNotIn('premiere_cut_import',block);self.assertNotIn('write_json',block)
        block=ui.split('const mltOpen=',1)[1].split('const premiere=',1)[0];self.assertIn('acknowledged:true',block);self.assertIn('!safeToChange()||!current()',block);self.assertIn('openUnsavedProject(reply.project)',block);self.assertIn("openUnsavedProject:p=>{loadProject(p);changed('new_project_created');updateTitle();}",(root/'static/editor.js').read_text());self.assertNotIn('/api/save',block)
if __name__=='__main__':unittest.main()
