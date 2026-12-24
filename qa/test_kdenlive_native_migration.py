"""Data-only QA: actual Cut Studio OTIO code, metadata witnesses, no host."""
import copy
from hashlib import sha256
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from qa import kdenlive_native_migration as migration
import otio_export
import otio_import

ROOT = Path('/private/tmp/cut-kden-migration-fixture')
TEMPLATE = os.environ.get('CUT_STUDIO_QA_KDENLIVE_EMPTY_TEMPLATE')


def witness():
    sources=migration.fixture_sources(ROOT)
    refs={aid:(dict(id=aid, name=source.name, type='video', duration=.4, width=1280,
                    height=720, hasAudio=False), source) for aid,source in sources.items()}
    from server import validate
    def probe(path):
        if path not in sources.values():
            raise AssertionError('unexpected media lookup')
        return {'streams':[{'codec_type':'video','codec_name':'h264','width':1280,'height':720,
                            'avg_frame_rate':'30/1','r_frame_rate':'30/1','nb_frames':'12',
                            'sample_aspect_ratio':'1:1','field_order':'progressive','start_time':'0.000000'}]}
    return refs, probe, lambda p:validate(p, isolated_assets=refs)


class KdenliveMigrationPure(unittest.TestCase):
    def test_integer_clocks(self):
        for i in range(121):
            self.assertEqual(migration.frame(migration.clock(i)),i)
        for bad in ('00:00:00.032','00:00:00.034','00:00:01.001','1','00:01:00.000'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                migration.frame(bad)

    def test_native_export_and_import_clock_parity(self):
        refs,probe,validate=witness()
        text,project=migration.export_and_preview(ROOT,refs.__getitem__,probe,validate)
        self.assertEqual(migration.authored_rows(project),migration.CUTS)
        children=json.loads(text)['tracks']['children'][0]['children']
        self.assertEqual([row['OTIO_SCHEMA'] for row in children],
                         ['Gap.1','Clip.2','Gap.1','Clip.2','Clip.2'])
        self.assertEqual([row['source_range']['duration']['value'] for row in children],[3,4,3,3,2])

    def test_wrong_paths_clocks_effect_and_trailing_gap_refused(self):
        refs,probe,validate=witness()
        wrong=copy.deepcopy(refs)
        wrong['red']=(refs['red'][0],Path('/tmp/unrelated.mp4'))
        with self.assertRaises(ValueError):
            migration.export_and_preview(ROOT,wrong.__getitem__,probe,validate)
        def badprobe(path):
            row=probe(path);row['streams'][0]['nb_frames']='13';return row
        with self.assertRaises(ValueError):
            migration.export_and_preview(ROOT,refs.__getitem__,badprobe,validate)
        original=validate(migration.raw_fixture(ROOT))
        original['clips'][0]['brightness']=.1
        with self.assertRaises(ValueError):
            otio_export.export_otio(original,refs.__getitem__,probe)
        text,_=migration.export_and_preview(ROOT,refs.__getitem__,probe,validate)
        raw=json.loads(text);children=raw['tracks']['children'][0]['children'];children.append(children[0])
        with self.assertRaises(ValueError):
            otio_import.preview({'otio':json.dumps(raw),'assetIds':list(refs),'fps':30,
                                 'width':1280,'height':720},refs.__getitem__,probe,validate)
        for bad in ('/tmp/cut-kden-migration-fixture','/private/tmp/other','/private/tmp/cut-kden-migration-fixture/../foo'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                migration.fixture_sources(bad)
        with self.assertRaises(ValueError):
            migration.pinned_template(b'<mlt/>')

    @unittest.skipUnless(TEMPLATE,'explicit existing empty template required')
    def test_exact_local_template_native_projection(self):
        # Owned app-generated blank template, exact pinned bytes; no host reads.
        template=Path(TEMPLATE).read_bytes()
        self.assertEqual(sha256(template).hexdigest(),migration.TEMPLATE_SHA256)
        refs,probe,validate=witness()
        text,project=migration.export_and_preview(ROOT,refs.__getitem__,probe,validate)
        document=migration.build_native(template,ROOT,project)
        self.assertEqual(migration.readback(document,ROOT),migration.CUTS)
        self.assertEqual(Path(TEMPLATE).read_bytes(),template)
        for mutation in ('gap','trim','source','extra-lane','rate'):
            root=ET.fromstring(document)
            if mutation=='gap':
                root.find("playlist[@id='playlist4']/blank").set('length',migration.clock(4))
            elif mutation=='trim':
                root.find("playlist[@id='playlist4']/entry").set('in',migration.clock(3))
            elif mutation=='source':
                root.find("chain[@id='red_video']/property[@name='resource']").text='/tmp/unrelated.mp4'
            elif mutation=='extra-lane':
                ET.SubElement(root.find("playlist[@id='playlist6']"),'blank',length=migration.clock(1))
            else:
                root.find('profile').set('frame_rate_num','25')
            with self.subTest(mutation=mutation),self.assertRaises(ValueError):
                migration.readback(ET.tostring(root),ROOT)
        with self.assertRaises(ValueError):
            migration.build_native(template+b' ',ROOT,project)
        project['clips'][0]['brightness']=.2
        with self.assertRaises(ValueError):
            migration.build_native(template,ROOT,project)
