"""Pure/source-only second offline project evidence, no actual runtime launch."""
import contextlib
import io
import json
from pathlib import Path
import struct
import unittest
from unittest.mock import patch
import zlib

from qa import offline_editor_execution as p


def raw_png_rows(blob):
    offset=8; chunks=[]
    while offset<len(blob):
        size,=struct.unpack_from('>I',blob,offset)
        name=blob[offset+4:offset+8]
        data=blob[offset+8:offset+8+size]
        crc,=struct.unpack_from('>I',blob,offset+8+size)
        if crc!=zlib.crc32(name+data)&0xffffffff:
            raise AssertionError('owned PNG checksum mismatch')
        chunks.append((name,data))
        offset+=12+size
    if [name for name,_ in chunks]!=[b'IHDR',b'IDAT',b'IEND']:
        raise AssertionError('owned PNG chunk structure mismatch')
    if struct.unpack('>IIBBBBB',chunks[0][1])!=(p.W,p.H,8,6,0,0,0):
        raise AssertionError('owned PNG shape differs')
    return zlib.decompress(chunks[1][1])


def picture(left,right):
    return (bytes(left)*(p.W//2)+bytes(right)*(p.W//2))*p.H


RED=(253,0,0); BLUE=(0,0,254); GREEN=(0,255,0)


class CompositeProofTests(unittest.TestCase):
    def test_deterministic_exact_two_layer_fixture_and_alpha_pixels(self):
        a=p.fixture(p.COMPOSITE_PROOF)
        self.assertEqual(a,p.fixture(p.COMPOSITE_PROOF))
        self.assertEqual(set(a),{'data/media/red.png','data/media/red.json','data/media/overlay.png',
                                 'data/media/overlay.json','data/projects/offline-proof.cutstudio.json'})
        self.assertEqual(a['data/media/red.png'],p.fixture()['data/media/red.png'])
        raw=raw_png_rows(a['data/media/overlay.png'])
        row=b'\0'+bytes((0,0,255,255))*(p.W//2)+bytes((0,255,0,0))*(p.W//2)
        self.assertEqual(raw,row*p.H)
        for ident in ('red','overlay'):
            meta=json.loads(a[f'data/media/{ident}.json'])
            self.assertEqual(meta['size'],len(a[f'data/media/{ident}.png']))
            self.assertEqual((meta['type'],meta['hasAudio'],meta['width'],meta['height']),('image',False,p.W,p.H))
        project=json.loads(a['data/projects/offline-proof.cutstudio.json'])
        self.assertEqual([t['id'] for t in project['tracks']],['visual','over'])
        self.assertEqual([(c['assetId'],c['trackId'],round(c['start']*30),round(c['duration']*30))
                          for c in project['clips']],[('red','visual',0,6),('overlay','over',3,3)])
        self.assertEqual(project['clips'][1]['effects'],[{'type':'mirrorHorizontal','enabled':True}])

    def test_new_oracle_accepts_all_expected_frames_and_bounded_seam(self):
        red=picture(RED,RED)
        row=(bytes(RED)*(p.W//2-p.SEAM_MARGIN)+bytes((126,15,126))*2*p.SEAM_MARGIN+
             bytes(BLUE)*(p.W//2-p.SEAM_MARGIN))
        p.pixel_proof(red*3+row*p.H*3,p.COMPOSITE_PROOF)
        p.pixel_proof(red*3+picture(RED,BLUE)*3,p.COMPOSITE_PROOF)
        # Old and new proof oracles cannot substitute for one another.
        with self.assertRaises(ValueError):p.pixel_proof(red*3+picture(RED,BLUE)*3)
        with self.assertRaises(ValueError):p.pixel_proof(red*3+picture(BLUE,BLUE)*3,p.COMPOSITE_PROOF)

    def test_mirror_alpha_timing_and_every_pixel_fail_closed(self):
        red=picture(RED,RED);split=picture(RED,BLUE)
        for raw in (red*3+picture(BLUE,RED)*3,red*3+picture(GREEN,BLUE)*3,
                    red*2+split*4,red*4+split*2,red*6,red*3+split*2):
            with self.subTest(length=len(raw)),self.assertRaises(ValueError):
                p.pixel_proof(raw,p.COMPOSITE_PROOF)
        raw=bytearray(red*3+split*3)
        # One corrupted pixel in the last row and frame is not hidden.
        raw[-1]=0
        with self.assertRaises(ValueError):p.pixel_proof(bytes(raw),p.COMPOSITE_PROOF)
        raw=bytearray(red*3+split*3)
        seam=3*p.W*p.H*3+(p.W//2)*3
        for color in (GREEN,(0,0,0)):
            bad=raw[:];bad[seam:seam+3]=bytes(color)
            with self.assertRaises(ValueError):p.pixel_proof(bytes(bad),p.COMPOSITE_PROOF)

    def test_fixed_worker_source_and_report_are_bound_to_selected_project(self):
        source=p.worker_source(p.COMPOSITE_PROOF)
        compile(source,'<fixed-composite-worker>','exec')
        self.assertEqual(p.worker_source(),p.WORKER)
        self.assertIn("server.render(project,token)",source)
        self.assertIn("'mirrorHorizontal','enabled':True",source)
        self.assertIn("('overlay','over',3,3)",source)
        order=b'\n'.join(p.MARK+x.encode('ascii') for x in p.WORKER_STAGES)+b'\n'
        actual=p.expected_render(p.COMPOSITE_PROOF)
        self.assertEqual(actual,p.EXPECTED_RENDER|{'projectProof':p.COMPOSITE_PROOF})
        p.check_render(order+p.encode_json(actual),p.COMPOSITE_PROOF)
        for payload,kind in ((p.EXPECTED_RENDER,p.COMPOSITE_PROOF),(actual,p.CUT_PROOF),
                             (actual|{'projectProof':'unknown'},p.COMPOSITE_PROOF)):
            with self.assertRaises(ValueError):p.check_render(order+p.encode_json(payload),kind)

    def test_policy_and_commands_retain_existing_exact_bounds(self):
        root=Path('/private/tmp/proof-owned');app=root/'app';scratch=root/'scratch'
        pr=Path('/private/tmp/copied-py');fr=Path('/private/tmp/copied-media')
        py={'files':{p.plan.python.framework.APP:{}},'directories':['Resources','Resources/Python.app',
             'Resources/Python.app/Contents','Resources/Python.app/Contents/MacOS']}
        ff={'files':{'bin/ffmpeg':{},'bin/ffprobe':{}}}
        args=(app,{'server.py':b''},pr,py,fr,ff,scratch)
        denied=[Path('/opt/homebrew')]
        ordinary=p.sandbox_profile(*args,p.fixture(),denied)
        composite=p.sandbox_profile(*args,p.fixture(p.COMPOSITE_PROOF),denied)
        # Only the two exact media names differ; order of the read literals
        # is canonical lexicographic, so compare each sorted literal set.
        self.assertEqual(len(ordinary.splitlines()),len(composite.splitlines()))
        for a,b in zip(ordinary.splitlines(),composite.splitlines()):
            if a.startswith('(allow file-read'):
                self.assertEqual(sorted(a.replace('/blue.','/overlay.').split(' (literal ')),
                                 sorted(b.split(' (literal ')))
            else:self.assertEqual(a,b)
        old=p.commands(app,scratch,pr,fr)['ordinary-render']
        new=p.commands(app,scratch,pr,fr,proof_kind=p.COMPOSITE_PROOF)['ordinary-render']
        self.assertEqual(old[:5]+old[6:],new[:5]+new[6:])
        self.assertEqual(new[5],p.worker_source(p.COMPOSITE_PROOF))
        out=scratch/'data'/'exports'/p.VERIFIER_OUTPUT_NAME
        self.assertEqual(p.commands(app,scratch,pr,fr,out),p.commands(app,scratch,pr,fr,out,proof_kind=p.COMPOSITE_PROOF))

    def test_ordinary_native_validate_accepts_exact_fixture_with_mocked_assets(self):
        # This is the real native validation function, with ordinary asset
        # lookup mocked to synthetic metadata. No media reads or renderer.
        import server
        from native_project_effects import MIRROR_EFFECTS
        self.assertEqual(MIRROR_EFFECTS['mirrorHorizontal'],'hflip')
        files=p.fixture(p.COMPOSITE_PROOF)
        raw=json.loads(files['data/projects/offline-proof.cutstudio.json'])
        def read(ident):
            return json.loads(files[f'data/media/{ident}.json']),Path('/not-used')/(ident+'.png')
        with patch.object(server,'read_asset',side_effect=read) as lookup,patch.object(server,'render') as render:
            project=server.validate(raw)
        self.assertEqual([c.args[0] for c in lookup.call_args_list],['red','overlay'])
        render.assert_not_called()
        source=p.worker_source(p.COMPOSITE_PROOF)
        start=source.index("    enter('validated-clip-check')\n")+len("    enter('validated-clip-check')\n")
        finish=source.index("    token='abcdef",start)
        import textwrap
        check=textwrap.dedent(source[start:finish])
        # Reuse the exact worker assertions on the ordinary validated project.
        exec(compile(check,'<fixed-worker-validation>','exec'),{'project':project})
        # Mutated validated project order cannot satisfy the same fixed worker.
        project['tracks'].reverse()
        with self.assertRaises(AssertionError):
            exec(compile(check,'<fixed-worker-validation>','exec'),{'project':project})

    def test_opt_in_cli_failure_retains_fixed_project_scope_without_private_text(self):
        argv=['x']*17+['--deny-original-root','/opt/homebrew','--approve-private-editor-render',
                        '--project-proof',p.COMPOSITE_PROOF]
        out=io.StringIO()
        with patch.object(p,'execute',side_effect=p.ExecutionFailure('output-clock','childBlocked',True)) as run,\
             contextlib.redirect_stdout(out):
            self.assertEqual(p.main(argv),1)
        report=json.loads(out.getvalue())
        self.assertEqual(report['projectProof'],p.COMPOSITE_PROOF)
        self.assertFalse(report['ordinaryRendererVerified'])
        self.assertNotIn('transparentMirrorCompositeVerified',report)
        self.assertEqual(run.call_args.kwargs,{'approve':True,'proof_kind':p.COMPOSITE_PROOF})
        with patch.object(p,'execute') as run,contextlib.redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):
            p.main(argv[:-1]+['/user/project'])
        run.assert_not_called()

    def test_unknown_selector_and_unapproved_proof_refuse_before_io(self):
        for kind in ('/arbitrary/project.json','third','',None,True):
            for fn in (p.fixture,p.worker_source,p.expected_render):
                with self.subTest(kind=kind,function=fn.__name__),self.assertRaises(ValueError):fn(kind)
        with patch.object(p,'eligible') as eligible,patch.object(p.subprocess,'Popen') as launch:
            with self.assertRaises(ValueError):p.execute({},'/unapproved','x',approve=True,proof_kind='arbitrary')
            with self.assertRaises(ValueError):p.execute({},'/unapproved','x',approve=False,proof_kind=p.COMPOSITE_PROOF)
        eligible.assert_not_called();launch.assert_not_called()


if __name__=='__main__':
    unittest.main()
