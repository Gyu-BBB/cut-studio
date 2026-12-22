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
