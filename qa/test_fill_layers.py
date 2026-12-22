import unittest
import fill_layers

class FillLayerTest(unittest.TestCase):
    def setUp(self):
        self.asset={'type':'image','width':1280,'height':720}
        self.doc={'version':1,'width':1280,'height':720,'mode':'gradient','first':'#123abc','second':'#456def','angle':45,'size':36,'opacity':.55}

    def test_known_native_values(self):
        for mode in ('solid','gradient','checker'):
            doc=dict(self.doc,mode=mode)
            self.assertIsNot(fill_layers.normalize(doc,self.asset),doc)
            self.assertEqual(fill_layers.normalize(doc,self.asset),doc)

    def test_reject_invalid_records(self):
        for patch in ({'mode':'image.jpg'},{'first':'url(test)'},{'angle':360},{'size':1},
                      {'opacity':True},{'opacity':float('nan')},{'width':1920},{'script':'opaque'}):
            with self.subTest(patch=patch),self.assertRaises(ValueError):
                fill_layers.normalize(dict(self.doc,**patch),self.asset)
