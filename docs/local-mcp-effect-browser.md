# UI-08: native effect browser search

The opt-in `--enable-effect-browser` local stdio mode exposes
`search_native_effects`. Example:

```json
{"language":"en","query":"highlightglow","declared_favorites":["highlightGlow"],"favorites_only":true}
```

It matches the actual native effect panel (rather than the general command
picker). The panel and fixed data-only adapter share effect types, labels,
aliases, the native NFKC/case-insensitive multi-term and compact-string
search, fixed insertion order, and filtering by favorites. Results report
the built-in type, localized label and declared favorite boolean. The
native panel has no independent category/ranking system, so this API does
not invent one.

Favorites are caller-supplied only. It cannot inspect or change actual
browser preferences, resolve dynamic/project-specific effects, execute
plugins, apply effects, read projects/media, or connect to a live browser.
Unknown effect IDs, duplicate favorites, invalid types or unavailability of
the existing fixed local Node runtime fail closed.

Actual Mac Chrome and official SDK verification: 27 bilingual compact
alias/favorites comparisons, actual native toggles, reload persistence and
removal inside a synthetic isolated store, with no project mutation or
effect application. Existing native effect search/apply/save and UI-09
static command picker regressions pass. Offline source archive allowlist
also retains this app-owned data-only adapter and its native browser parser.
MCP coverage is bounded read-only discovery, not full live UI control.
