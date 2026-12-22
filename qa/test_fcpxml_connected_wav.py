import unittest
from pathlib import Path
from fcpxml_import import import_fcpxml

FIXTURE=(Path(__file__).parent/'fixtures'/'fcpxml-connected-wav.fcpxml').read_text()
FILES={
    'v':{'id':'v','type':'video','name':'Source A.mp4','duration':1,'hasAudio':False},
    'a':{'id':'a','type':'audio','name':'Audio A.wav','duration':1,'hasAudio':True,'aafPcmSource':{'samples':48000},'sourceMetadata':{'audio':[{'channels':2}]}},
}

def parse(xml=FIXTURE,files=FILES):
    def read(id):
        assert id in files
        return files[id],Path('/only-existing')/files[id]['name']
    return import_fcpxml({'xml':xml,'assetIds':list(files)},read,lambda x:x)

class FCPXMLConnectedWAVTest(unittest.TestCase):
    def test_source_and_record_origins_are_independent(self):
        r=parse();p=r['project']
        self.assertEqual((r['cuts'],r['audioCuts']),(1,1))
        self.assertEqual([(x['kind'],x['trackId'],x['assetId'],x['start'],x['duration'],x['sourceIn'],x['volume']) for x in p['clips']],
            [('video','fcpxml-v1','v',.08,.52,.48,0),('audio','fcpxml-a1','a',.20,.24,.32,1)])
        self.assertEqual(r['warnings']['omittedRoles'],1)

    def test_unsupported_and_unrepresentable_not_silently_flattened(self):
        for source in (
            FIXTURE.replace('lane="-1"','lane="-2"'), FIXTURE.replace('215/25s','429/50s'),
            FIXTURE.replace('215/25s','211/25s'),FIXTURE.replace('duration="6/25s"','duration="1s"'),
            FIXTURE.replace('start="58/25s"','start="72/25s"'),
            FIXTURE.replace('version="1.10"','version="1.9"'),
            FIXTURE.replace('audioRate="48000"','audioRate="44100"'),
            FIXTURE.replace('audioChannels="2"','audioChannels="1"'),
            FIXTURE.replace('tcFormat="NDF"','tcFormat="NDF" audioLayout="surround"'),
            FIXTURE.replace('audioRole="dialogue"/>','audioRole="dialogue"><adjust-volume amount="-3dB"/></asset-clip>'),
            FIXTURE.replace('1/25s','1/30s').replace('15/25s','15/30s').replace('2/25s','2/30s')
                   .replace('90002/25s','108002/30s').replace('212/25s','252/30s').replace('13/25s','13/30s')
                   .replace('215/25s','253/30s').replace('58/25s','68/30s').replace('duration="6/25s"','duration="6/30s"')
                   .replace('offset="253/30s"','offset="254/30s"'),
        ):
            with self.subTest(source=source), self.assertRaises(ValueError):
                parse(source)
        with self.assertRaisesRegex(ValueError,'PCM16'):
            parse(files=FILES|{'a':FILES['a']|{'aafPcmSource':None}})
