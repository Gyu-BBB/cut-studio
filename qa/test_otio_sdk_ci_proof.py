"""Pure native-data and workflow lock tests, not actual SDK tests."""
import copy
import json
import unittest
from qa import otio_sdk_ci_proof as p


def wire():
    def time(n):return {'OTIO_SCHEMA':'RationalTime.1','rate':25.0,'value':float(n)}
    def span(a,b):return {'OTIO_SCHEMA':'TimeRange.1','start_time':time(a),'duration':time(b)}
    children=[]
    for kind,start,length in p.WIRE:
        row={'OTIO_SCHEMA':kind+('.1' if kind=='Gap' else '.2'),'source_range':span(start,length)}
        if kind=='Clip':
            row['media_references']={'Main':{'OTIO_SCHEMA':'ExternalReference.1',
                'target_url':p.SOURCE.as_uri(),'available_range':span(0,100)}}
            row['active_media_reference_key']='Main'
        children.append(row)
    return {'OTIO_SCHEMA':'Timeline.1','name':'SDK authored NDF origin','global_start_time':time(p.ORIGIN),
            'tracks':{'OTIO_SCHEMA':'Stack.1','children':[{'OTIO_SCHEMA':'Track.1','kind':'Video',
                'name':'Picture','children':children}]}}


class Proof(unittest.TestCase):
    def test_native_roundtrip_synthetic_only(self):
        native=p.Native()
        source=native.exact_preview(json.dumps(wire()))
        exported=native.export(source)
        final=native.exact_preview(exported)
        self.assertNotEqual(source['id'],final['id'])
        self.assertEqual({k:v for k,v in source.items() if k!='id'},
                         {k:v for k,v in final.items() if k!='id'})
        for key in ('start','sourceIn','duration'):
            bad=copy.deepcopy(final);bad['clips'][0][key]+=1/25
            with self.assertRaises(ValueError):p.exact_project(bad)
        bad=copy.deepcopy(final);bad['aafTimecode']['startFrame']+=1
        with self.assertRaises(ValueError):p.exact_project(bad)

    def test_refusals_before_adapter(self):
        native=p.Native()
        for location in ('timeline','track','clip','reference'):
            bad=wire();track=bad['tracks']['children'][0];clip=track['children'][1]
            target={'timeline':bad,'track':track,'clip':clip,'reference':clip['media_references']['Main']}[location]
            target['metadata']={'unsupported_fixed_metadata':True}
            native.refusal(json.dumps(bad))
        bad=wire();bad['global_start_time']['value']=86400*25-p.DURATION+1
        native.refusal(json.dumps(bad))
        self.assertEqual(native.reads,[])
        self.assertEqual(native.probes,[])
        self.assertEqual(native.validations,[])

    def test_exact_lock_and_hosted_scope(self):
        lock=(p.ROOT/'qa/otio-sdk-arm64-ci-lock.txt').read_text()
        self.assertEqual(lock,'OpenTimelineIO==0.18.1 --hash=sha256:ae5677b6864bd48879f77d2b5fe141a7674664b9f43c87b3e0b6d3c49b5f62a9\n')
        workflow=(p.ROOT/'.github/workflows/otio-sdk-arm64-proof.yml').read_text()
        for text in ('feature/otio-sdk-ci-200','contents: read','persist-credentials: false',
                     'macos-26','3.13.17/arm64/bin/python3','--no-index --no-deps',
                     '--require-hashes','(deny network*)','1236643'):
            self.assertIn(text,workflow)
        for forbidden in ('secrets.','upload-artifact','pull_request_target','--trusted-host','self-hosted'):
            self.assertNotIn(forbidden,workflow)

if __name__=='__main__':unittest.main()
