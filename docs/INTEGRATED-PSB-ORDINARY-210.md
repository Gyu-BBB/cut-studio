# Isolated ordinary exact PSB v2 integration

Developer base `4f0dcbced6233e265afd53b96f3099df340e3cbd`.
Adopted only the reviewed PSB ordinary-exact feature delta
from `d9d50ac`: `dfeb516` -> `36c60d9` followed by exact
owner-local nonblocking source capture `86ac971` -> `86df0dc`.
Both commits applied without conflict. The only shared server change
adds the two distinct native ordinary PSB routes; existing ordinary PSD,
sparse/nested PSB, PSD opacity, MLT v2 and MCP code are preserved.
Existing PSD report/import/export scripts gain explicit separate PSB
ordinary raster UI selection, digest consent and RAW export; no new
static asset allowlist entry or legacy reinterpretation.

The independent new profile admits only standard-order visible ordinary
3–5 layer RGB8 PSB v2 with exact source bounds, pixels, independent layer
opacity and composite; supports explicit RAW/RLE/ZIP/prediction read and
canonical RAW write, with strict owner-local stable source byte capture
and fail-before-publication checks. Distinct PSB vs PSD containers,
unknown structures, unsupported layer/alpha/color semantics, malformed
compression and stale registration/source identity are refused.
No general PSB/Photoshop compatibility or external SDK, actual native HTTP,
browser, renderer, MCP or full feature claim.

Focused pure run: 34 Python tests in 0.478s (process spawn and socket
bind/connect denied), including new ordinary PSB source/container,
canonical wire/compression/digest/registration and stale/FIFO refusal,
old ordinary PSD and sparse/nested/legacy PSB data cases, previous MLT
v2 and declaration MCP scope and PSD opacity. Nine Node mocked UI test
cases in 65.344ms (network denied) check new PSB exact import/export,
legacy ordinary PSD/nested PSB/editable PSB original routes and digest
headers, legacy ordinary PSD labels, previous stack opacity and MLT
v1/v2 export actions. All 43 passed with zero skips.
Four new exact reviewed product file hashes and ten prior product file
hashes were verified unchanged against their respective approved sources.

Specification 207 and prior independent actual receipts unchanged.
No version, release, main, live app, deployment or full regression
change. This is a source-only developer rehearsal pending independent
review.
