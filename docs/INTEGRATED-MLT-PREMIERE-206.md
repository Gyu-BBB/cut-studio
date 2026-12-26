# Isolated source-only integration rehearsal

Base `5afc058fa1bf8c30cd1135abe483c2a847413d6d` already includes
`7412d69`, the separate approved PSD pair MCP product, atop
`4fdac638373e6b29247ba8531889b692d95a4c92`. These preceding commits
were not changed. Ordered product adoption:

- MLT native `46194be` -> `f851df9`, then fixed native source probe
  `b200d118` -> `2ae36fd`.
- MLT declaration MCP `a1240d8` -> `6a83c6d`.
- Premiere declared-clock strict read-only preview `c37b12b` ->
  `a800182`, then consistent MasterClip association `dcfd12b` ->
  `eec6dba`.

Exactly two merge conflicts in the MLT MCP adoption were resolved, retaining
both complete independent exclusive startup branches (separate construction,
ReadFault, stdio run, cleanup and return), and unioning both PSD mode flags
and the MLT flag in the existing exclusive-catalog test expectation.
The actual source MLT, MLT MCP, Premiere declared-clock and PSD MCP product
modules remain byte-identical to their individual reviewed source commits.
The shared PSD staged-store helper remains byte-identical to the integration
base, with its existing optional output-directory pin defaulting to false.
The three new native HTTP routes remain separate; only the MLT native
preview performs explicit selected-media probes. Neither Premiere preview
nor declaration-only MCP reads source media. Native MLT opens a new unsaved
editable project only after the existing explicit user-confirmation path.

The focused pure test run covered 29 tests in six suites, all passed,
zero skipped (0.379s): static full argparse/catalog union and dispatch
boundaries, elementary MLT source parser/native validation, staged MLT MCP,
PSD staged MCP, PSD independent pair codec and native data path, and
Premiere declared clock. The first static-only assertion assumed incorrect
AST formatting indentation; it was corrected to inspect the finalbody
structurally, and no product change was needed. Process spawning and
socket bind/connect were denied in the final pure run.

The copied `qa/MCP-PSD-PAIR-SDK-204.md` and
`qa/MCP-MLT-ELEMENTARY-SDK-206.md` record actual SDK success on their
original exact isolated branches, not verification of this combined tree.
This rehearsal carries those bounded evidence receipts, not their workflow
triggers. It does not claim combined actual SDK, native HTTP, render,
browser, Premiere/Kdenlive/Photoshop host compatibility or all features.
No release version/build, feature specification workbook, live app, main,
tag, or deployment was changed. Independent review and new combined exact
proof remain required before publishing.
