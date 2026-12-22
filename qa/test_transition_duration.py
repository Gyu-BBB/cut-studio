import unittest

from transitions import active_transition, normalize_transition


class TransitionDuration(unittest.TestCase):
    def test_shorter_than_overlap_is_explicit_and_stale_rejected(self):
        tr={'kind':'wipeLeft','fromId':'out','duration':.4,'overlapDuration':1}
        old={'id':'out','kind':'video','trackId':'v1','start':0,'duration':1.5}
        new={'id':'in','kind':'image','trackId':'v1','start':.5,'duration':1.5,'transition':tr}
        self.assertEqual(active_transition(new,[old,new]),tr)
        self.assertIsNone(active_transition(new,[dict(old,duration=1.45),new]))
        self.assertIsNone(active_transition(new,[old,dict(new,id='third'),new]))
        self.assertIsNone(normalize_transition(dict(tr,duration=1.4)))
        self.assertIsNone(normalize_transition(dict(tr,overlapDuration=[])))

    def test_legacy_exact_overlap(self):
        tr={'kind':'dipBlack','fromId':'out','duration':1}
        old={'id':'out','kind':'video','trackId':'v1','start':0,'duration':1.5}
        new={'id':'in','kind':'image','trackId':'v1','start':.5,'duration':1.5,'transition':tr}
        self.assertEqual(active_transition(new,[old,new]),tr)
        self.assertIsNone(active_transition(new,[dict(old,duration=1.45),new]))
