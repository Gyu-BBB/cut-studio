# Hosted foundation 16-method candidate — failed, no acceptance

Reviewed exact source baseline 2c1369f10b0c8f4faaa79073b5c43809e66c7d22;
exact hosted witness cfa106b2e783dadb6568cc270422114bf138d1be. One
authorized feature-branch publication session44615 EXIT0. GitHub Actions
workflow 470646573, run 52152936111, job 161267856419, run_number 1,
attempt 1, completed failure. Setup and official checkout of the exact
witness succeeded. Step 3, "Exact cached ARM64 Python and offline
foundation tests", failed. Raw connector log reports only
RELEASE_PURE_FOUNDATION_REFUSED at 2026-12-27T18:32:06.488995Z then exit1;
no phase, case counts, assertion result, or proof. Post-checkout cleanup
succeeded.

The exact failing check is unobserved. The fixed runner may refuse before
or after test execution. Therefore no assertion count, zero skips,
successful network proof, exact-source proof, or 16-method acceptance
is claimed from this invocation. Previous native combined workflow
acceptance remains separate; no broad regression result or version
promotion.

Source review alone does not prove a deterministic failing check.
Compared to the previously successful .192 targeted SDK job, this
foundation uses cached interpreter directly in isolated/no-site mode,
an additional file-write denial, exact captured source owner/inode
binding and a restricted source loader. These are distinct proof
requirements; past SDK success cannot establish which one passed or
failed here. Do not relax any check, rerun this workflow, or assume a
specific cause. A separately approved future exact source-only finite
phase diagnostic could distinguish environment, parent/child network,
source capture, import/suite or post-test verification, but no such
execution is authorized by this receipt.

This receipt is only on documentation/evidence and developer branches;
the executed CI feature branch is unchanged (a commit there could
trigger another hosted job). No push, rerun, runtime, product, release
or completion change.
