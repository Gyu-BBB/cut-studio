# KDL-MON06 frame-to-bin saved copy — bounded native HTTP witness

Status: passed for the synthetic still-image capture path only.
Held candidate `115016120a52591186903934c20270ac991d8d81` tested product
`c06bd93a89d9247e4715307929ca49ba1cd6c332`.
Execution session 5417, receipt chunk d9603a: exit 0, fixture exit 0,
all stages entered, last stage accepted, stage sequence valid and no HTTP
mismatch; owned process group gone, temporary marker absent, temp removed.

Actual native HTTP acceptance:
- Two synthetic tagged PNG source images, 1280 x 720, with the
  independent analytical composite matching all 3,686,400 RGBA bytes
  (921,600 pixels) exactly. Output PNG profile and chunks exact.
- Actual capture, native read-only preview, project copy saved and
  reopened, registry and media GET exact, recovery read-only.
- Ten invalid or stale requests refused.
- Original project and sources unchanged; kernel loopback verified,
  owned server and temporary-resource cleanup verified.

This is scoped to synthetic stills; it does not establish arbitrary
video-frame capture, actual browser interaction, download gesture,
external-host compatibility, MCP, or full regression. This native
witness does not establish full Kdenlive acceptance or change the
core 173/188 completion. Product code is separately retained on its
feature branch. The combined developer and canonical branches receive
this receipt only: MED11 changed shared server/editor files, so a
separate reviewed merge and combined runtime verification are required
before claiming integration.
