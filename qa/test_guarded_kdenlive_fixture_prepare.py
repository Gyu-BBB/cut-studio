"""Pure command/policy and source-oracle tests; no media or child launch."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from qa import guarded_kdenlive_fixture_prepare as p
from qa import guarded_hidden_psd_browser as ownership

ROOT=Path('/private/tmp/cut-kden-migration-fixture')
RUNTIME=Path('/private/tmp/cut-private-runtime-fixture')
RECEIPT={'files':{'bin/ffmpeg':{},'bin/ffprobe':{},'lib/d0001.dylib':{}}}
DENIED=[Path('/opt/homebrew')]


def probe_witness():
    stream={'codec_type':'video','codec_name':'h264','width':1280,'height':720,
            'r_frame_rate':'30/1','avg_frame_rate':'30/1','nb_frames':'12','nb_read_frames':'12',
            'sample_aspect_ratio':'1:1','field_order':'progressive','start_time':'0.000000',
            'duration_ts':12000,'time_base':'1/30000'}
    frames=[{'media_type':'video','pts':i*1000,'best_effort_timestamp':i*1000,'width':1280,'height':720}
            for i in range(12)]
    return {'streams':[stream],'frames':frames}


def markers(name):
    base=b'\xff\x00\x00' if name=='red' else b'\x00\x00\xff'
    out=bytearray()
    for i in range(12):
        row=bytearray(base*1280)
        x=p.MARKERS[i]*3
        row[x:x+3]=b'\xff\xff\xff'
        out.extend(row*2)
    return bytes(out)


class FixedFixturePreparation(unittest.TestCase):
    def test_encode_seekable_without_faststart_and_no_read_output(self):
        role,args,read,write,cap=p.fixed_command('encode',ROOT,'red')
        self.assertEqual(role,'ffmpeg')
        self.assertIsNone(read)
        self.assertEqual(write,ROOT/'red.mp4')
        self.assertNotIn('-movflags',args)
        self.assertNotIn('+faststart',args)
        self.assertIn('-n',args)
        self.assertIn('-an',args)
        self.assertEqual(args[-3:],['-f','mp4',str(write)])
        self.assertEqual(args[args.index('-frames:v')+1],'12')
        policy=p.fixed_policy('encode',ROOT,'red',RUNTIME,RECEIPT,DENIED)
        reads=next(x for x in policy.splitlines() if x.startswith('(allow file-read-data'))
        writes=next(x for x in policy.splitlines() if x.startswith('(allow file-write*'))
        self.assertNotIn(str(write),reads)
        self.assertEqual(writes,'(allow file-write* (literal "'+str(write)+'"))')
        self.assertNotIn('blue.mp4',policy)
        self.assertIn('(deny network*)',policy)
        self.assertIn('(deny default)',policy)
        self.assertNotIn('(allow default)',policy)
        self.assertNotIn('(allow process-fork)',policy)

    def test_readonly_probe_and_decode_scope(self):
        for stage,role in [('clock','ffprobe'),('marker-decode','ffmpeg')]:
            with self.subTest(stage=stage):
                tool,args,read,write,cap=p.fixed_command(stage,ROOT,'blue')
                self.assertEqual(tool,role)
                self.assertEqual(read,ROOT/'blue.mp4')
                self.assertIsNone(write)
                self.assertEqual(args[args.index('-protocol_whitelist')+1],'file,pipe')
                policy=p.fixed_policy(stage,ROOT,'blue',RUNTIME,RECEIPT,DENIED)
                self.assertNotIn('(allow file-write*',policy)
                self.assertNotIn('red.mp4',policy)
                self.assertIn('(literal "'+str(read)+'")',policy)
                self.assertIn('(allow process-exec (literal "'+str(RUNTIME/'bin'/role)+'"))',policy)
        for bad in ('other','../red'):
            with self.assertRaises(ValueError):
                p.fixed_command('encode',ROOT,bad)
        with self.assertRaises(ValueError):
            p.fixed_command('render',ROOT,'red')

    def test_independent_clock_oracle_and_refusals(self):
        raw=probe_witness()
        accepted=p.validate_probe(json.dumps(raw).encode())
        self.assertEqual(accepted['streams'][0]['nb_frames'],'12')
        self.assertNotIn('nb_read_frames',accepted['streams'][0])
        with_empty=copy.deepcopy(raw);with_empty['frames'][0]['side_data_list']=[{}]
        self.assertEqual(p.validate_probe(json.dumps(with_empty).encode()),accepted)
        for mutate in (
            lambda r:r['streams'].append({'codec_type':'audio'}),
            lambda r:r['frames'].pop(),
            lambda r:r['frames'][2].update(pts=2001),
            lambda r:r['frames'][2].update(best_effort_timestamp=1000),
            lambda r:r['frames'][0].update(side_data_list=[{'side_data_type':'Unexpected'}]),
            lambda r:r['streams'][0].update(duration_ts=12001),
            lambda r:r['streams'][0].update(codec_name='hevc'),
            lambda r:r['streams'][0].update(nb_read_frames='13'),
            lambda r:r['streams'][0].update(field_order='tt'),
        ):
            v=copy.deepcopy(raw);mutate(v)
            with self.assertRaises(ValueError):
                p.validate_probe(json.dumps(v).encode())
        with self.assertRaises(ValueError):
            p.validate_probe(b'{"streams":[],"streams":[],"frames":[]}')

    def test_actual_ffprobe_71_auxiliary_empty_or_fixed_metadata_only(self):
        # Actual-shaped parent diagnostic: 7.1 top-level inventories and
        # the exact known disposition/tag records of the silent red fixture.
        actual=probe_witness()
        actual['programs']=[];actual['stream_groups']=[]
        actual['streams'][0]['disposition']={
            'attached_pic':0,'captions':0,'clean_effects':0,'comment':0,
            'default':1,'dependent':0,'descriptions':0,'dub':0,'forced':0,
            'hearing_impaired':0,'karaoke':0,'lyrics':0,'metadata':0,
            'non_diegetic':0,'original':0,'still_image':0,'timed_thumbnails':0,
            'visual_impaired':0}
        actual['streams'][0]['tags']={'encoder':'Lavc61.19.101 libx264',
            'handler_name':'VideoHandler','language':'und','vendor_id':'[0][0][0][0]'}
        actual['frames'][0]['side_data_list']=[{}]
        expected=p.validate_probe(json.dumps(probe_witness()).encode())
        self.assertEqual(p.validate_probe(json.dumps(actual).encode()),expected)
        empty=copy.deepcopy(actual)
        empty['streams'][0]['disposition']={}
        empty['streams'][0]['tags']={}
        self.assertEqual(p.validate_probe(json.dumps(empty).encode()),expected)
        for mutate in (
            lambda d:d['programs'].append({'program_id':1}),
            lambda d:d['stream_groups'].append({}),
            lambda d:d.update(programs={}),
            lambda d:d.update(unexpected=[]),
            lambda d:d['streams'][0]['disposition'].update(forced=1),
            lambda d:d['streams'][0]['disposition'].update(default=True),
            lambda d:d['streams'][0]['disposition'].update(unknown=0),
            lambda d:d['streams'][0]['tags'].update(language='eng'),
            lambda d:d['streams'][0]['tags'].update(encoder='unknown'),
            lambda d:d['streams'][0]['tags'].update(custom='value'),
            lambda d:d['streams'][0].update(tags=[]),
            lambda d:d['streams'][0].update(disposition={'default':1}),
            lambda d:d['frames'][1].update(side_data_list=[{}]),
        ):
            f=copy.deepcopy(actual);mutate(f)
            with self.assertRaises(ValueError):
                p.validate_probe(json.dumps(f).encode())
        # Command requests the same clock fields while suppressing only
        # these known non-timing stream sub-sections.
        args=p.fixed_command('clock',ROOT,'red')[1]
        entries=args[args.index('-show_entries')+1]
        self.assertIn(':stream_disposition=:stream_tags=:',entries)
        self.assertIn('duration_ts',entries)
        self.assertIn('best_effort_timestamp',entries)

    def test_each_marker_and_background_oracle(self):
        for name in ('red','blue'):
            good=markers(name)
            self.assertTrue(p.validates_marker_pixels(name,good))
            bad=bytearray(good)
            # Wrong marker on frame 4.
            i=4;offset=(i*1280*2+p.MARKERS[i])*3
            bad[offset:offset+3]=b'\x00\x00\x00'
            with self.assertRaises(ValueError):
                p.validates_marker_pixels(name,bytes(bad))
            with self.assertRaises(ValueError):
                p.validates_marker_pixels(name,good[:-1])
        with self.assertRaises(ValueError):
            p.validates_marker_pixels('blue',markers('red'))

    def test_wrong_source_pin_refuses_before_launch(self):
        with tempfile.TemporaryDirectory(prefix='cut-kden-migration-',dir='/private/tmp') as folder:
            root=Path(folder).resolve()
            source=root/'red.mp4';source.write_bytes(b'private synthetic sentinel');source.chmod(0o600)
            with patch.object(p.subprocess,'Popen') as launch, patch.object(p,'checkpoint') as guard:
                with self.assertRaises(ValueError):
                    p.run_guarded('clock','red',root,RUNTIME,RECEIPT,DENIED,'0'*64)
                launch.assert_not_called();guard.assert_not_called()

    def test_failed_final_guard_never_publishes_witness(self):
        # Small synthetic sentinel byte files, not media. No process execution.
        with tempfile.TemporaryDirectory(prefix='cut-kden-migration-',dir='/private/tmp') as folder:
            root=Path(folder).resolve()
            pins={};report={}
            for name in ('red','blue'):
                destination=root/(name+'.mp4');body=name.encode()
                destination.write_bytes(body);destination.chmod(0o600)
                pins[name]=hashlib.sha256(body).hexdigest()
                report[name]={'sha256':pins[name],'probe':p.validate_probe(json.dumps(probe_witness()).encode())}
            malformed=copy.deepcopy(report);malformed['red']['probe']['streams']=[]
            with self.assertRaises(ValueError):
                p.publish_witness(root,malformed,pins)
            self.assertEqual(set(x.name for x in root.iterdir()),{'red.mp4','blue.mp4'})
            with patch.object(p,'checkpoint',side_effect=ownership.Blocked('before-start','outsideCPU')):
                with self.assertRaises(ownership.Blocked):
                    p.publish_witness(root,report,pins)
            self.assertEqual(set(x.name for x in root.iterdir()),{'red.mp4','blue.mp4'})
            with patch.object(p,'checkpoint'):
                sha=p.publish_witness(root,report,pins)
            self.assertEqual(p.file_pin(root/'sources.json'),sha)
            self.assertNotIn('sources.pending',[x.name for x in root.iterdir()])
            self.assertEqual(json.loads((root/'sources.json').read_bytes()),report)
