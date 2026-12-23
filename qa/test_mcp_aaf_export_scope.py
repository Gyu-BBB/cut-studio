"""Pure bounded approval-scope tests for plain AAF export."""
import copy
import unittest
from mcp_approved_aaf_export import projection
from mcp_read_store import ReadFault


class AafExportScope(unittest.TestCase):
    def test_only_plain_two_known_short_source_cuts(self):
        p=dict(id='p',name='private',version=1,width=1280,height=720,fps=25,
               tracks=[dict(id='v1',type='visual'),dict(id='a1',type='audio')],
               clips=[dict(id='video',kind='video',assetId='v',trackId='v1',start=2/25,sourceIn=4/25,duration=11/25),
                      dict(id='audio',kind='audio',assetId='a',trackId='a1',start=3/25,sourceIn=5/25,duration=9/25)],
               assets=[dict(id='v'),dict(id='a')])
        self.assertIs(projection(p,'v','a'),p)
        for mutate in (
             lambda d:d.update(fps=30),
             lambda d:d.update(aafReferenceBinding={'private':'forbidden'}),
             lambda d:d['clips'][0].update(effects=[{'type':'photoGray','enabled':True}]),
             lambda d:d['clips'][1].update(volume=.5),
             lambda d:d['clips'][0].update(duration=1),
             lambda d:d['clips'][0].update(sourceIn=.1234),
             lambda d:d['clips'][1].update(assetId='v'),
             lambda d:d['tracks'][1].update(audioGainDb=2),
             lambda d:d['tracks'][1].update(muted=True),
             lambda d:d['clips'].append(copy.deepcopy(d['clips'][0]))):
            d=copy.deepcopy(p);mutate(d)
            with self.assertRaisesRegex(ReadFault,'AAF_EXPORT_SCOPE'):projection(d,'v','a')


if __name__=='__main__':unittest.main()
