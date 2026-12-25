"""Read-only fixture timeline oracle, independent of the bridge clock reader.

A marker schedule is a prediction, not a native host render observation.
"""
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
import os
import unittest
import xml.etree.ElementTree as ET

from qa import kdenlive_native_migration as bridge
from qa import guarded_kdenlive_native_verify as verification
from qa.test_kdenlive_native_migration import ROOT, TEMPLATE, witness

EXPECTED = (
    ('black', None), ('black', None), ('black', None),
    ('red', 288), ('red', 384), ('red', 480), ('red', 576),
    ('black', None), ('black', None), ('black', None),
    ('blue', 192), ('blue', 288), ('blue', 384),
    ('red', 768), ('red', 864),
)


def predicted_schedule(data, root):
    # Strict bridge readback first; separate independently authored per-frame
    # oracle does not use bridge.CUTS, bridge.clock or bridge.frame.
    bridge.readback(data, root)
    tree = ET.fromstring(data)
    def require(ok):
        if not ok:
            raise ValueError('unexpected fixed fixture pixel schedule')
    def prop(node, key):
        values = node.findall(f"property[@name='{key}']")
        require(len(values) == 1)
        return values[0].text
    def tick(clock):
        require(clock.startswith('00:00:'))
        seconds = Decimal(clock[6:])
        result = int((seconds * 30).to_integral_value(rounding=ROUND_HALF_UP))
        require(abs(Decimal(result) / 30 - seconds) <= Decimal('.0005'))
        return result

    black = tree.find("producer[@id='producer1']")
    require(prop(black, 'resource') == 'black' and prop(black, 'mlt_service') == 'color')
    track = tree.find("tractor[@id='tractor2']")
    require(tick(track.get('out')) == 14 and tick(track.get('in')) == 0)
    require([n.attrib for n in track.findall('track')] == [
        {'hide': 'audio', 'producer': 'playlist4'},
        {'hide': 'audio', 'producer': 'playlist5'},
    ] and not track.findall('filter') and not track.findall('transition'))
    seq = tree.find(f"tractor[@id='{bridge.SEQUENCE}']")
    require([n.attrib for n in seq.findall('track')] == [
        {'producer': name} for name in ('producer1','tractor0','tractor1','tractor2','tractor3')
    ])
    # The black background and the stock composite route, not a title or
    # transition, are expected to be present behind all source intervals.
    for i in (2, 3):
        trans = seq.find(f"transition[@id='transition{i}']")
        require(prop(trans, 'a_track') == '0' and prop(trans, 'b_track') == str(i+1)
                and prop(trans, 'mlt_service') == 'qtblend'
                and prop(trans, 'always_active') == '1')
    schedule = []
    for child in tree.find("playlist[@id='playlist4']"):
        if child.tag == 'blank':
            schedule.extend([('black', None)] * tick(child.get('length')))
        else:
            source = child.get('producer').removesuffix('_video')
            chain = tree.find(f"chain[@id='{source}_video']")
            require(prop(chain, 'resource') == str(Path(root) / (source + '.mp4'))
                    and prop(chain, 'set.test_audio') == '1'
                    and prop(chain, 'set.test_image') == '0'
                    and prop(chain, 'eof') == 'pause')
            schedule.extend((source, 96 + 96 * frame)
                            for frame in range(tick(child.get('in')), tick(child.get('out'))+1))
    require(tuple(schedule) == EXPECTED)
    return tuple(schedule)


class NativeMarkerSchedule(unittest.TestCase):
    @unittest.skipUnless(TEMPLATE, 'exact blank template required')
    def test_schedule_and_route_mutations(self):
        refs,probe,validate=witness()
        _, project = bridge.export_and_preview(ROOT,refs.__getitem__,probe,validate)
        native=bridge.build_native(Path(TEMPLATE).read_bytes(),ROOT,project)
        self.assertEqual(predicted_schedule(native,ROOT),EXPECTED)
        for path,attr,value in (
            ("producer[@id='producer1']/property[@name='resource']",None,'white'),
            ("tractor[@id='tractor2']/track",'hide','video'),
            ("tractor[@id='tractor2']",'out','00:00:00.433'),
            ("chain[@id='red_video']/property[@name='set.test_image']",None,'1'),
            (f"tractor[@id='{bridge.SEQUENCE}']/transition[@id='transition2']/property[@name='b_track']",None,'4'),
            ("playlist[@id='playlist4']/entry",'in','00:00:00.100'),
            ("playlist[@id='playlist4']/blank",'length','00:00:00.067'),
        ):
            t=ET.fromstring(native)
            node=t.find(path)
            if attr is None: node.text=value
            else: node.set(attr,value)
            with self.subTest(path=path),self.assertRaises(ValueError):
                predicted_schedule(ET.tostring(t),ROOT)

    @unittest.skipUnless(TEMPLATE and os.getenv('CUT_STUDIO_QA_KDENLIVE_RETAINED_ROOT'),
                         'explicit exact retained synthetic fixture paths required')
    def test_retain_exact_pinned_source_and_project_parity(self):
        root=Path(os.environ['CUT_STUDIO_QA_KDENLIVE_RETAINED_ROOT'])
        pins=[os.environ['CUT_STUDIO_QA_KDENLIVE_RETAINED_'+key] for key in
              ('RED','BLUE','WITNESS','PROJECT')]
        refs,probes=verification.state(root,*pins[:3],initial=False)
        template=verification.checked_file(Path(TEMPLATE),bridge.TEMPLATE_SHA256,
                                           private=False,cap=32*1024)
        from server import validate
        _, project=bridge.export_and_preview(root,refs.__getitem__,probes.__getitem__,
                                           lambda p:validate(p,isolated_assets=refs))
        native=verification.checked_file(root/'proof/fixture.kdenlive',pins[3],cap=64*1024)
        self.assertEqual(bridge.build_native(template,root,project),native)
        self.assertEqual(predicted_schedule(native,root),EXPECTED)
        # Reuse only this already-pinned synthetic source pair and its
        # existing metadata witness. No new filesystem reads or processes.
        from qa import otio_origin_retained_contract as origin
        if origin.bound_request(root,pins):
            self.assertEqual(origin.verify(root,pins,refs,probes,
                                  lambda p:validate(p,isolated_assets=refs)),origin.EXPECTED)
        verification.state(root,*pins[:3],initial=False)
        self.assertEqual(verification.checked_file(root/'proof/fixture.kdenlive',pins[3],cap=64*1024),native)
