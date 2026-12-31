"""Exact authored asset compatibility for the actual native migration planner."""
import copy
import json
import unittest

import project_migration as migration


def graph(rows):
    return dict(version=1,id='fixture',name='Synthetic migration',width=1280,height=720,fps=30,
                tracks=[],assets=rows,clips=[])


ASSET=dict(id='media',name='Synthetic source',type='video',duration=5,width=640,height=360,hasAudio=False,
           sourceTechnical=dict(container='mov',videoCodec='h264',declaredRate='30/1',audioTrackCount=0,audioCodecs=[]),
           reverseSource=dict(frameCount=150),sourceColor=dict(primaries='bt709'))


def review(before,after):
    raw=json.dumps(before,allow_nan=False).encode()
    captured=copy.deepcopy(after)
    def validate(parsed):
        assert parsed==before
        return captured
    report,ready=migration.review(raw,lambda _:dict(missing=[],issues=[]),validate)
    assert json.loads(raw)==before and captured==after
    assert ready is None or ready is captured
    return report,ready


class AssetCompatibility(unittest.TestCase):
    def test_additive_authoritative_defaults_and_exact_existing_values(self):
        # Numeric int/float canonical equality is intentional, whereas a
        # supplied bool is never equivalent to a number.
        before=graph([ASSET|{'LegacyCustomField':{'legacyValue':True,'sequence':[1,'x']}}])
        after=copy.deepcopy(before)
        after['assets'][0]['duration']=5.0
        after['assets'][0]['sourceTechnical']['clockStatus']='timescale_reported'
        after['assets'][0]['url']='/media/media'
        after['assets'][0]['LegacyCustomField']['legacyValue']=True
        after['assets'][0]['LegacyCustomField']['sequence'][0]=1.0
        after['markers']=[];after['exportRange']={}
        r,ready=review(before,after)
        self.assertTrue(r['canCopy']);self.assertEqual(r['issues'],[]);self.assertEqual(r['addedDefaults'],['markers','exportRange'])
        self.assertEqual(ready,after)

    def test_changed_and_omitted_asset_fields_fail_closed_without_payload(self):
        before=graph([ASSET|{'PrivateKeyToken':{'PrivateNestedToken':'PrivateValueToken'}}])
        after=copy.deepcopy(before);a=after['assets'][0]
        a['sourceTechnical']['declaredRate']='25/1';del a['sourceColor'];a['reverseSource']['frameCount']=149
        a['PrivateKeyToken']['PrivateNestedToken']='DifferentValueToken';a['hasAudio']=0
        report,ready=review(before,after)
        self.assertFalse(report['canCopy']);self.assertIsNone(ready)
        observed={(i['name'],i['reason']) for i in report['issues']}
        self.assertEqual(observed,{('assets[1].sourceTechnical.declaredRate','changed'),('assets[1].sourceColor','omitted'),
            ('assets[1].reverseSource.frameCount','changed'),('assets[1].field11.field1','changed'),('assets[1].hasAudio','changed')})
        wire=json.dumps(report)
        for secret in ('PrivateKeyToken','PrivateNestedToken','PrivateValueToken','DifferentValueToken','25/1','Synthetic source'):
            self.assertNotIn(secret,wire)

    def test_identity_order_missing_array_and_exact_recipe(self):
        second=ASSET|{'id':'other','name':'Other source'}
        before=graph([ASSET,second]);after=graph([second,ASSET])
        r,_=review(before,after);self.assertFalse(r['canCopy']);self.assertTrue(any(i['kind']=='asset' for i in r['issues']))
        r,_=review(before,graph([ASSET]));self.assertFalse(r['canCopy'])
        marked=graph([ASSET|{'fixedVst3Gain':{'sourceId':'source','gainDb':1}}])
        changed=copy.deepcopy(marked);changed['assets'][0]['fixedVst3Gain']['gainDb']=1.0
        r,_=review(marked,changed);self.assertFalse(r['canCopy']);self.assertEqual(r['issues'],[{'kind':'asset','name':'assets[1]','block':True}])
        # Existing array length and element types are binding.
        after=copy.deepcopy(before);after['assets'][0]['sourceTechnical']['audioCodecs']=['aac']
        r,_=review(before,after);self.assertFalse(r['canCopy'])

    def test_depth_cap_and_nonfinite_refusal(self):
        value=True
        for _ in range(13):value={'PrivateTail':value}
        before=graph([ASSET|{'DeepLegacy':value}]);r,_=review(before,copy.deepcopy(before))
        self.assertFalse(r['canCopy']);self.assertTrue(any(i['kind']=='invalid' for i in r['issues']))
        for token in (b'1e309',b'-1e309',b'NaN'):
            with self.assertRaises(ValueError):migration.parse(b'{"x":'+token+b'}')
        many=graph([ASSET|{f'Private{i}':i for i in range(101)}]);r,_=review(many,graph([ASSET]))
        self.assertFalse(r['canCopy']);self.assertEqual(r['comparison'],'limited');self.assertEqual(len(r['issues']),100)


if __name__=='__main__':unittest.main()
