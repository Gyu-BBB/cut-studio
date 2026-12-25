"""Pure exact-proof selection and previous guard invariants, no HTTP/worker."""
import inspect
import json
from pathlib import Path
import unittest
from qa import guarded_psb_nested_folders_http as guard
from qa import guarded_psd_nested_folders_http as prior


def log(proof):return '\n'.join([guard.PREFIX+s for s in guard.STAGES]+[guard.PROOF+json.dumps(proof)])


class CompressedProof(unittest.TestCase):
    def test_exact_explicit_proof_and_no_default_mode_change(self):
        target=guard.COMPRESSED_EXPECTED
        self.assertEqual(guard.diagnostic(log(target),compressed=True)['proof'],target)
        self.assertIsNone(guard.diagnostic(log(target))['proof'])
        self.assertIsNone(guard.diagnostic(log(guard.EXPECTED),compressed=True)['proof'])
        for field,value in target.items():
            wrong=not value if type(value) is bool else value+1
            self.assertIsNone(guard.diagnostic(log({**target,field:wrong}),compressed=True)['proof'])
        owned=Path('/private/tmp/psb-nested-folders-http-owned-synthetic')
        expected=[guard.MAC,'-p',guard.FILTER,guard.PY,'-I','-B',str(guard.ROOT/'qa/psb_nested_folders_http_fixture.py')]
        self.assertEqual(guard.command(owned),[*expected,'--fixture',str(owned)])
        self.assertEqual(guard.command(owned,compressed=True),[*expected,'--compressed-fixture',str(owned)])
        with self.assertRaises(AssertionError):guard.command(owned,compressed=1)
        self.assertEqual(guard.runner,prior.runner)
        for name in ('quiet','owned_sizes','checkpoint'):
            self.assertEqual(inspect.getsource(getattr(guard,name)),inspect.getsource(getattr(prior,name)))
        # Undo only the literal added selector lines, with exact counts. The
        # previous PSD sibling's selectors are independently normalized here
        # to compare process start/checkpoint/timeout/evidence/cleanup.
        source=inspect.getsource(guard.run)
        replacements=(('def run(scratch,owned,*,compressed=False):\n    assert type(compressed) is bool','def run(scratch,owned):',1),
            ("'native-psb-compressed-nested-folders-http-only' if compressed else 'native-psb-nested-folders-http-only'","'native-psb-nested-folders-http-only'",1),
            ('command(owned,compressed=compressed)','command(owned)',1),
            ("diagnostic(out.read(runner.CAP).decode(errors='replace'),compressed=compressed)","diagnostic(out.read(runner.CAP).decode(errors='replace'))",2))
        for old,new,n in replacements:
            self.assertEqual(source.count(old),n);source=source.replace(old,new)
        # PSD folder-move guard is a fixed previous sibling with no selector.
        from qa import guarded_psd_folder_move_http as move
        reference=inspect.getsource(move.run)
        label='native-psd-folder-move-http-only';self.assertEqual(reference.count(label),1)
        self.assertEqual(source,reference.replace(label,'native-psb-nested-folders-http-only'))


if __name__=='__main__':unittest.main()
