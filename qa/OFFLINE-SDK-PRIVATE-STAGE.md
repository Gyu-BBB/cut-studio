# Exact local SDK private byte staging (source-only candidate)

This candidate is deliberately separate from the static SDK plan. It
does not stage packages merely by running unit tests, enable MCP HTTP,
import/load any SDK or native extension, sign/rewrite any binary,
download or install a dependency, or grant redistribution rights.

Separately approved future Mac ARM64 command:

    /opt/homebrew/bin/python3 -I -S -B /canonical/disposable-worktree/qa/offline_sdk_isolated_launcher.py stage \
      /canonical/installed/site-packages /canonical/private/SDK_PLAN.json \
      9d602abc47c46067a424a829426c7d5bccab2be394c1cac9b279a492f679db9e \
      /canonical/owner-private-parent/new-sdk \
      --approve-private-sdk-copy

The plan is the prior exact 28-distribution, 1,058-file, 26,474,930-byte
read-only inventory. The owner-private mode-0600 manifest must contain
the exact canonical bytes and match the fixed approved SHA. The
installed source is recomputed in full before copying. A new random
mode-0700 sibling is created beneath the exact canonical owner-private
parent, with descriptor-relative exclusive mode-0600 files and private
directory opens, never overwrite. Each selected file is re-read with
its initial no-follow inode/time/size/mode stamp, SHA and byte count;
excluded console scripts, caches and installer are never copied.

The new private root contains only `site-packages`, `SDK_PLAN.json`
and `SDK_STATIC_RECEIPT.json`. The package tree is independently
verified through the hardened static receipt validator; original
selected source bytes and complete initial tree stamps are rechecked
before publication and tree stamps rechecked at publication. An
unpublished failure removes only the exact owned temporary directory
by pinned parent descriptor; ambiguous cleanup fails closed. If exclusive temporary creation succeeded
but the exact inode could not subsequently be opened/verified, the
refusal intentionally retains that unverified private temporary name
instead of deleting by pathname. No receipt/approval is inferred.

The static tree/receipt are complete before the single Darwin
`renameatx_np(..., RENAME_EXCL)` directory publication. Apple's
installed SDK header declares the function and constant 0x00000004.
No plain rename, replacement or fallback is permitted. Parent and
stage identity are verified before and after; the published private
output is revalidated. A post-publication refusal retains the owner-
private output, does not retry/delete it, and does not establish a
usable receipt. Any later consumer must independently recheck exact
tree, manifest and receipt. Same-owner malicious concurrent filesystem
changes cannot be excluded absolutely.

No actual installed SDK package copy or system rename call has yet
occurred in this candidate. The tests use only tiny inert synthetic
metadata and source files, with mocked exclusive publication. They
cover complete atomic-publication flow, exact static receipt, wrong
approval/digest, pre-existing destination, publication failure,
original-byte tamper, nonprivate parent and symlink refusal.

    PYTHONPATH=.:qa python3 -B -m unittest \
      qa.test_offline_sdk_private_stage qa.test_offline_sdk_dependency_plan

12 focused pure/synthetic tests passed. Copied CPython runtime binding,
dynamic loading, exact default-deny loopback kernel privileges, actual
official SDK wire proof, provenance/authenticity/corresponding source
and redistribution remain separate and false.


## Trusted isolated launcher boundary

The only actual QA CLI is the fixed disposable-worktree launcher with
the separately verified trusted local CPython 3.13.3 interpreter and
`-I -S -B` flags. No installed SDK venv interpreter, PYTHONPATH, site
startup, user site or pycache writes. The launcher first checks the
exact standard-library-only sys.path and executable/prefix, then
appends only its own canonical owner-owned disposable worktree under
/private/tmp; direct plan/copy CLI startup also refuses an ineligible
interpreter or path. The startup check invokes no package import:

    /opt/homebrew/bin/python3 -I -S -B /canonical/disposable-worktree/qa/offline_sdk_isolated_launcher.py --check-startup

Actual positive startup check returned only the fixed verification
message, with SDK absent. Running the same check without isolation
flags refused. The synthetic tests patch the copy startup boundary
only to use inert fixture files; this is not an actual package copy
or consumer-runtime acceptance. No private personal path is tracked.
