"""Pure fixed mode, independent hidden fixture bytes and guard parity."""
import inspect
import io
import json
from pathlib import Path
import unittest
import psd_icc
import psd_nested_folders as native
from qa import guarded_psd_nested_hidden_http as guard
from qa import guarded_psd_nested_folders_http as prior
from qa import psd_nested_folders_http_fixture as witness
from qa.nested_psd_compression_wire import PROFILES

class HiddenGuard(unittest.TestCase):
    def test_prior_resource_rules_and_exact_mode(self):
        for name in ('quiet','owned_sizes','checkpoint','environment'):
            self.assertEqual(inspect.getsource(getattr(guard,name)),inspect.getsource(getattr(prior,name)))
        # The entire process launch, limit sampling, owned-group cleanup and
        # evidence parsing loop are the prior accepted runner minus mode wiring.
        before=inspect.getsource(prior.run)
        for old,new in (
            ('def run(scratch,owned,*,standard_order=False,compressed=False):','def run(scratch,owned):'),
            ("'native-psd-standard-compressed-nested-folders-http-only' if compressed else 'native-psd-standard-nested-folders-http-only' if standard_order else 'native-psd-nested-folders-http-only'","'native-psd-standard-hidden-nested-folders-http-only'")):
            self.assertEqual(before.count(old),1);before=before.replace(old,new)
        needle=',standard_order=standard_order,compressed=compressed'
        self.assertEqual(before.count(needle),3)
        self.assertEqual(before.replace(needle,''),inspect.getsource(guard.run))
        self.assertEqual(guard.runner.WALL,75)
        owned=Path('/private/tmp/psd-nested-folders-http-owned-mock')
        self.assertEqual(guard.command(owned),prior.command(owned)[:-2]+['--standard-hidden-fixture',str(owned)])
        def log(value):
            return '\n'.join([guard.PREFIX+s for s in guard.STAGES]+[guard.PROOF+json.dumps(value)])
        self.assertEqual(guard.diagnostic(log(guard.EXPECTED))['proof'],guard.EXPECTED)
        self.assertIsNone(prior.diagnostic(log(guard.EXPECTED),standard_order=True)['proof'])
        for key,val in guard.EXPECTED.items():
            self.assertIsNone(guard.diagnostic(log({**guard.EXPECTED,key:not val if type(val)is bool else val+1}))['proof'])
        self.assertIsNone(guard.diagnostic(log(prior.STANDARD_EXPECTED))['proof'])

    @unittest.skipUnless(psd_icc.srgb(),'trusted local sRGB required')
    def test_independent_fixed_wire_hidden_revealed_and_errors(self):
        w,h=32,24;hidden=(2,);compression=PROFILES[-1]
        body=witness.build(w,h,standard_order=True,compression=compression,hidden=hidden)
        self.assertEqual(witness.exact_export(body,w=w,h=h,standard_order=True,input_wire=True,compression=compression,hidden=hidden),len(body))
        _,_,rows=native.read(body,4,(str(w),str(h)),standard_order=True,include_hidden=True)
        out=io.BytesIO();native.write(out,w,h,rows,standard_order=True,include_hidden=True)
        self.assertEqual(witness.exact_export(out.getvalue(),w=w,h=h,standard_order=True,hidden=hidden),len(out.getvalue()))
        raw=out.getvalue();rows[2]['visible']=True;out=io.BytesIO();native.write(out,w,h,rows,standard_order=True)
        self.assertEqual(witness.exact_export(out.getvalue(),w=w,h=h,standard_order=True),len(out.getvalue()))
        self.assertNotEqual(raw[-3*w*h:],out.getvalue()[-3*w*h:])
        for invalid,hidden_set in (('wrong',hidden),('concealed',hidden),('groupOpacity',hidden),('unclosed',hidden),(None,()),(None,(1,2))):
            with self.assertRaises(ValueError):
                native.read(witness.build(w,h,standard_order=True,hidden=hidden_set,invalid=invalid),4,(str(w),str(h)),standard_order=True,include_hidden=True)
