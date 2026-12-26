"""Independent exact profile/clock source-only tests; no execution of media tools."""
import base64,hashlib,json,unittest,xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import Mock
from qa.test_mlt_elementary_import import fixture,ROWS,enc
import mlt_elementary_import as reader
import mlt_elementary_export as writer

# Literal independent expected aspect ratios, not implementation gcd table.
ASPECTS={(2560,1440):(16,9),(1920,1080):(16,9),(1080,1920):(9,16),(1080,1080):(1,1),
         (1280,720):(16,9),(720,1280):(9,16),(720,720):(1,1),(3840,2160):(16,9),(2160,3840):(9,16)}
RATES=(24,25,30,50,60)
IDS=('chosen-A','chosen-B');TOTALS=(12,18)
FORM='cut-studio-mlt-elementary-native-profiles-v2'

def authored(w,h,fps,aspect):
    return (fixture().replace(b'width="1280"',f'width="{w}"'.encode()).replace(b'height="720"',f'height="{h}"'.encode())
            .replace(b'frame_rate_num="30"',f'frame_rate_num="{fps}"'.encode()).replace(b'display_aspect_num="16"',f'display_aspect_num="{aspect[0]}"'.encode())
            .replace(b'display_aspect_den="9"',f'display_aspect_den="{aspect[1]}"'.encode()))

def request(raw,form=FORM,preview=True):
    b={'profile':form,'projectBase64':base64.b64encode(raw).decode(),'projectSha256':hashlib.sha256(raw).hexdigest()}
    if preview:b.update(mapping=[{'sourceOrdinal':1,'assetId':IDS[0]},{'sourceOrdinal':2,'assetId':IDS[1]}],assetIds=list(IDS),acknowledged=True)
    return b

def calls(w,h,fps,*,sar='1:1',field='progressive'):
    records={aid:({'id':aid,'type':'video','hasAudio':False,'name':aid+'.mp4','duration':n/fps,'width':w,'height':h},Path('/not-read')/(aid+'.mp4')) for aid,n in zip(IDS,TOTALS,strict=True)}
    counts={v[1]:n for v,n in zip(records.values(),TOTALS,strict=True)};step=60000//fps
    def stream(path):
        n=counts[path]
        return {'streams':[{'codec_type':'video','codec_name':'h264','width':w,'height':h,'sample_aspect_ratio':sar,'field_order':field,
                            'avg_frame_rate':f'{fps}/1','r_frame_rate':f'{fps}/1','nb_frames':str(n),'start_pts':0,'duration_ts':n*step,'time_base':'1/60000'}]}
    def packet(path):return b''.join(f'{i*step},{step}\n'.encode() for i in range(counts[path]))
    def validate(raw):
        from server import validate as native
        return native(raw,isolated_assets=records)
    return Mock(side_effect=records.__getitem__),Mock(side_effect=stream),Mock(side_effect=packet),validate

def rows(p,fps):
    return [(IDS.index(c['assetId'])+1,round(c['start']*fps),round((c['start']+c['duration'])*fps),
             round(c['sourceIn']*fps),round((c['sourceIn']+c['duration'])*fps)) for c in p['clips']]

def export_req(p,form=FORM):
    return {'profile':form,'project':p,'mapping':[{'assetId':IDS[0],'resource':'labelA.mp4'},{'assetId':IDS[1],'resource':'labelB.mp4'}],'acknowledged':True}

class NativeProfileV2(unittest.TestCase):
    def test_all_native_profiles_rates_exact_roundtrip_and_old_gate(self):
        for (w,h),aspect in ASPECTS.items():
            for fps in RATES:
                with self.subTest(w=w,h=h,fps=fps):
                    raw=authored(w,h,fps,aspect);read,probe,packet,validate=calls(w,h,fps)
                    r=reader.preview(enc(request(raw)),read,probe,packet,validate)
                    self.assertEqual((r['profile'],r['width'],r['height'],r['fps'],r['frames'],r['gapCount']),(FORM,w,h,fps,15,2))
                    self.assertEqual(rows(r['project'],fps),list(ROWS))
                    out=writer.export(enc(export_req(r['project'])),read,probe,packet)
                    xml=ET.fromstring(out['xml'])
                    self.assertEqual(xml[0].attrib,{'width':str(w),'height':str(h),'progressive':'1','sample_aspect_num':'1','sample_aspect_den':'1',
                        'display_aspect_num':str(aspect[0]),'display_aspect_den':str(aspect[1]),'frame_rate_num':str(fps),'frame_rate_den':'1','colorspace':'709'})
                    self.assertEqual([(x.tag,x.attrib) for x in xml[-1]],[('blank',{'length':'3'}),('entry',{'producer':'source1','in':'2','out':'5'}),('blank',{'length':'3'}),('entry',{'producer':'source2','in':'1','out':'3'}),('entry',{'producer':'source1','in':'7','out':'8'})])
                    self.assertEqual(rows(reader.preview(enc(request(out['xml'].encode())),read,probe,packet,validate)['project'],fps),list(ROWS))
                    if (w,h) not in ((1280,720),(1920,1080)) or fps not in (24,25,30):
                        with self.assertRaises(ValueError):reader.inspect(enc(request(raw,reader.PROFILE,False)))
                        with self.assertRaises(ValueError):writer.export(enc(export_req(r['project'],reader.PROFILE)),read,probe,packet)
    def test_wrong_aspect_fractional_field_and_unsupported_size_refused_before_registry(self):
        raw=authored(2160,3840,60,(9,16))
        for variant in (raw.replace(b'display_aspect_num="9"',b'display_aspect_num="16"'),raw.replace(b'display_aspect_num="9"',b'display_aspect_num="18"').replace(b'display_aspect_den="16"',b'display_aspect_den="32"'),
                        raw.replace(b'sample_aspect_num="1"',b'sample_aspect_num="2"'),raw.replace(b'progressive="1"',b'progressive="0"'),
                        raw.replace(b'frame_rate_den="1"',b'frame_rate_den="1001"'),raw.replace(b'frame_rate_num="60"',b'frame_rate_num="59"'),
                        raw.replace(b'width="2160"',b'width="2161"'),raw.replace(b'</playlist>',b'<filter/></playlist>')):
            read,probe,packet,validate=calls(2160,3840,60)
            with self.assertRaises(ValueError):reader.preview(enc(request(variant)),read,probe,packet,validate)
            read.assert_not_called();probe.assert_not_called();packet.assert_not_called()
        for form in ('unknown',True,None,[]):
            with self.assertRaises(ValueError):reader.inspect(enc(request(raw,form,False)))
    def test_v2_requires_observed_square_progressive_and_selected_clock(self):
        raw=authored(2160,3840,60,(9,16));read,probe,packet,validate=calls(2160,3840,60)
        p=reader.preview(enc(request(raw)),read,probe,packet,validate)['project']
        for why in ('sar','field','wrong-clock','wrong-dimensions'):
            read,probe,packet,validate=(calls(2160,3840,60,sar=None) if why=='sar' else calls(2160,3840,60,field=None) if why=='field' else calls(2160,3840,50) if why=='wrong-clock' else calls(3840,2160,60))
            with self.assertRaises(ValueError):reader.preview(enc(request(raw)),read,probe,packet,validate)
            with self.assertRaises(ValueError):writer.export(enc(export_req(p)),read,probe,packet)
        # Legacy v1 allows absent SAR/field (historical behavior) and emits same profile.
        read,probe,packet,validate=calls(1280,720,30,sar=None,field=None)
        p=reader.preview(enc(request(fixture(),reader.PROFILE)),read,probe,packet,validate)['project']
        self.assertEqual(writer.export(enc(export_req(p,reader.PROFILE)),read,probe,packet)['profile'],reader.PROFILE)
    def test_ui_explicit_version_and_same_native_route(self):
        ui=(Path(__file__).resolve().parents[1]/'static/exchange.js').read_text()
        for text in ('mlt-native-profile-open','mlt-native-profile-export','chooseMltForm(MLT_V1)','chooseMltForm(MLT_V2)','exportMltForm(MLT_V1)','exportMltForm(MLT_V2)','reply.profile!==form','report.profile!==form','reply.profile!==r.body.profile'):self.assertIn(text,ui)
        self.assertNotIn('/api/exchange/mlt-native-profile/',ui)
if __name__=='__main__':unittest.main()
