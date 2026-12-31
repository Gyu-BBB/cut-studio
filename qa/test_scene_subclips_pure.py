"""Independent synthetic RGB hard-cut ordinals; no decoder or registry IO."""
import unittest
import scene_subclips as scenes


def frame(color):return bytes(color)*(64*36)


class SceneRanges(unittest.TestCase):
    def test_four_exact_hard_cut_scenes(self):
        rows=[frame((0,0,0))]*4+[frame((200,200,200))]*5+[frame((10,10,10))]*3+[frame((240,20,20))]*6
        self.assertEqual(scenes.ranges(b''.join(rows),18),[{'inFrame':0,'outFrame':4},{'inFrame':4,'outFrame':9},
            {'inFrame':9,'outFrame':12},{'inFrame':12,'outFrame':18}])

    def test_small_changes_no_cut_and_ambiguous_flash_refused(self):
        raw=b''.join(frame((x,x,x)) for x in range(8));self.assertEqual(scenes.ranges(raw,8),[])
        flash=frame((0,0,0))*3+frame((255,255,255))+frame((0,0,0))*3
        with self.assertRaises(ValueError):scenes.ranges(flash,7)
        first=frame((0,0,0))+frame((255,255,255))*3
        end=frame((0,0,0))*3+frame((255,255,255))
        for data in (first,end):
            with self.assertRaises(ValueError):scenes.ranges(data,4)

    def test_exact_threshold_and_bounded_refusals(self):
        low=frame((0,0,0))*2+frame((49,49,49))*2;self.assertEqual(scenes.ranges(low,4),[])
        threshold=frame((0,0,0))*2+frame((50,50,50))*2
        self.assertEqual(scenes.ranges(threshold,4),[{'inFrame':0,'outFrame':2},{'inFrame':2,'outFrame':4}])
        many=b''.join(frame((255*i,255*i,255*i))*2 for i in [0,1]*7)
        for data,count in ((many,28),(b'x',2),(b'',241),(b'',True)):
            with self.assertRaises(ValueError):scenes.ranges(data,count)

if __name__=='__main__':unittest.main()
