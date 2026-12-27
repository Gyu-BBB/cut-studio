# Held latest group/PSB coexistence correction
Latest baseline d27fb9d; exact tested prior group rehearsal49b46f5. The only
merge conflicts were static server/script allowlists: retain latest unused-bin
asset module and all old entries, add clip-groups; render-queue remains first.
Private ADD/UPDATE/ordinary-copy importer, current unused-bin and region modules,
PSB wire/publication API unchanged. Independent prior receipts remain scoped.

One new interaction requires separate acceptance: v2 grouped or empty-group
project cannot preserve positioned PSB special track/matte fields. Instead of
allowing confirmed registration before grouped mutation rollback, the exact
PSB positioned import UI now refuses v2/stray clipGroups before preview,
and captures project version, group-key absence, object identity, revision
and load generation in before-approval and after-confirm staleness checks.
Legacy modes unchanged. Existing confirmed-publication uncertainty and
registered-unapplied warning retained; no claim that concurrent user changes
after dispatch cannot leave a registration. Native export default validation
already refuses v2. No endpoint or registry writes added.

Prepared pure exact context/stale/gate-order tests, static syntax only.
HOLD latest adoption pending peer and fresh conflict-specific proof: real
served UI helper and existing report consent path under fixed synthetic
ordinary/v2 active/empty/adulterated states; no transport on unsupported
preflight, no confirmed transport after schema/reference/revision change,
ordinary v1 exact prior PSB route unaffected and registry/prior unchanged.
Not browser, full combined runtime, host or MCP proof.
