import json
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

import vfr_predecessor as vfr


class HeldFramePredecessor(unittest.TestCase):
    def fixture(self, times, codec='h264', origin='0'):
        return {'streams':[{'codec_name':codec,'start_time':origin}],
                'format':{'start_time':'0','format_name':'mov,mp4,m4a,3gp,3g2,mj2'},
                'frames':[{'best_effort_timestamp_time':str(t)} for t in times]}

    def test_only_missing_bracketed_predecessors_change_seek(self):
        self.assertAlmostEqual(vfr.observed_seek(self.fixture([298.85,298.9,299.6,299.8]),299+10/30,.25),298.898)
        for times,at in [([298.9,299.6,299.8],299.6),([298.9,299.6,299.8],299.7),([298.9,299.1],299.333),
            ([299.6,299.8],299.333),([298.9,299.8,299.6],299.333),([298.9,298.9,299.8],299.333),
            ([295.9,299.6],299.333),([298.9,float('nan')],299.333)]:
            with self.subTest(times=times,at=at):
                self.assertIsNone(vfr.observed_seek(self.fixture(times),at,.25))
        self.assertIsNone(vfr.observed_seek(self.fixture([298.9,299.6],codec='hevc'),299.333,.25))
        self.assertIsNone(vfr.observed_seek(self.fixture([298.9,299.6],origin='.01'),299.333,.25))
        self.assertIsNone(vfr.observed_seek([],299.333,.25))

    def test_decoded_query_is_bounded_and_cached(self):
        obs=vfr.PredecessorProbes('ffprobe')
        result=Mock(stdout=json.dumps(self.fixture([0,2,2.8])).encode(),stderr=b'')
        with patch('vfr_predecessor.subprocess.run',return_value=result) as run:
            opts=['-protocol_whitelist','file','-f','mov']
            src=Path('fixture.mp4')
            self.assertAlmostEqual(obs.seek(src,2.4,.25,opts),1.998)
            self.assertAlmostEqual(obs.seek(src,2.4,.25,opts),1.998)
            self.assertIsNone(obs.seek(src.with_suffix('.mkv'),2.4,.25,opts))
            self.assertEqual(run.call_count,1)
            self.assertIn('2.400000%+#512',run.call_args.args[0])
            self.assertIn('best_effort_timestamp_time',run.call_args.args[0][-4])
            self.assertLessEqual(run.call_args.kwargs['timeout'],1.5)
            obs.elapsed=5
            self.assertIsNone(obs.seek(src,2.5,.25,opts))
            self.assertEqual(run.call_count,1)
