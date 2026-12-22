import io
import json
import unittest
import image_sequence_import as seq

def manifest(names, fps=24, sizes=None):
    sizes=sizes or [2]*len(names)
    raw=json.dumps({'fps':fps,'frames':[{'name':name,'bytes':size} for name,size in zip(names,sizes)]}).encode()
    return io.BytesIO(len(raw).to_bytes(4,'big')+raw), len(raw)+4+sum(sizes)

class Manifest(unittest.TestCase):
    def test_sort_indices_and_numeric_basename(self):
        self.assertEqual(seq.read_manifest(*manifest(['장면_003.PNG','장면_001.png','장면_002.png'])),
            (24,'장면','png',[(3,2),(1,2),(2,2)]))
        self.assertEqual(seq.read_manifest(*manifest(['0000.jpeg','0001.jpg']))[2],'jpeg')

    def test_reject_gaps_and_duplicate_numbers(self):
        for names in (['a1.png','a3.png'],['a1.png','a01.png']):
            with self.subTest(names=names),self.assertRaisesRegex(ValueError,seq.GAP):
                seq.read_manifest(*manifest(names))

    def test_reject_paths_invalid_fields_excess_or_mixed_inputs(self):
        for names in (['../a1.png','../a2.png'],['/a1.png','/a2.png'],
                      ['dir\\a1.png','dir\\a2.png'],['a1.png','a2.jpg'],['a1.png','b2.png']):
            with self.subTest(names=names),self.assertRaises(ValueError):
                seq.read_manifest(*manifest(names))
        for rate in (23.976, True, '24'):
            with self.assertRaises(ValueError):seq.read_manifest(*manifest(['a1.png','a2.png'],rate))
        with self.assertRaises(ValueError):seq.read_manifest(*manifest(['a1.png','a2.png'],sizes=[1,seq.MAX_FRAME+1]))
        data,n=manifest(['a1.png','a2.png'])
        with self.assertRaises(ValueError):seq.read_manifest(data,n-1)
