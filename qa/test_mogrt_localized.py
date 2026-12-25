"""Exact opt-in metadata, no archive payload opening or server launch."""
import io
import json
import struct
import unittest
import zipfile

from mogrt_inspect import inspect
from qa.test_mogrt_inspect import samples


def manifest():
    obj=samples()|{'apiVersion':'1.7'}
    def loc(*pairs):return {'strDB':[{'localeString':k,'str':v} for k,v in pairs]}
    obj['clientControls']=[
        {'id':'a','type':6,'uiName':loc(('en_US','First'),('ko_KR','첫째')),
         'value':loc(('ko_KR','첫 번째\r\n제목'),('en_US','Default English'),('ja_JP','日本語'))},
        {'id':'b','type':6,'uiName':loc(('en_US','Second')),
         'value':loc(('fr_FR','Bonjour'),('ko_KR','두 번째'))},
        {'id':'c','type':10,'uiName':loc(('en_US','Unsupported')),'value':loc(('ko_KR','never exposed'))},
        {'id':'sw','type':4,'uiName':loc(('en_US','Swatch')),'value':[.9,.5,.2,1]}]
    return obj


def archive(obj=None):
    dest=io.BytesIO()
    with zipfile.ZipFile(dest,'w',zipfile.ZIP_STORED) as z:
        z.writestr('definition.json',json.dumps(manifest() if obj is None else obj,ensure_ascii=False))
        z.writestr('project.aegraphic',b'opaque payload not opened')
        z.writestr('thumb.png',b'opaque thumbnail not opened')
    raw=bytearray(dest.getvalue())
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for name in ('project.aegraphic','thumb.png'):
            at=z.getinfo(name).header_offset
            n,x=struct.unpack_from('<HH',raw,at+26)
            raw[at+30+n+x]^=1 # deliberately nonmatching CRC
    return bytes(raw)


class LocaleInspection(unittest.TestCase):
    def test_exact_variants_opt_in_and_default_unchanged(self):
        body=archive();before=bytes(body)
        with zipfile.ZipFile(io.BytesIO(body)) as z:
            for name in ('project.aegraphic','thumb.png'):
                with self.assertRaises(zipfile.BadZipFile):z.read(name)
        old=inspect(body);new=inspect(body,localized_values=True)
        self.assertEqual(old['controls'][0],dict(label='First',type=6,kind='text',value='Default English'))
        self.assertEqual(old['controls'][1]['value'],'Bonjour')
        self.assertEqual(new['controls'][0],{**old['controls'][0],'defaultLocale':'en_US','localizations':[
            {'locale':'ko_KR','text':'첫 번째\r\n제목'},{'locale':'en_US','text':'Default English'},{'locale':'ja_JP','text':'日本語'}]})
        self.assertEqual(new['controls'][1]['defaultLocale'],'fr_FR')
        self.assertEqual(new['controls'][1]['localizations'],[{'locale':'fr_FR','text':'Bonjour'},{'locale':'ko_KR','text':'두 번째'}])
        self.assertEqual(new['controls'][2:],old['controls'][2:])
        self.assertNotIn('never exposed',json.dumps(new))
        self.assertEqual(old,{**new,'controls':[{k:v for k,v in row.items() if k not in ('defaultLocale','localizations')} for row in new['controls']]})
        self.assertEqual(body,before)
    def test_existing_mcp_projection_stays_redacted_and_default_based(self):
        from mcp_mogrt_declarations import assess
        d=manifest();d['clientControls'][0]['value']['strDB'][1]['str']='x'*241
        # Alternate Korean translation is eligible but default is not.
        report=assess(archive(d))
        self.assertEqual(report['nativePlainTitleCount'],1)
        self.assertEqual(report['opaqueSwatchCount'],1)
        for text in ('localizations','defaultLocale','ko_KR','Bonjour','첫 번째','never exposed'):
            self.assertNotIn(text,json.dumps(report,ensure_ascii=False))
    def test_malformed_variants_reject_before_any_localization(self):
        for bad in ([],[{'localeString':'ko_KR','str':'x'}]*2,
                    [{'localeString':'ko KR','str':'x'}],[{'localeString':'ko_KR\n','str':'x'}],
                    [{'localeString':'a'*25,'str':'x'}],[{'localeString':'ko_KR','str':3}],
                    [{'localeString':'ko_KR','str':'x'*8193}]):
            obj=manifest();obj['clientControls'][0]['value']['strDB']=bad
            with self.subTest(bad=str(bad)[:80]),self.assertRaises(ValueError):inspect(archive(obj),localized_values=True)
