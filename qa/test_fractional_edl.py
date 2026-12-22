import unittest

import edl
import fractional_edl as editing


class NativeEdl(unittest.TestCase):
    def test_independently_count_labels_at_drop_boundaries(self):
        index=0
        for minute in range(11):
            for sec in range(60):
                for frame in range(30):
                    if minute%10 and sec==0 and frame<2:
                        continue
                    expected=f'00:{minute:02}:{sec:02};{frame:02}'
                    self.assertEqual(editing.df_label(index),expected)
                    index+=1
        self.assertEqual(editing.df_label(24*6*17982-1),'23:59:59;29')
        with self.assertRaises(ValueError):editing.df_label(24*6*17982)

    def test_strict_profile_and_plain_cut_rows(self):
        data='TITLE: synthetic\nFCM: DROP FRAME\n001 CAMERA V C 00:00:00;03 00:00:00;05 00:00:59;28 00:01:00;02'
        reel,first,cuts,source=editing.composition(data)
        self.assertEqual((reel,first,len(cuts),source),('CAMERA',edl.df_frame('00:00:59;28'),1,None))
        for other in ('* UNKNOWN: unsupported','* FROM FILE: file:///tmp/test','* CUT STUDIO FPS: 30',
                      '* CUT STUDIO RECORD ORIGIN: 00:00:59;29'):
            with self.subTest(other=other),self.assertRaises(ValueError):
                editing.composition(data+'\n'+other)
        for name in ('BLACK','BL'):
            with self.assertRaises(ValueError):editing.composition(data.replace('CAMERA',name))


    def test_multi_reel_scan_all_four_and_refuse_ambiguous_clocks(self):
        body='FCM: DROP FRAME\n'+''.join(
            f'{i+1:03} CAM{i+1} V C 00:00:00;00 00:00:00;01 00:00:00;{i:02} 00:00:00;{i+1:02}\n'
            for i in range(4))
        scan=editing.scan({'edl':body})
        self.assertEqual(scan,{'reels':['CAM1','CAM2','CAM3','CAM4'],'startTimecode':'00:00:00;00',
                               'cuts':4,'declaredClocks':{}})
        for tail in ('005 CAM5 V C 00:00:00;00 00:00:00;01 00:00:00;04 00:00:00;05',
                     '* CUT STUDIO REEL CAM1 ORIGIN: 00:00:00;00',
                     '* CUT STUDIO SOURCE ORIGIN: 00:00:00;00',
                     '* CUT STUDIO REEL CAM5 ORIGIN: 00:00:00;00'):
            with self.subTest(tail=tail),self.assertRaises(ValueError):
                editing.scan({'edl':body+tail})
        with self.assertRaises(ValueError):
            editing.composition(body)
