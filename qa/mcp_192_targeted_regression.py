"""Finite targeted SDK/publisher/planner regression on exact pending product .192."""
import errno,hashlib,importlib.metadata,json,os
from pathlib import Path
import platform,runpy,socket,subprocess,sys,unittest
ROOT=Path(__file__).resolve().parents[1]
BASE='3151727b0906acb81852a021fdc1cfdd0c870b4a'
CASES=(
 'test_mcp_readonly.ProtocolTest.test_sdk_initialize_discovery_read_and_rejections',
 'test_mcp_readonly.ProtocolTest.test_sdk_saved_guides_are_revision_pinned_and_redacted',
 'test_mcp_readonly.ProtocolTest.test_sdk_split_batch_exact_geometry_and_atomic_rejection',
 'test_mcp_approved_copy.ApprovedTest.test_protocol_default_and_scoped_real_write',
 'test_mcp_split_history_sdk.SplitHistoryProtocol.test_real_sdk_split_history_pair',
 'test_mcp_192_live_revision_sdk.LiveRevision.test_both_stale_witnesses_refuse_without_consuming_approval',
 'test_mcp_split_history_unit.SplitHistoryUnit.test_undo_redo_and_one_shot',
 'test_mcp_split_history_unit.SplitHistoryUnit.test_approval_and_relation',
 'test_mcp_split_history_unit.SplitHistoryUnit.test_two_witnesses_and_failed_link',
 'test_mcp_readonly.StoreTest.test_descriptor_rooted_actual_projection',
 'test_mcp_readonly.StoreTest.test_catalog_caps_and_empty_ranges',
 'test_mcp_readonly.StoreTest.test_schema_fails_closed',
 'test_mcp_readonly.StoreTest.test_clip_details_overlap_is_same_track_and_half_open',
 'test_mcp_readonly.StoreTest.test_canonical_hash_contract',
 'test_mcp_approved_copy.ApprovedTest.test_source_changed_after_staging_and_before_link',
 'test_mcp_approved_copy.ApprovedTest.test_replacement_while_final_snapshot_is_being_validated',
 'test_mcp_approved_copy.ApprovedTest.test_no_replace_even_with_destination_symlink',
 'test_mcp_approved_copy.ApprovedTest.test_descriptor_pinning_and_nonprivate_root',
 'test_mcp_approved_copy.ApprovedTest.test_planner_denials_write_nothing',
 'test_mcp_split_copy_approval_preview.SplitApprovalPreviewTest.test_read_only_scope_exact_request_and_shared_checks',
 'test_mcp_capability_report.CapabilityReportQA.test_report_schema_validates_all_mode_records_before_startup',
 '__main__.PurePlannerScripts.test_preflight',
 '__main__.PurePlannerScripts.test_split_copy',
)
SCRIPTS=('qa/test_edit_preflight.py','qa/test_edit_split_copy.py')
def need(v):
    if not v:raise RuntimeError('targeted regression refused')
def denied():
    with socket.socket() as s:
        try:s.bind(('127.0.0.1',0))
        except OSError as e:need(e.errno in (errno.EPERM,errno.EACCES))
        else:raise RuntimeError('network denial not demonstrated')
    # Check inherited denial in a child, as real stdio server is separately
    # spawned using the selected interpreter. No external address used.
    code="import errno,socket; s=socket.socket();\ntry:s.bind(('127.0.0.1',0))\nexcept OSError as e:raise SystemExit(0 if e.errno in (errno.EPERM,errno.EACCES) else 2)\nraise SystemExit(3)"
    result=subprocess.run([sys.executable,'-I','-B','-c',code],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=5)
    need(result.returncode==0 and not result.stdout and not result.stderr)
def verify_pins():
    manifest=json.loads((ROOT/'qa/mcp-192-targeted-pins.json').read_bytes())
    need(manifest['base']==BASE and set(manifest)=={'base','files'})
    files=manifest['files']
    need({p.name for p in ROOT.glob('*.py')}=={n for n in files if '/' not in n and n.endswith('.py')})
    for name,pin in files.items():
        p=ROOT/name
        need(p.resolve(strict=True)==p and p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest()==pin)
class PurePlannerScripts(unittest.TestCase):
    def test_preflight(self):runpy.run_path(str(ROOT/SCRIPTS[0]),run_name='__main__')
    def test_split_copy(self):runpy.run_path(str(ROOT/SCRIPTS[1]),run_name='__main__')
def main():
    need(os.environ.get('CUT_MCP_TARGETED_REGRESSION')=='1' and platform.system()=='Darwin' and platform.machine()=='arm64'
         and sys.version_info[:3]==(3,13,17) and sys.flags.isolated and sys.dont_write_bytecode and not sys.flags.optimize and sys.prefix!=sys.base_prefix)
    need(Path(os.environ['CUT_MCP_PREFLIGHT_DIR']).resolve(strict=True)==ROOT)
    denied();verify_pins();need(importlib.metadata.version('mcp')=='2.4.0')
    sys.path.insert(0,str(ROOT/'qa'))
    suite=unittest.defaultTestLoader.loadTestsFromNames(CASES)
    def ids(group):
        for item in group:
            if isinstance(item,unittest.TestSuite):yield from ids(item)
            else:yield item.id()
    need(tuple(ids(suite))==CASES)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    passed=result.wasSuccessful() and result.testsRun==len(CASES) and not result.skipped
    print(json.dumps({'schema':'cut-studio.mcp192-targeted-regression.v1','base':BASE,'sdk':'2.4.0','transport':'stdio','tests':result.testsRun,'expected':len(CASES),'passed':passed,'skipped':len(result.skipped),'networkParentAndChildDenied':True,'fullRegression':False,'mediaTested':False,'nativeBrowserHistoryTested':False,'privateUserDataTested':False,'qaCompleted':False},sort_keys=True))
    return 0 if passed else 1
if __name__=='__main__':raise SystemExit(main())
