"""Pure evidence parser and independent wire oracle; no HTTP or child launch."""
import copy
import io
import json
import unittest
from pathlib import Path
import psd_icc
import psd_nested_folders as native
from qa import guarded_psd_nested_folders_http as old
from qa import guarded_psd_folder_move_http as guard
from qa import psd_folder_move_http_fixture as witness


def transcript(value):
    return '\n'.join([guard.PREFIX+s for s in guard.STAGES]+[guard.PROOF+json.dumps(value)])


class FolderMoveWitness(unittest.TestCase):
    def test_guard_scope_and_evidence(self):
        self.assertEqual(guard.diagnostic(transcript(guard.EXPECTED))['proof'],guard.EXPECTED)
        for k in ('browserVerified','editorCallbackVerified','renderVerified','adobeHostVerified','mcpVerified'):
            self.assertIsNone(guard.diagnostic(transcript({**guard.EXPECTED,k:True}))['proof'])
        self.assertIsNone(guard.diagnostic(transcript({**guard.EXPECTED,'nativeReimportExact':False}))['proof'])
        self.assertIsNone(guard.diagnostic(transcript(guard.EXPECTED).replace(guard.PREFIX+'reexport\n',''))['proof'])
        root=Path('/private/tmp/psd-folder-move-http-owned-mock')
        self.assertEqual(guard.command(root),[old.MAC,'-p',old.FILTER,old.PY,'-I','-B',str(guard.ROOT/'qa/psd_folder_move_http_fixture.py'),'--fixture',str(root)])
        self.assertEqual(guard.runner,old.runner)
        # Identical guarded runtime limits and ownership/kernel checks.
        import inspect
        for f in ('quiet','owned_sizes','checkpoint','run'):
            left=inspect.getsource(getattr(guard,f)).replace('native-psd-folder-move-http-only','native-psd-nested-folders-http-only')
            self.assertEqual(left,inspect.getsource(getattr(old,f)))
        env=guard.environment(root);self.assertEqual(set(env),set(old.environment(root))-{old.OPT}|{guard.OPT})
        for k in ('CUT_STUDIO_DATA','PYTHONPATH','DYLD_LIBRARY_PATH','HTTP_PROXY'):self.assertNotIn(k,env)

    @unittest.skipUnless(psd_icc.srgb(),'trusted local sRGB required')
    def test_independent_wire_fixture_and_reordered_source(self):
        w,h=32,24
        body=witness.build(w,h)
        _,_,rows=native.read(body,5,(str(w),str(h)))
        for order in (witness.ORIGINAL,witness.MOVED):
            arrange=[rows[i] for i in order];out=io.BytesIO();native.write(out,w,h,arrange)
            raw=out.getvalue();self.assertEqual(witness.exact_export(raw,w=w,h=h,order=order),len(raw))
            if order==witness.MOVED:self.assertNotEqual(raw[-3*w*h:],body[-3*w*h:])
            else:self.assertEqual(raw[-3*w*h:],body[-3*w*h:])
            with self.assertRaises(AssertionError):witness.exact_export(raw[:-1]+bytes([raw[-1]^1]),w=w,h=h,order=order)
            _,_,back=native.read(raw,5,(str(w),str(h)))
            self.assertEqual([r['channels'] for r in back],[r['channels'] for r in arrange])

    def test_fixed_data_order_and_locked_refusal(self):
        layers=[]
        for i,(name,op,box,path) in enumerate(zip(witness.NAMES,witness.OPS,witness.bounds(witness.W,witness.H),witness.PATHS,strict=True)):
            layers.append(dict(name=name,asset={'id':str(i+1)*32},opacity=op/255,
                psdRaster={'bounds':box,'folderPath':[dict(id=f[0].replace(' ','_'),name=f[0],closed=f[1]) for f in path]}))
        p=witness.project('a'*32,layers);original=copy.deepcopy(p)
        moved=witness.independent_move(p);self.assertEqual(p,original)
        self.assertEqual(moved['tracks'],p['tracks'][:2]+[p['tracks'][i+2] for i in witness.MOVED])
        self.assertEqual(moved['clips'],p['clips']);self.assertEqual(moved['assets'],p['assets'])
        self.assertEqual(witness.paths(moved['tracks'][2:],witness.MOVED),witness.paths(p['tracks'][2:]))
        for i in range(3,7):
            locked=copy.deepcopy(p);locked['tracks'][i]['locked']=True
            with self.assertRaises(AssertionError):witness.independent_move(locked)
