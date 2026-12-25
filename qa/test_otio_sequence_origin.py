"""Synthetic data-only OTIO sequence-clock round-trip and native route checks."""
import copy
import json
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

import exchange_preflight
import otio_export
import otio_import


def wire_time(frame, fps):
    return {'OTIO_SCHEMA':'RationalTime.1','rate':float(fps),'value':float(frame)}


def wire_range(start, length, fps):
    return {'OTIO_SCHEMA':'TimeRange.1','start_time':wire_time(start,fps),
            'duration':wire_time(length,fps)}


def independent_wire(fps, origin):
    # Authored independently of the serializer: two different trims with both
    # leading and inter-cut gaps, one missing optional available range.
    def cut(asset, source, length):
        reference={'OTIO_SCHEMA':'ExternalReference.1',
                   'target_url':f'file:///CUT-OTIO-SYNTHETIC-NEVER-OPEN/{asset}.mp4'}
        if asset=='b':reference['available_range']=wire_range(0,120,fps)
        return {'OTIO_SCHEMA':'Clip.2','source_range':wire_range(source,length,fps),
                'media_references':{'Main':reference},'active_media_reference_key':'Main'}
    def gap(length):
        return {'OTIO_SCHEMA':'Gap.1','source_range':wire_range(0,length,fps)}
    track={'OTIO_SCHEMA':'Track.1','name':'Picture','kind':'Video',
           'children':[gap(3),cut('a',7,19),gap(11),cut('b',53,17)]}
    return {'OTIO_SCHEMA':'Timeline.1','name':'OTIO origin fixture',
            'global_start_time':wire_time(origin,fps),
            'tracks':{'OTIO_SCHEMA':'Stack.1','children':[track]}}


def sources(fps):
    return {aid:({'id':aid,'type':'video','hasAudio':False,'name':aid+'.mp4',
                  'duration':120/fps,'width':1280,'height':720},
                  Path('/CUT-OTIO-SYNTHETIC-NEVER-OPEN')/(aid+'.mp4')) for aid in ('a','b')}


def fake_probe(fps, assets):
    def probe(path):
        if path not in [x[1] for x in assets.values()]:
            raise AssertionError('unregistered source')
        return {'streams':[{'codec_type':'video','codec_name':'h264','width':1280,
                   'height':720,'avg_frame_rate':f'{fps}/1','r_frame_rate':f'{fps}/1',
                   'nb_frames':'120','sample_aspect_ratio':'1:1','field_order':'progressive',
                   'start_time':'0.000000'}]}
    return probe


def payload(wire, fps):
    return dict(otio=json.dumps(wire),assetIds=['a','b'],fps=fps,width=1280,height=720)


def positions(project,fps):
    return [(c['assetId'],round(c['start']*fps),round(c['sourceIn']*fps),
             round(c['duration']*fps)) for c in project['clips']]


class OtioOrigin(unittest.TestCase):
    def native(self,fps):
        from server import validate
        media=sources(fps)
        return media,fake_probe(fps,media),lambda d:validate(d,isolated_assets=media)

    def assert_roundtrip(self,fps,origin):
        assets,probe,native=self.native(fps)
        raw=independent_wire(fps,origin)
        result=otio_import.preview(payload(raw,fps),assets.__getitem__,probe,native)
        self.assertEqual([result['cuts'],result['gaps'],result['frames']],[2,2,50])
        p=result['project']
        expected=[('a',3,7,19),('b',33,53,17)]
        self.assertEqual(positions(p,fps),expected)
        self.assertEqual(p['aafTimecode'],{'fps':fps,'startFrame':origin})
        reopened=native(p)
        self.assertEqual(reopened,p)
        serialized=otio_export.export_otio(reopened,assets.__getitem__,probe)['otio']
        wire=json.loads(serialized)
        self.assertEqual(wire['global_start_time'],wire_time(origin,fps))
        children=wire['tracks']['children'][0]['children']
        self.assertEqual([c['OTIO_SCHEMA'] for c in children],
                         ['Gap.1','Clip.2','Gap.1','Clip.2'])
        self.assertEqual([c['source_range'] for c in children],
                         [wire_range(s,n,fps) for s,n in ((0,3),(7,19),(0,11),(53,17))])
        back=otio_import.preview(payload(wire,fps),assets.__getitem__,probe,native)['project']
        self.assertEqual(positions(back,fps),expected)
        self.assertEqual(back['aafTimecode'],p['aafTimecode'])

    def test_actual_validator_preserves_origin_on_all_integer_clocks(self):
        for fps in (24,25,30):
            with self.subTest(fps=fps):self.assert_roundtrip(fps,3723*fps+7)

    def test_exact_same_day_end_is_admitted(self):
        self.assert_roundtrip(25,86400*25-50)

    def test_old_zero_missing_and_null_keep_no_native_marker(self):
        fps=25
        assets,probe,native=self.native(fps)
        for mode in ('zero','null','missing'):
            wire=independent_wire(fps,0)
            if mode=='null':wire['global_start_time']=None
            if mode=='missing':wire.pop('global_start_time')
            with self.subTest(mode=mode):
                p=otio_import.preview(payload(wire,fps),assets.__getitem__,probe,native)['project']
                self.assertNotIn('aafTimecode',p)
                self.assertEqual(json.loads(otio_export.export_otio(p,assets.__getitem__,probe)['otio'])
                                 ['global_start_time'],wire_time(0,fps))

    def test_bad_input_clock_refused_prior_to_media_or_validation(self):
        fps=25
        for bad in (wire_time(-1,fps),wire_time(2.25,fps),wire_time(1,30),
                    wire_time(86400*fps,fps),wire_time(86400*fps-49,fps),
                    {**wire_time(0,fps),'value':True},{**wire_time(0,fps),'rate':True},
                    {**wire_time(0,fps),'metadata':{}},'00:10:00:00'):
            wire=independent_wire(fps,1);wire['global_start_time']=bad
            read,probe,validate=Mock(),Mock(),Mock()
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                otio_import.preview(payload(wire,fps),read,probe,validate)
            read.assert_not_called();probe.assert_not_called();validate.assert_not_called()

    def test_native_clock_refused_before_source_reads(self):
        fps=25
        assets,probe,native=self.native(fps)
        p=otio_import.preview(payload(independent_wire(fps,70),fps),assets.__getitem__,probe,native)['project']
        for bad in ({'fps':25,'startFrame':0},{'fps':30,'startFrame':12},
                    {'fps':25.,'startFrame':12},{'fps':25,'startFrame':True},
                    {'fps':25,'startFrame':7.0},{'fps':25,'startFrame':86400*fps-49},
                    {'fps':25,'startFrame':1,'dropFrame':True},{}):
            edited=copy.deepcopy(p);edited['aafTimecode']=bad
            before=copy.deepcopy(edited);read,probe=Mock(),Mock()
            with self.subTest(bad=bad),self.assertRaisesRegex(ValueError,otio_export.ORIGIN):
                otio_export.export_otio(edited,read,probe)
            read.assert_not_called();probe.assert_not_called()
            self.assertEqual(edited,before)

    def test_validator_may_not_remove_change_or_insert_clock(self):
        fps=25;assets,probe,native=self.native(fps)
        for origin,bad in ((10,None),(10,{'fps':25,'startFrame':11}),
                           (10,{'fps':25,'startFrame':True}),(0,{'fps':25,'startFrame':1})):
            def altered(raw):
                p=native(raw)
                if bad is None:p.pop('aafTimecode')
                else:p['aafTimecode']=bad
                return p
            with self.subTest(origin=origin,bad=bad),self.assertRaisesRegex(ValueError,otio_export.ORIGIN):
                otio_import.preview(payload(independent_wire(fps,origin),fps),assets.__getitem__,probe,altered)

    def test_native_export_route_and_preflight_preserve_exact_clock(self):
        import server
        fps,origin=25,90000
        assets,probe,native=self.native(fps)
        p=otio_import.preview(payload(independent_wire(fps,origin),fps),assets.__getitem__,probe,native)['project']
        with patch.object(server,'read_asset',side_effect=assets.__getitem__),patch.object(
                server,'inspect_fcpxml_asset',side_effect=lambda path,deadline:probe(path)) as inspector:
            result=server.run_exchange_export('otio',p)
            self.assertEqual(json.loads(result['otio'])['global_start_time'],wire_time(origin,fps))
            self.assertEqual(exchange_preflight.check({'format':'otio','project':p},server.run_exchange_export),
                             {'status':'review','format':'otio','warnings':[{'code':'local-media-paths','count':1}],'cuts':2})
            self.assertEqual(inspector.call_count,4)
            bad=copy.deepcopy(p);bad['aafTimecode']['startFrame']=86400*fps-49
            self.assertEqual(exchange_preflight.check({'format':'otio','project':bad},server.run_exchange_export)['status'],'blocked')
            self.assertEqual(inspector.call_count,4)
        self.assertEqual(p['aafTimecode'],{'fps':fps,'startFrame':origin})

    def test_nonzero_origin_with_aaf_source_binding_cannot_be_silently_lost(self):
        import server
        fps=25;assets=sources(fps)
        assets['a'][0]['rgbVideoSource']={'fps':fps,'frames':120}
        assets['s']=({'id':'s','type':'audio','name':'s.wav','hasAudio':True,
                      'duration':4.8,'width':0,'height':0,'aafMonoSource':True,
                      'aafPcmSource':{'samples':230400}},
                     Path('/CUT-OTIO-SYNTHETIC-NEVER-OPEN/s.wav'))
        def umid(n):return 'urn:smpte:umid:060a2b34'+'.00000000'*6+f'.{n:08x}'
        binding={kind:{'assetId':aid,'span':span,'masterId':umid(n),'sourceId':umid(n+1),
                       'masterSlot':1,'sourceSlot':1}
                 for kind,aid,span,n in (('video','a',120,1),('audio','s',230400,3))}
        native=lambda d:server.validate(d,isolated_assets=assets)
        probe=fake_probe(fps,assets)
        p=otio_import.preview(payload(independent_wire(fps,90),fps),assets.__getitem__,probe,native)['project']
        p['assets'].append({'id':'s'});p['aafReferenceBinding']=binding
        p=native(p)
        self.assertEqual(p['aafReferenceBinding'],binding)
        read,probe=Mock(),Mock()
        with self.assertRaisesRegex(ValueError,otio_export.BINDING):
            otio_export.export_otio(p,read,probe)
        read.assert_not_called();probe.assert_not_called()
        absent=copy.deepcopy(p)
        absent['assets']=[a for a in absent['assets'] if a['id']!='s']
        self.assertNotIn('aafReferenceBinding',native(absent))
        for raw in (p,absent):
            with self.subTest(available=raw is p),patch.object(server,'read_asset') as lookup,patch.object(
                    server,'inspect_fcpxml_asset') as inspector:
                with self.assertRaisesRegex(ValueError,otio_export.BINDING):
                    server.run_exchange_export('otio',raw)
                self.assertEqual(exchange_preflight.check({'format':'otio','project':raw},server.run_exchange_export),
                                 {'status':'blocked','format':'otio','issue':otio_export.BINDING})
                lookup.assert_not_called();inspector.assert_not_called()
        # Legacy zero-origin route remains unchanged; this new refusal is
        # scoped to the newly admitted nonzero marker, not all AAF projects.
        zero=copy.deepcopy(p);zero.pop('aafTimecode')
        with patch.object(server,'read_asset',side_effect=assets.__getitem__),patch.object(
                server,'inspect_fcpxml_asset',side_effect=lambda path,deadline:fake_probe(fps,assets)(path)):
            self.assertEqual(json.loads(server.run_exchange_export('otio',zero)['otio'])['global_start_time'],
                             wire_time(0,fps))

    def test_existing_unsupported_track_effect_trailing_gap_not_admitted(self):
        fps=25
        for mutation in ('effect','two tracks','trailing gap'):
            wire=independent_wire(fps,123)
            stack=wire['tracks'];track=stack['children'][0];rows=track['children']
            if mutation=='effect':rows[1]['effects']=[{'OTIO_SCHEMA':'LinearTimeWarp.1'}]
            if mutation=='two tracks':stack['children'].append(copy.deepcopy(track))
            if mutation=='trailing gap':rows.append(copy.deepcopy(rows[0]))
            read,probe,validate=Mock(),Mock(),Mock()
            with self.subTest(mutation=mutation),self.assertRaises(ValueError):
                otio_import.preview(payload(wire,fps),read,probe,validate)
            read.assert_not_called();probe.assert_not_called();validate.assert_not_called()


if __name__=='__main__':unittest.main()
