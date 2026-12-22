import copy
import unittest

from multicam_timecode import alignment, contiguous_frames, start_frame


class MulticamTimecodeTests(unittest.TestCase):
    def test_non_drop_integer_labels(self):
        self.assertEqual(start_frame('01:00:00:23',24),86423)
        self.assertEqual(start_frame('10:11:12:06',30),1100166)
        for bad in ['01:00:00;00','24:00:00:00','00:00:00:30','00:99:00:00',None]:
            self.assertIsNone(start_frame(bad,30))

    def test_frame_clock_is_complete(self):
        info={'streams':[{'avg_frame_rate':'30/1','r_frame_rate':'30/1','start_pts':0,'time_base':'1/15360'}],
           'packets':[{'pts':p,'duration':512} for p in (0,1024,512)]}
        self.assertEqual(contiguous_frames(info,30),3) # B-frame decode order
        for suffix, value in [('pts',1024),('pts',2048),('duration',256),('duration',None)]:
            invalid=copy.deepcopy(info);invalid['packets'][-1][suffix]=value
            self.assertIsNone(contiguous_frames(invalid,30))
        info['streams'][0]['avg_frame_rate']='30000/1001'
        self.assertIsNone(contiguous_frames(info,30))

    def test_half_open_common_interval_and_no_wrap(self):
        self.assertEqual(alignment([132,130,134],[8,8,5],30),
          {'ok':True,'offsetFrames':[2,4,0],'sourceEndFrames':[8,8,5],'commonStartFrame':134})
        self.assertEqual(alignment([0,3],[3,5],30),{'ok':False,'reason':'tcNoOverlap'})
        self.assertEqual(alignment([24*3600*30-2,0],[3,9],30),{'ok':False,'reason':'tcUnsupported'})


if __name__=='__main__':
    unittest.main()
