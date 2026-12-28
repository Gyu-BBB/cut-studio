import unittest,struct
import bin_audio_extract as x

class BinAudioExtractQA(unittest.TestCase):
    def test_request(self):
        for fps in (24,25,30,50,60):
            base={'assetId':'a'*32,'fps':fps,'startFrame':3,'frameCount':7}
            self.assertEqual(x.request(base,False),(3*48000//fps,7*48000//fps))
            self.assertEqual(x.request({**base,'approve':True,'digest':'a'*64,'operationId':'b'*32},True),x.request(base,False))
            for raw in ({**base,'fps':True},{**base,'startFrame':-1},{**base,'frameCount':1000},{**base,'assetId':'../x'},
                        {**base,'startFrame':.5},{**base,'path':'file'},{**base,'approve':True}):
                with self.assertRaises(ValueError):x.request(raw,False)
            with self.assertRaises(ValueError):x.request({**base,'approve':False,'digest':'a'*64,'operationId':'b'*32},True)
    def test_pcm_wav(self):
        for ch in (1,2):
            pcm=struct.pack('<'+'h'*ch,*range(ch))*10
            data=x.wav(pcm,ch)
            self.assertEqual(data[44:],pcm)
            self.assertEqual(struct.unpack('<HHIIHH',data[20:36]),(1,ch,48000,48000*2*ch,2*ch,16))
    def test_packet_clock(self):
        x.packet_clock({'packets':[{'pts':0,'duration':10},{'pts':10,'duration':8}]},18)
        for bad in ([],[{'pts':1,'duration':18}],[{'pts':0,'duration':10},{'pts':11,'duration':7}],
                    [{'pts':0,'duration':20}],[{'pts':0,'duration':17}],[{'pts':0,'duration':18,'x':0}]):
            with self.assertRaises(ValueError):x.packet_clock({'packets':bad},18)

    def test_one_use(self):
        x.PENDING.clear()
        try:
            ident=x.offer('digest',now=1,create=lambda:'a'*32)
            x.consume(ident,'digest',now=2)
            with self.assertRaises(ValueError):x.consume(ident,'digest',now=2)
            ident=x.offer('digest',now=1,create=lambda:'b'*32)
            with self.assertRaises(ValueError):x.consume(ident,'wrong',now=2)
            with self.assertRaises(ValueError):x.consume(ident,'digest',now=2)
            ident=x.offer('digest',now=1,create=lambda:'c'*32)
            with self.assertRaises(ValueError):x.consume(ident,'digest',now=121)
        finally:x.PENDING.clear()
    def test_recovery_refuses_before_path(self):
        class NeverPath:
            def __fspath__(self):
                raise AssertionError('read attempted before completed operation')
        x.COMPLETE.clear()
        for request in ({'assetId':'a'*32,'approve':True},{'assetId':'a'*32,'approve':False},
                        {'assetId':'../x','approve':True},{'assetId':'a'*32,'approve':True,'path':'x'}):
            with self.assertRaises(ValueError):x.recover(request,NeverPath())
