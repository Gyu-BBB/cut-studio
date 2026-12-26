"""Actual SDK tests, only on isolated disposable standard macOS ARM runner."""
import errno
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import socket
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
CASES = (
    'test_mcp_readonly.ProtocolTest.test_sdk_initialize_discovery_read_and_rejections',
    'test_mcp_readonly.ProtocolTest.test_sdk_saved_guides_are_revision_pinned_and_redacted',
    'test_mcp_readonly.ProtocolTest.test_sdk_split_batch_exact_geometry_and_atomic_rejection',
    'test_mcp_approved_copy.ApprovedTest.test_protocol_default_and_scoped_real_write',
    'test_mcp_mlt_elementary_plan_sdk.MltProtocol.test_real_sdk_exclusive_plan_and_rejections',
    'test_mcp_mlt_native_profile_plan_sdk.NativeProfileProtocol.test_real_sdk_native_profile_scope_and_cross_preview',
)

def denied():
    # A network-deny seatbelt must prevent even loopback connect/bind.
    # No target outside this disposable machine.
    with socket.socket() as s:
        try:
            s.bind(('127.0.0.1', 0))
        except OSError as exc:
            if exc.errno in (errno.EPERM, errno.EACCES):
                return
            raise
        raise RuntimeError('network isolation not demonstrated')

def main():
    if not (os.environ.get('CUT_MCP_CI_PROOF') == '1'
            and platform.system() == 'Darwin' and platform.machine() == 'arm64'
            and sys.version_info[:3] == (3, 13, 17) and sys.flags.isolated
            and sys.dont_write_bytecode and sys.prefix != sys.base_prefix):
        raise RuntimeError('unsupported proof environment')
    denied()
    if importlib.metadata.version('mcp') != '2.4.0':
        raise RuntimeError('SDK version mismatch')
    sys.path.insert(0, str(ROOT / 'qa'))
    suite = unittest.defaultTestLoader.loadTestsFromNames(CASES)
    def ids(group):
        for item in group:
            if isinstance(item, unittest.TestSuite):
                yield from ids(item)
            else:
                yield item.id()
    if tuple(ids(suite)) != CASES:
        raise RuntimeError('exact SDK test coverage unavailable')
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    passed = result.wasSuccessful() and result.testsRun == len(CASES) and not result.skipped
    print(json.dumps({'schema': 'cut-studio.mcp-mlt-native-profile-plan-ci-proof.v2', 'sdk': '2.4.0',
                      'tests': result.testsRun, 'passed': passed,
                      'skipped': len(result.skipped), 'transport': 'stdio',
                      'declarationPlanTested': passed, 'nativeProfilePlanWireTested': passed, 'legacyOverlapWireTested': passed, 'sourceMediaTested': False, 'nativeImportTested': False, 'renderTested': False, 'browserTested': False, 'externalHostTested': False, 'allFeatureCoverage': False}, sort_keys=True))
    return 0 if passed else 1

if __name__ == '__main__':
    raise SystemExit(main())
