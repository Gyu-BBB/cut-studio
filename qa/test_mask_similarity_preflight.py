import unittest
from unittest.mock import patch

import mask_similarity as similarity
from mask_tracking import TrackingFailure


class SimilarityPreflight(unittest.TestCase):
    @patch('mask_similarity.subprocess.run')
    def test_no_decode_or_fake_sample_for_unsupported_seed(self, run):
        for x,w,h,source,reason in [
            (.5,.05,.05,(160,120),'seedResolution'),
            (.5,.05,.05,(320,240),'seedResolution'),
            (.0,.4,.23,(320,240),'seedBoundary'),
        ]:
            with self.subTest(reason=reason),self.assertRaises(TrackingFailure) as refused:
                similarity.track('ffmpeg','never-open.mp4',[],0,1,x,.5,w,h,4/3,source_size=source)
            self.assertEqual(refused.exception.payload(),{'error':similarity.FAIL,
                         'trackingFailure':{'reason':reason,'phase':'preflight','sample':None}})
        run.assert_not_called()
