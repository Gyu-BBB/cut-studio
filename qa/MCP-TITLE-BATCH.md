### Native title fields in MCP approved transactions

Both the property batch and mixed cut/property transaction accept
`title_alignment` (`text_align`: `left`, `center` or `right`) and
`title_color` (`color_hex`: opaque six-digit `#RRGGBB`).
Use an existing ordinary title's saved clip and track IDs. These two fields
can change together on one title, but duplicate writes to the same title
field and dependencies between a cut and property target remain rejected.
Text, source identifiers, paths and upload are not accepted or returned.

The same existing saved-title validators serve single-action and batch
commands; there is no API alias for arbitrary typography. The existing modes,
revision checks, one-use exact ordered whole-plan approval, eight-step cap and
private non-overwrite copy publisher are unchanged. A rejected title action
after a valid cut or transform produces no new project.

Official SDK exercise includes no-op rollback, property-only pair, mixed
cut/transform/title plan, duplicate field, changed ordered approval, and
redaction. The isolated Mac Chrome proof loads the actual MCP mixed result,
checks the saved trim, and verifies decoded title position and RGB against a
separately saved native-inspector control.
