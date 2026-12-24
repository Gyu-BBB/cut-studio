"""Pure/source-only third fixed ordinary motion proof; no media child."""
import contextlib
import io
import json
from pathlib import Path
import textwrap
import unittest
from unittest.mock import patch

from qa import offline_editor_execution as p
from qa.test_offline_composite_project import raw_png_rows


def picture(x, top=180, width=640, height=360):
    if not (0<=x and x+width<=p.W and 0<=top and top+height<=p.H):
        raise AssertionError('fixture geometry')
    black=bytes(p.W*3)
    stripe=bytes(x*3)+b'\xfd\xfd\xfd'*width+bytes((p.W-x-width)*3)
    return black*top+stripe*height+black*(p.H-top-height)


def expected_frames():
    return b''.join(picture(x) for x in (0,80,160,240,320,400))


class MotionProofTests(unittest.TestCase):
    def test_fixed_source_and_one_layer_six_frame_motion_profile(self):
        files=p.fixture(p.MOTION_PROOF)
        self.assertEqual(files,p.fixture(p.MOTION_PROOF))
        self.assertEqual(set(files),{'data/media/white.png','data/media/white.json',
                                    'data/projects/offline-proof.cutstudio.json'})
        self.assertEqual(raw_png_rows(files['data/media/white.png']),
                         (b'\0'+b'\xff\xff\xff\xff'*1280)*720)
        meta=json.loads(files['data/media/white.json'])
        self.assertEqual((meta['type'],meta['hasAudio'],meta['width'],meta['height']),('image',False,1280,720))
        self.assertEqual(meta['size'],len(files['data/media/white.png']))
        project=json.loads(files['data/projects/offline-proof.cutstudio.json'])
        self.assertEqual([t['id'] for t in project['tracks']],['visual'])
        c,=project['clips']
        self.assertEqual((c['assetId'],c['scale'],c['start'],c['duration']),('white',.5,0,.2))
        self.assertEqual(c['motionKeys'],[{'t':0,'x':.25,'y':.5,'ease':'linear'},
                                         {'t':1,'x':.625,'y':.5,'ease':'linear'}])

    def test_source_geometry_against_exact_fixed_worker_assertions(self):
        import server
        from motion import normalize_motion, linear_endpoint_motion, overlay_position
        files=p.fixture(p.MOTION_PROOF)
        raw=json.loads(files['data/projects/offline-proof.cutstudio.json'])
        def read(ident):
            return json.loads(files[f'data/media/{ident}.json']),Path('/not-used')/(ident+'.png')
        with patch.object(server,'read_asset',side_effect=read) as lookup,patch.object(server,'render') as render:
            project=server.validate(raw)
        self.assertEqual([c.args[0] for c in lookup.call_args_list],['white'])
        render.assert_not_called()
        keys=project['clips'][0]['motionKeys']
        self.assertEqual(keys,normalize_motion(keys))
        self.assertTrue(linear_endpoint_motion(keys))
        x,y=overlay_position(keys,0,.2,stabilize_linear=True)
        self.assertIn('round(',x);self.assertIn('round(',y)
        source=p.worker_source(p.MOTION_PROOF)
        compile(source,'<fixed-motion-worker>','exec')
        start=source.index("    enter('validated-clip-check')\n")+len("    enter('validated-clip-check')\n")
        finish=source.index("    token='abcdef",start)
        code=compile(textwrap.dedent(source[start:finish]),'<fixed-motion-validations>','exec')
        exec(code,{'project':project})
        for change in ({'scale':1},{'motionKeys':keys[:1]},{'motionKeys':[keys[0],keys[1]|{'x':.7}]}):
            with self.subTest(change=change),self.assertRaises(AssertionError):
                exec(code,{'project':project|{'clips':[project['clips'][0]|change]}})

    def test_independent_geometry_timing_scale_and_seam(self):
        target=expected_frames()
        self.assertEqual([p.motion_rect(i) for i in range(6)],
                         [(x,180,x+640,540) for x in (0,80,160,240,320,400)])
        p.pixel_proof(target,p.MOTION_PROOF)
        # A grayscale edge within the declared eight-pixel margin is accepted;
        # moving the same corruption into the interior refuses it.
        sample=bytearray(target)
        offset=(180*p.W+10)*3
        sample[offset:offset+3]=b'\x7f\x7f\x7f'
        p.pixel_proof(bytes(sample),p.MOTION_PROOF)
        offset=(185*p.W+10)*3
        sample[offset:offset+3]=b'\x7f\x7f\x7f'
        with self.assertRaises(ValueError):p.pixel_proof(bytes(sample),p.MOTION_PROOF)
        with self.assertRaises(ValueError):p.pixel_proof(target)
        with self.assertRaises(ValueError):p.pixel_proof(target,p.COMPOSITE_PROOF)

    def test_wrong_motion_time_size_background_and_pixel_errors_refused(self):
        correct=expected_frames()
        for raw in (picture(0)*6,
                    b''.join(picture(x) for x in (0,96,192,288,384,480)),
                    b''.join(picture(x,top=176,width=632,height=368) for x in (0,80,160,240,320,400)),
                    b''.join(picture(x) for x in (80,160,240,320,400,0)),
                    correct[:-3]):
            with self.assertRaises(ValueError):p.pixel_proof(raw,p.MOTION_PROOF)
        # Even a single wrong endpoint pixel and a single hue-corrupted seam
        # pixel must fail. No unbounded ignored area.
        for offset,color in (((720*1280*5+719*1280+1279)*3,b'\xff\xff\xff'),
                             ((180*1280+10)*3,b'\xff\0\0')):
            altered=bytearray(correct);altered[offset:offset+3]=color
            with self.assertRaises(ValueError):p.pixel_proof(bytes(altered),p.MOTION_PROOF)

    def test_fixed_worker_report_and_unchanged_verifier_policies(self):
        scope=p.expected_render(p.MOTION_PROOF)
        self.assertEqual(scope,p.EXPECTED_RENDER|{'projectProof':p.MOTION_PROOF,'validatedClips':1})
        order=b'\n'.join(p.MARK+x.encode('ascii') for x in p.WORKER_STAGES)+b'\n'
        p.check_render(order+p.encode_json(scope),p.MOTION_PROOF)
        for wrong in (p.EXPECTED_RENDER,p.expected_render(p.COMPOSITE_PROOF),scope|{'validatedClips':True}):
            with self.assertRaises(ValueError):p.check_render(order+p.encode_json(wrong),p.MOTION_PROOF)
        root=Path('/private/tmp/proof-owned');app=root/'app';scratch=root/'scratch'
        pr=Path('/private/tmp/copied-py');fr=Path('/private/tmp/copied-media')
        py={'files':{p.plan.python.framework.APP:{}},'directories':['Resources','Resources/Python.app',
             'Resources/Python.app/Contents','Resources/Python.app/Contents/MacOS']}
        ff={'files':{'bin/ffmpeg':{},'bin/ffprobe':{}}}
        args=(app,{'server.py':b''},pr,py,fr,ff,scratch)
        deny=[Path('/opt/homebrew')]
        old=p.sandbox_profile(*args,p.fixture(),deny)
        motion=p.sandbox_profile(*args,p.fixture(p.MOTION_PROOF),deny)
        for a,b in zip(old.splitlines(),motion.splitlines()):
            if a.startswith('(allow file-read'):
                # Exact synthetic files only: remove the old two asset
                # names and add the one selected asset's names, no subpath.
                import re
                def without_assets(line):
                    return re.sub(r' \(literal "[^"]+/data/media/(?:red|blue|white)\.(?:png|json)"\)','',line)
                self.assertEqual(without_assets(a),without_assets(b))
                self.assertIn('/data/media/white.png',b)
                self.assertNotIn('/data/media/red.png',b)
                self.assertNotIn('/data/media/blue.png',b)
            else:self.assertEqual(a,b)
        launch=p.commands(app,scratch,pr,fr,proof_kind=p.MOTION_PROOF)['ordinary-render']
        baseline=p.commands(app,scratch,pr,fr)['ordinary-render']
        self.assertEqual(launch[:5]+launch[6:],baseline[:5]+baseline[6:])
        self.assertEqual(launch[5],p.worker_source(p.MOTION_PROOF))
        out=scratch/'data'/'exports'/p.VERIFIER_OUTPUT_NAME
        self.assertEqual(p.commands(app,scratch,pr,fr,out),p.commands(app,scratch,pr,fr,out,proof_kind=p.MOTION_PROOF))

    def test_cli_failure_scope_and_unapproved_gate(self):
        with patch.object(p,'eligible') as eligible,patch.object(p.subprocess,'Popen') as launch:
            with self.assertRaises(ValueError):p.execute({},'/unapproved','x',approve=False,proof_kind=p.MOTION_PROOF)
        eligible.assert_not_called();launch.assert_not_called()
        argv=['x']*17+['--deny-original-root','/opt/homebrew','--approve-private-editor-render',
                        '--project-proof',p.MOTION_PROOF]
        out=io.StringIO()
        with patch.object(p,'execute',side_effect=p.ExecutionFailure('video-decode','oracleRefused',True)) as run,\
             contextlib.redirect_stdout(out):
            self.assertEqual(p.main(argv),1)
        report=json.loads(out.getvalue())
        self.assertEqual(report['projectProof'],p.MOTION_PROOF)
        self.assertFalse(report['ordinaryRendererVerified'])
        self.assertNotIn('linearMotionAndHalfScaleVerified',report)
        self.assertEqual(run.call_args.kwargs,{'approve':True,'proof_kind':p.MOTION_PROOF})


if __name__=='__main__':
    unittest.main()
