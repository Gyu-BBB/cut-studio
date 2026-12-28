# MED07 + MON06 + MED11: bounded native triple integration witness

Status: PASS for three separate guarded synthetic native tests on the same
combined source candidate, 2026-12-29 05:30–06:30 KST.
Combined source 88333320185cd4577b7b617d464bc4879caff206;
source-only delta from 9b292942dc55775d06a66e8a03045f44d74554ee,
full-index binary diff SHA-256 75113687fd0f80bfd30ee2b1dc7ae6bd0c3c4c9c8146d6ce29b9a35718623ebc.

- MED07: held bc907f8f8e038b0f4be6471b069e0fc1116d82ba,
  session 25509, chunk 53d19a, native test PASS.
- MON06: held c8495cd357b4a5eb60bc612d55f8d6e9c65444d8,
  session 53242, chunk f119b6, native test PASS.
- MED11: held 7a2bb456ad54fbe96406d5ce683496b76825199f,
  session 42907, chunk 4458e0, EXIT 0, fixtureExit 0, stage accepted.
  Synthetic MOV PCM16 source 48 kHz stereo, 96,000 samples/channel;
  selected start 14,000 and 22,000 samples/channel exact,
  registry metadata, native save/reopen and read-only recovery verified.
  Refusal checks, prior/original unchanged, kernel loopback,
  owned server and temporary cleanup verified.

The three native fixtures ran independently against the identical combined
source in distinct slots; this is not a simultaneous combined workflow.
Development cherry-pick 2a78de346747a3c13d26e25d36b447e97bdd8716
preserves all six exact changed postimages and the exact delta above.
Canonical branch receives this evidence only, not runtime code.

No actual browser/UI, MCP, external host, general AAC extraction,
full-frame arbitrary media or full regression claimed. No stable release,
full Kdenlive acceptance or core/spec status promotion.
