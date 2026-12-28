# KDL-MED11 source audio extraction — bounded native HTTP witness

Status: passed for the bounded synthetic MOV/PCM16 native path only.
Held candidate `9733b72bbc1f90a15ec9b1cbf56e1e2a91fec85a` tested product
`4e85b151232648dde4b1437327a77fb2d429dcbf`.
Execution session 58450, receipt chunk 92b593: exit 0, fixture exit 0,
all stages entered, last stage accepted, stage sequence valid, no HTTP
mismatch; owned group gone, temporary marker absent and temp removed.

Actual local HTTP acceptance:
- Independently generated/decoded synthetic MOV stereo PCM16, 48 kHz,
  96,000 samples per channel, source oracle exact.
- Actual upload, read-only plan, selected start sample 14,000 and
  count 22,000 per channel. Complete extracted WAV bytes and native
  registry metadata exact.
- Four invalid requests refused; changed metadata, one-use replay,
  unapproved recovery and missing pair recovery also refused.
- Completed recovery read-only; native bin-only project save/reopen;
  prior project and original media unchanged. Kernel loopback verified,
  owned service and temporary resources cleaned up.

Scope: diagnostic synthetic source only; no user media. This does
not verify AAC (the original supplemental requirement R26 calls for
AAC), browser, actual UI attachment, timeline render, external host,
MCP, or full regression. The native proof does not establish full
Kdenlive acceptance or change core 173/188 completion. Integrated
developer source must preserve exact tested preimages/postimages;
canonical evidence branch retains documentation only.
