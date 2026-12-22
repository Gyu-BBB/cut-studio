import unittest
from pathlib import Path
import edl


def asset(id_):return {'name':id_+'.mp4','type':'video','duration':3},Path(id_+'.mp4')


def fixture(fps):
    s=edl.tc_parse('01:00:00:00',fps);r=edl.tc_parse('10:00:00:00',fps)
    def row(event,reel,code,si,so,ri,ro):
        return f'{event} {reel} V {code} '+ ' '.join(edl.tc(t,fps) for t in (s+si,s+so,r+ri,r+ro))
    return '\n'.join([
        'TITLE: Dissolve','FCM: NON-DROP FRAME',f'* CUT STUDIO FPS: {fps}',
        '* CUT STUDIO SOURCE ORIGIN: 01:00:00:00','* CUT STUDIO RECORD ORIGIN: 10:00:00:00',
        row('001','CAM_A','C',2,10,0,8),'* FROM CLIP NAME: red.mp4',
        row('002','CAM_A','C',10,10,8,8),row('002','CAM_B','D 004',3,15,8,20),
        '* BLEND, DISSOLVE','* FROM CLIP NAME: red.mp4','* TO CLIP NAME: blue.mp4',
    ])


class DissolveTests(unittest.TestCase):
    def check(self, edl_text, fps=25):
        return edl.import_edl(dict(edl=edl_text,fps=fps,recordOrigin='10:00:00:00',
            sourceOrigin='01:00:00:00',assetIds=['red','blue']),asset,lambda p:p)

    def test_canonical_ndf_pairs_exact_across_rates(self):
        for fps in (24,25,30):
            with self.subTest(fps=fps):
                original=self.check(fixture(fps),fps)
                self.assertEqual(original['dissolves'],1)
                a,b=original['project']['clips']
                self.assertEqual([a['start'],a['duration'],a['sourceIn']],[0,12/fps,2/fps])
                self.assertEqual([b['start'],b['duration'],b['sourceIn']],[8/fps,12/fps,3/fps])
                self.assertEqual(b['transition'],{'kind':'dissolve','fromId':a['id'],'duration':4/fps})
                exported=edl.export_edl(original['project'],asset)
                normalize=lambda text:[' '.join(line.split()) for line in text.splitlines() if line.strip()]
                actual=normalize(exported['edl'])
                expected=normalize(fixture(fps))
                self.assertEqual([x for x in actual if x[0].isdigit()],[x for x in expected if x[0].isdigit()])
                copy=self.check(exported['edl'],fps)['project']
                self.assertEqual(copy['edlExchange'],original['project']['edlExchange'])
                self.assertEqual([c['duration'] for c in copy['clips']],[12/fps,12/fps])
                self.assertEqual(exported['omittedEffects'],0)

    def test_reject_false_pairs_or_missing_handles(self):
        base=fixture(25)
        for altered in (base.replace('D 004','D 013'),base.replace('002 CAM_A V C','003 CAM_A V C'),
                        base.replace('CAM_A V C 01:00:00:10','REELX V C 01:00:00:10'),
                        base.replace('TO CLIP NAME: blue.mp4','TO CLIP NAME: unknown.mp4')):
            with self.assertRaises(ValueError):self.check(altered)
        with self.assertRaisesRegex(ValueError,'여유'):
            edl.import_edl(dict(edl=base,fps=25,recordOrigin='10:00:00:00',sourceOrigin='01:00:00:00',assetIds=['red','blue']),
                lambda id_: ({**asset(id_)[0],'duration':.4 if id_=='red' else 3},asset(id_)[1]),lambda p:p)
