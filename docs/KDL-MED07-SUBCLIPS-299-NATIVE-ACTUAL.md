# KDL-MED07 named source ranges — bounded native HTTP witness

Status: passed for the fixed synthetic silent H.264 CFR source only.
Held candidate `91bafbe189b61d682309fd4cc5cb7f4a05d44389` tested product
`bfa448ba2412f650a2e27f00881f043363127e39`, superseding the NOT RUN
status in the separate pure-test receipt. Execution session 89580,
receipt chunk d8dac9: exit 0, fixture exit 0, all stages entered,
last stage accepted, valid sequence and no HTTP mismatch; owned group
gone, temporary marker absent, owned temporary resource removed.

Actual native HTTP acceptance:
- Four distinct independently decoded synthetic silent H.264 CFR source
  frame centers; native upload and exact source/metadata proof.
- Two named subclip ranges, native v3 copy save/reopen; headless insertion
  helper and native inserted graph save/reopen.
- Two actual PNG output frames; sampled center RGB within 3 levels of
  independent reference and alpha exact. Full-frame parity not tested.
- Seven initial invalid requests and three missing/stale save requests
  refused; changed metadata insertion refused.
- Prior project and original source unchanged, kernel loopback and
  owned server cleanup verified.

The actual browser and UI insertion, range planning/search workflow,
MCP, external-host compatibility and full regression remain unverified.
This bounded witness does not establish full Kdenlive MED07 or UX
acceptance, nor change the core 173/188 or supplemental completion counts.
Product code remains on its separate feature branch; combined developer
and canonical branches receive this evidence receipt only, because the
shared server/editor paths require a separately reviewed integration
and combined runtime verification before claiming integration.
