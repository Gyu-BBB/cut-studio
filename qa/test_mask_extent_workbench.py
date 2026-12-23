"""Pure protected native extent geometry and ordinary editor refusal tests."""
import json
import math
import tempfile
import unittest
from pathlib import Path

from mask_extent_workbench import (SCHEMA,ExtentError,validate_document,validate,
    sample,plan,expressions,reject_ordinary)
from mcp_read_store import ReadFault,_snapshot


def fixture():
    return dict(schema=SCHEMA,version=1,id='fixture',assetId='source',width=320,height=180,fps=30,
                sourceInFrame=5,durationFrames=11,shape='rectangle',keys=[
        dict(t=0,x=.4,y=.5,width=.1,height=.3),
        dict(t=5,x=.5,y=.6,width=.3,height=.2),
        dict(t=10,x=.6,y=.4,width=.5,height=.1)])


def media():
    return dict(id='source',type='video',width=320,height=180,hasAudio=False,duration=1,
                reverseSource={'fps':30,'frames':30},name='PRIVATE LABEL',url='/media/source')


class WorkbenchExtent(unittest.TestCase):
    def test_exact_paired_independent_dimensions_and_clock(self):
        d=validate(fixture(),media())
        self.assertEqual(d,fixture())
        self.assertEqual(sample(d,5),dict(x=.5,y=.6,width=.3,height=.2))
        for frame,expected in [(2,(.44,.54,.18,.26)),(8,(.56,.48,.42,.14))]:
            for a,b in zip(sample(d,frame).values(),expected):self.assertAlmostEqual(a,b)
        self.assertEqual(sample(d,10),dict(x=.6,y=.4,width=.5,height=.1))
        self.assertEqual(d['sourceInFrame'],5)
        self.assertIn('N-5',expressions(d)['width'])
        self.assertNotEqual(expressions(d)['width'],expressions(d)['height'])
        with self.assertRaisesRegex(ExtentError,'INVALID_EXTENT_CLOCK'):expressions(d,'N;malicious')
        report=plan(d)
        self.assertEqual((report['pixelFrames'],report['durationFrames'],report['keyCount']),(633600,11,3))
        self.assertNotIn('PRIVATE LABEL',json.dumps(report));self.assertNotIn('assetId',report)
        self.assertFalse(report['renderCreated']);self.assertFalse(report['automaticTracking'])

    def test_strict_null_unknown_bounds_and_clock(self):
        edits=[lambda d:d.update(version=True),lambda d:d.update(fps=25),
               lambda d:d.update(width=321),lambda d:d.update(height=1000),
               lambda d:d.update(sourceInFrame=115),lambda d:d.update(durationFrames=61),
               lambda d:d.update(maskExtentKeys=[]),lambda d:d['keys'][0].update(t=1),
               lambda d:d['keys'][1].update(t=0),lambda d:d['keys'][1].update(t=2.5),
               lambda d:d['keys'][1].update(width=.009),lambda d:d['keys'][1].update(height=float('nan')),
               lambda d:d['keys'][1].update(x=.01),lambda d:d['keys'][1].update(extra='secret'),
               lambda d:d['keys'].pop(),lambda d:d.update(shape='polygon')]
        for edit in edits:
            d=fixture();edit(d)
            with self.assertRaises(ExtentError):validate_document(d)
        for frame in (-1,1.5,11,True):
            with self.assertRaisesRegex(ExtentError,'INVALID_EXTENT_FRAME'):sample(fixture(),frame)

    def test_metadata_scope_and_still(self):
        d=fixture()
        for changes in ({'hasAudio':True},{'id':'wrong'},{'height':320},{'duration':.5},
                        {'reverseSource':{'fps':25,'frames':30}},{'previewUrl':'unsafe'},
                        {'proxyUrl':'proxy'},{'nativeHdr10':True},{'type':'audio'}):
            with self.assertRaisesRegex(ExtentError,'EXTENT_SOURCE_SCOPE'):validate(d,media()|changes)
        still=media()|{'type':'image','duration':5}
        with self.assertRaisesRegex(ExtentError,'EXTENT_SOURCE_SCOPE'):validate(d,still)
        self.assertEqual(validate(d|{'sourceInFrame':0},still)['sourceInFrame'],0)

    def test_never_silently_migrate_protected_document(self):
        import server
        with self.assertRaises(ExtentError):server.validate(fixture())
        normal={'id':'fixture','version':1,'width':1280,'height':720,'fps':30,
                'tracks':[{'id':'v','type':'visual'}],'clips':[],'assets':[]}
        with self.assertRaises(ExtentError):server.validate(normal|{'maskExtentKeys':[]})
        with self.assertRaises(ExtentError):server.validate(normal|{'clips':[{'extentKeys':[]}]})
        reject_ordinary(normal)
        with self.assertRaisesRegex(ReadFault,'UNSUPPORTED_EXTENT_WORKBENCH'):
            _snapshot(json.dumps(fixture()).encode(),'fixture')
        with self.assertRaisesRegex(ReadFault,'UNSUPPORTED_EXTENT_WORKBENCH'):
            _snapshot(json.dumps(normal|{'maskExtentKeys':[]}).encode(),'fixture')


if __name__=='__main__':unittest.main()
