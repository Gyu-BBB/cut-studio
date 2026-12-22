import unittest
from edl import df_frame, inspect_drop_frame

HEADER='TITLE: private source\nFCM: DROP FRAME\n'
ROW='001 REEL V C 00:00:59;29 00:01:00;02 00:09:59;29 00:10:00;00'

class DropFrameInspection(unittest.TestCase):
    def test_minute_and_tenth_boundary(self):
        pairs=[('00:00:59;29',1799),('00:01:00;02',1800),
               ('00:09:59;29',17981),('00:10:00;00',17982),
               ('01:00:00;00',107892),('23:59:59;29',2589407)]
        for label,expected in pairs:
            self.assertEqual(df_frame(label),expected)
        got=inspect_drop_frame({'edl':HEADER+ROW+'\n* FROM FILE: /unused/sensitive-path.mov'})
        self.assertEqual(got['rows'][0],{'line':3,'reel':'REEL',
                         'sourceLabels':['00:00:59;29','00:01:00;02'],'recordLabels':['00:09:59;29','00:10:00;00'],
                         'sourceFrames':[1799,1800],'recordFrames':[17981,17982],'frames':1})
        self.assertFalse('sensitive' in str(got) or 'private source' in str(got))
        self.assertEqual(inspect_drop_frame({'edl':HEADER+ROW.replace(';',':')})['rows'][0]['frames'],1)

    def test_reject_entire_report(self):
        for text in [
            ROW.replace('00:01:00;02','00:01:00;00'),ROW.replace('00:01:00;02','00:01:00:02'),
            ROW.replace('00:01:00;02','00:01:00;03'),ROW.replace(' V C ',' A C '),
            ROW.replace(' V C ',' V D 002 '),ROW.replace(' V C ',' V2 C '),
            '* CUT STUDIO FPS: 59.94\n'+ROW,ROW+'\n'+ROW.replace('001','002',1),
            ROW+'\n'+ROW.replace('001','002',1).replace(';',':'),
            '* CUT STUDIO RECORD ORIGIN: 00:00:00:00\n'+ROW,
        ]:
            with self.subTest(text=text),self.assertRaises(ValueError):
                inspect_drop_frame({'edl':HEADER+text})
        with self.assertRaises(ValueError):
            inspect_drop_frame({'edl':HEADER.replace('DROP FRAME','NON-DROP FRAME')+ROW})
