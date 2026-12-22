import unittest
from edl import df_frame, df_label, inspect_drop_frame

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

    def test_exact_label_writer_against_enumerated_nominal_clock(self):
        # Independently enumerate every valid label across 12 minutes, including
        # omitted numbers; never use production frame decoding as the oracle.
        ordinal=0
        for minute in range(12):
            for sec in range(60):
                for f in range(30):
                    if minute%10 and sec==0 and f<2:continue
                    self.assertEqual(df_label(ordinal),f'00:{minute:02}:{sec:02};{f:02}')
                    ordinal+=1
        self.assertEqual(df_label(107892),'01:00:00;00')
        self.assertEqual(df_label(2589407),'23:59:59;29')
        for invalid in (-1,2589408,1.5,True):
            with self.assertRaises(ValueError):df_label(invalid)

    def test_normalized_timing_copy_round_trip_preserves_exact_30000_over_1001(self):
        orig=(HEADER+'* CUT STUDIO FPS: 29.97\n* CUT STUDIO RECORD ORIGIN: 00:09:59:29\n'
              '* CUT STUDIO SOURCE ORIGIN: 00:00:59:29\n'
              +ROW.replace(';', ':').replace('001', '018', 1)+'\n* FROM CLIP NAME: original name\n'
              + '027 BL V C 00:59:59:29 01:00:00:00 00:59:59:29 01:00:00:00\n')
        first=inspect_drop_frame({'edl':orig})
        result=first['timingOnlyEdl']
        self.assertIn('FCM: DROP FRAME\r\n',result)
        self.assertIn('* CUT STUDIO FPS: 30000/1001',result)
        self.assertIn('* CUT STUDIO RECORD ORIGIN: 00:09:59;29',result)
        self.assertIn('* CUT STUDIO SOURCE ORIGIN: 00:00:59;29',result)
        self.assertIn('018  REEL V',result)
        self.assertIn('027  BL V',result)
        self.assertNotRegex(result,r'private source|original name|(?:FROM FILE|FROM CLIP NAME)')
        second=inspect_drop_frame({'edl':result})
        self.assertEqual(second['timingOnlyEdl'],result)
        self.assertEqual(second['rows'][-1]['recordFrames'],[107891,107892])
        fields=('reel','sourceFrames','recordFrames','frames')
        self.assertEqual([[r[f] for f in fields] for r in first['rows']],
                         [[r[f] for f in fields] for r in second['rows']])
        self.assertTrue(all(';' in label for r in second['rows'] for label in r['sourceLabels']+r['recordLabels']))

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
