"""Isolated data-only old MCP declaration scope and exact reviewed codec pins."""
import hashlib
from pathlib import Path
import unittest
import mcp_mlt_elementary_plan as mcp
import mlt_elementary_import as native
from qa.test_mlt_native_profiles import authored, request, enc
from qa.test_mcp_mlt_elementary_plan_unit import expected, RAW

ROOT=Path(__file__).resolve().parents[1]


class ProfileScope(unittest.TestCase):
    def test_v1_mcp_unchanged_and_v2_requires_explicit_native_profile(self):
        self.assertEqual(mcp.assess(RAW),expected())
        raw=authored(2160,3840,60,(9,16))
        with self.assertRaises(ValueError):mcp.assess(raw)
        with self.assertRaises(ValueError):native.parse(raw)
        result=native.inspect(enc(request(raw,preview=False)))
        self.assertEqual((result['profile'],result['width'],result['height'],result['fps']),
                         (native.PROFILE_V2,2160,3840,60))
        self.assertFalse(result['sourceIdentityVerified'] or result['hostVerified'] or result['renderParityVerified'])

    def test_reviewed_exact_codec_and_scope_pins(self):
        for path,digest in {
            'mlt_elementary_import.py':'ac647917b08cdc5283f7edc51a30317c751174b645edac639eb4e983e521d8af',
            'mlt_elementary_export.py':'619ae7b381465bedd811d3783a3682a28f22de049cdc5d530be23137aa008132',
            'mcp_mlt_elementary_plan.py':'804b9ee69d44bd58a7ed195c41161dce5bdd42aca0e01cc89590d7e2b79773db',
            'static/exchange.js':'f95ebdebc4a0a1f35c5bcb861eea49ec7e3fd72294400f92f24633c455657473',
        }.items():
            self.assertEqual(hashlib.sha256((ROOT/path).read_bytes()).hexdigest(),digest,path)
