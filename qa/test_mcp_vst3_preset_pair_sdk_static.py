"""Source-only structural checks; does not import SDK or start a child."""
import ast,hashlib,re,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class Static(unittest.TestCase):
    def test_fixed_proof_and_pins(self):
        w=(ROOT/'.github/workflows/mcp-vst3-preset-pair-sdk-226.yml').read_text()
        self.assertIn("github.ref == 'refs/heads/feature/mcp-vst3-preset-pair-sdk-226'",w)
        self.assertIn('546d0612f8c4c38469a9f5fa286ab708029e2697',w)
        self.assertIn('contents: read',w);self.assertIn('persist-credentials: false',w)
        self.assertIn('runs-on: macos-26',w);self.assertIn('Python/3.13.17/arm64/bin/python3',w)
        self.assertIn('(version 1)(allow default)(deny network*)',w)
        self.assertIn('--no-index --find-links',w);self.assertIn('--require-hashes',w)
        self.assertNotIn('upload-artifact',w)
        entries=re.findall(r'shasum -a 256 ([^ ]+) \| cut.*? = ([0-9a-f]{64})',w)
        self.assertEqual(len(entries),10)
        for path,digest in entries:self.assertEqual(hashlib.sha256((ROOT/path).read_bytes()).hexdigest(),digest)
    def test_exact_case_and_synthetic_scope(self):
        source=(ROOT/'qa/test_mcp_vst3_preset_pair_sdk.py').read_text();tree=ast.parse(source)
        expected='test_actual_sdk_default_unchanged_and_exact_preset_pair'
        self.assertEqual([n.name for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name.startswith('test_')],[expected])
        self.assertIn("'--approve-vst3-preset-pair'",source);self.assertIn("TOKEN+'.v3p1'",source)
        self.assertIn("'VST3_PRESET_PAIR_NOT_APPROVED'",source);self.assertIn("'INVALID_VST3_PRESET_PAIR_ARGUMENTS'",source)
        self.assertIn("'VST3_PRESET_PAIR_DIGEST_MISMATCH'",source);self.assertIn("'VST3_PRESET_PAIR_UNSUPPORTED'",source)
        self.assertIn("s.bind(('127.0.0.1',0))",source)
        runner=(ROOT/'qa/mcp_vst3_preset_pair_sdk_ci_proof.py').read_text()
        self.assertIn('test_mcp_vst3_preset_pair_sdk.PresetPairProtocol.'+expected,runner)
        self.assertIn('not result.skipped',runner)
if __name__=='__main__':unittest.main()
