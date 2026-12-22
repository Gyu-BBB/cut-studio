from pathlib import Path
from unittest import TestCase
from kdenlive_effect_stack import ERROR, MAX_XML, parse

XML=(Path(__file__).parent/'fixtures/kdenlive-effect-stack-fixed.xml').read_text()

class KdenliveStackTest(TestCase):
    def test_order_from_serializer_and_source_time_ignored(self):
        self.assertEqual(parse({'xml':XML}),{'name':'QA fixed flip and channel swap','effects':[
            {'type':'mirrorHorizontal','enabled':True},
            {'type':'rgbChannelRoute','enabled':True,'fromRed':2,'fromGreen':1,'fromBlue':0},
            {'type':'mirrorVertical','enabled':True}]})

    def test_no_partial_or_animated_mapping(self):
        for bad in [
            XML.replace('avfilter.vflip','unknown.binary'),
            XML.replace('avfilter.vflip"/>','avfilter.vflip"><property name="disable">1</property></effect>'),
            XML.replace('name="av.rb">1','name="av.rb">.5'),
            XML.replace('name="av.rb">1','name="av.rb">0=1;50=0'),
            XML.replace('name="av.rb">1','name="av.rb">0'),
            XML.replace('name="av.rr">0','name="av.rr">1'),
            XML.replace('name="av.rb"','name="av.rr"'),
            XML.replace(' parentIn="83"', ' parentIn="0" type="customAudio"'),
            XML.replace(' parentIn="83"',' xmlns="https://attacker.invalid"'),
            XML.replace(' parentIn="83"',' parentIn="83" extra="file:///etc/hosts"'),
            XML+'\0',
            '<!DOCTYPE effectgroup [<!ENTITY test SYSTEM "file:///etc/hosts">]>'+XML,
            '<?xml-stylesheet type="text/xsl" href="https://example.test/"?>'+XML,
            XML+' '*MAX_XML,
        ]:
            with self.subTest(bad=bad[:100]),self.assertRaisesRegex(ValueError,ERROR):
                parse({'xml':bad})

    def test_threshold_constant_and_explicit_invert(self):
        threshold='<effect id="threshold"><property name="midpoint">0=128</property><property name="use_alpha">1</property></effect>'
        mixed=XML.replace('<effect id="avfilter.vflip"/>',threshold)
        self.assertEqual(parse({'xml':mixed})['effects'][-1],{'type':'binaryThreshold','enabled':True,
                         'binCut':128,'binAlpha':True,'binInvert':False})
        explicit=threshold.replace('0=128','132').replace('</effect>','<property name="invert">1</property></effect>')
        self.assertEqual(parse({'xml':XML.replace('<effect id="avfilter.vflip"/>',explicit)})['effects'][-1],
                         {'type':'binaryThreshold','enabled':True,'binCut':132,'binAlpha':True,'binInvert':True})
        for bad in ('0=128;4=132','4=128','128.0','256','-1','00','0|=128'):
            with self.subTest(bad=bad),self.assertRaisesRegex(ValueError,ERROR):
                parse({'xml':mixed.replace('0=128',bad)})
        for bad in [threshold.replace('>1</property>','>true</property>'),
                    threshold.replace('name="use_alpha"', 'name="file"'),
                    threshold.replace('name="use_alpha"', 'name="midpoint"')]:
            with self.assertRaisesRegex(ValueError,ERROR):
                parse({'xml':XML.replace('<effect id="avfilter.vflip"/>',bad)})

    def test_parameterless_stock_greyscale_roundtrip(self):
        from kdenlive_effect_stack import write
        expected={'name':'Neutral grey','effects':[{'type':'photoGray','enabled':True}]}
        xml=write({'purpose':'visual',**expected})
        self.assertIn('<effect id="greyscale" />',xml)
        self.assertEqual(parse({'xml':xml}),expected)
        for bad in ('<effect id="grayscale" />',
                    '<effect id="greyscale"><property name="level">0=1</property></effect>',
                    '<effect id="greyscale" disable="1" />'):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                parse({'xml':xml.replace('<effect id="greyscale" />',bad)})
        with self.assertRaises(ValueError):
            write({'purpose':'visual',**expected,'effects':[{'type':'photoGray','enabled':False}]})

    def test_static_stock_volume_has_no_visual_or_timing_patch(self):
        def stack(level, extra=''):
            return '<effectgroup id="Volume preset" type="customAudio" parentIn="27"><effect id="volume"><property name="level">'+level+'</property>'+extra+'</effect></effectgroup>'
        result=parse({'xml':stack('0=-6.25')})
        self.assertEqual(set(result),{'name','volume','decibels'})
        self.assertAlmostEqual(result['volume'],10**(-6.25/20))
        self.assertEqual(result['decibels'],-6.25)
        for level in ('0=-6;5=-3','27=-6','-36.1','6.001','normalize','3dB','1e-2','NaN'):
            with self.subTest(level=level),self.assertRaisesRegex(ValueError,ERROR):
                parse({'xml':stack(level)})
        for bad in (stack('3').replace(' type="customAudio"',''),stack('-6','<property name="channel_mask">1</property>'),
                    stack('-6').replace('</effectgroup>','<effect id="volume"/></effectgroup>')):
            with self.assertRaisesRegex(ValueError,ERROR):
                parse({'xml':bad})

    def test_write_reimports_exact_known_visual_order_and_omits_only_nonstack(self):
        from kdenlive_effect_stack import write
        expected=parse({'xml':XML})
        expected['name']='Swept colors & "green"'
        expected['effects'].append({'type':'binaryThreshold','enabled':True,'binCut':128,'binAlpha':True,'binInvert':True})
        request={'purpose':'visual',**expected}
        output=write(request)
        self.assertIn('parentIn="0"',output)
        self.assertIn('0=128',output)
        self.assertIn('&amp;',output)
        self.assertEqual(parse({'xml':output}),expected)
        for bad in [[], [{'type':'gaussianBlur'}], [{'type':'mirrorHorizontal','enabled':False}],
                    [{'type':'mirrorVertical','animation':'0=1'}], [{'type':'rgbChannelRoute','fromRed':True}],
                    [{'type':'binaryThreshold','binCut':-1}]]:
            with self.assertRaisesRegex(ValueError,"지원하지 않거나"):write({**request,'effects':bad})
        with self.assertRaisesRegex(ValueError,"지원하지 않거나"):write({**request,'path':'/tmp/out.xml'})

    def test_write_static_volume_roundtrip_to_eight_decimal_db(self):
        from kdenlive_effect_stack import write
        for gain in (1,.5,.74,10**(-36/20),10**(6/20),10**(3/20)):
            xml=write({'purpose':'audio','name':'Gain','volume':gain})
            self.assertIn('type="customAudio"',xml)
            self.assertLess(abs(parse({'xml':xml})['volume']-gain),2e-9)
        for bad in (True,0,-1,2,float('nan'),float('inf')):
            with self.assertRaisesRegex(ValueError,"지원하지 않거나"):write({'purpose':'audio','name':'Gain','volume':bad})
