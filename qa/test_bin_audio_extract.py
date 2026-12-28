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

    def test_aac_lc_stream(self):
        import copy
        video={'codec_type':'video','width':320,'height':180}
        fmt={'tags':{'major_brand':'qt  '}}
        for ch in (1,2):
            audio={'codec_type':'audio','codec_name':'aac','profile':'LC','sample_fmt':'fltp','sample_rate':'48000',
                   'time_base':'1/48000','start_pts':0,'duration_ts':96000,'channels':ch,'index':1,'bits_per_sample':0,
                   'channel_layout':'mono' if ch==1 else 'stereo'}
            info={'streams':[video,audio],'format':fmt}
            self.assertEqual(x.stream_count(info,video),(96000,ch,1,'aac'))
            for bad in ({'profile':'HE-AAC'},{'profile':'Main'},{'sample_rate':'44100'},{'start_pts':1024},
                        {'channels':6},{'channel_layout':'unknown'},{'time_base':'1/1000'},{'side_data_list':[{}]}):
                changed=copy.deepcopy(info);changed['streams'][1].update(bad)
                with self.assertRaises(ValueError):x.stream_count(changed,video)
            pcm=copy.deepcopy(info);pcm['streams'][1].update(codec_name='pcm_s16le',bits_per_sample=16)
            self.assertEqual(x.stream_count(pcm,video),(96000,ch,1,'pcm_s16le'))

    def test_aac_priming_packet_clock(self):
        import copy
        skip={'side_data_type':'Skip Samples','skip_samples':1024,'discard_padding':0,'skip_reason':0,'discard_reason':0}
        lead={'pts':-1024,'duration':1024,'side_data_list':[skip]}
        packets=[lead]+[{'pts':i,'duration':min(1024,96000-i)} for i in range(0,96000,1024)]
        self.assertEqual(x.aac_packet_clock({'packets':packets},96000),96256)
        full=[lead,{'pts':0,'duration':1024}]
        self.assertEqual(x.aac_packet_clock({'packets':full},1024),1024)
        mutations=[
            (0,{'pts':0}),(0,{'duration':512}),(0,{'side_data_list':[]}),
            (0,{'side_data_list':[{**skip,'skip_samples':512}]}),
            (0,{'side_data_list':[{**skip,'discard_padding':256}]}),
            (0,{'side_data_list':[{**skip,'skip_reason':False}]}),
            (1,{'pts':1}),(1,{'duration':512}),(1,{'side_data_list':[skip]}),
            (-1,{'duration':1024}),(-1,{'pts':packets[-1]['pts']+1}),
        ]
        for idx,change in mutations:
            bad=copy.deepcopy(packets);bad[idx].update(change)
            with self.assertRaises(ValueError):x.aac_packet_clock({'packets':bad},96000)
        for bad in ([],packets[1:],packets[:-1],packets+[{'pts':96000,'duration':1}]):
            with self.assertRaises(ValueError):x.aac_packet_clock({'packets':bad},96000)
        oversized=[lead]+[{'pts':i,'duration':min(1024,x.MAX_SAMPLES-i)} for i in range(0,x.MAX_SAMPLES,1024)]
        with self.assertRaises(ValueError):x.aac_packet_clock({'packets':oversized},x.MAX_SAMPLES)

    def test_aac_decoded_prefix(self):
        for ch in (1,2):
            declared=bytes(i%251 for i in range(96000*2*ch))
            padded=declared+b'\x9a'*(256*2*ch)
            self.assertEqual(x.decoded_prefix(declared,96000,ch,96256),declared)
            self.assertEqual(x.decoded_prefix(padded,96000,ch,96256),declared)
            for invalid in (declared[:-2],declared+b'\0'*(2*ch),padded+b'\0'*(2*ch)):
                with self.assertRaises(ValueError):x.decoded_prefix(invalid,96000,ch,96256)
