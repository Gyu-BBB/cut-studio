# Declarative visual effect packages v1

A package is an editable recipe, not an exported snapshot of a clip. Its JSON
declares a named panel of integer controls and how those controls bind to an
ordered list of Cut Studio filters. One control can feed multiple filter
parameters; for example the [sample](../examples/soft-mono.cutfx.json) binds
Edge Softness to both horizontal and vertical blur after grayscale. Users can
choose a different value each time they apply the package.

## Using a package

1. Select an image/video clip and expand **Effect packages (declarative)**.
2. Choose **Inspect and install manifest** and select the JSON file. Inspect the
   confirmation showing its name, ID and filters. Confirming installs it
   **disabled**, without editing any clip.
3. Select the package and click **Enable**. Adjust the controls then click
   **Append effects**. This appends the entire ordered list to the effect stack
   if it fits (maximum 8 filters); nothing is replaced.
4. Save normally. The project persists native filter parameters, not a package
   dependency. Disabling or removing a package does not change any applied
   effects. Edit or remove the applied filters in the normal effect stack.

## Manifest contract

JSON up to 24 KiB. Exact envelope: `schema: "cut-studio.effect-package"`,
`version: 1`, lowercase dotted/hyphenated `id`, printable plain `name`,
`contract: "visual-clip"`, `controls`, `filters`. Unknown/duplicate fields
and invalid IDs reject the entire manifest. IDs are unique in the local
catalog (20 max). The catalog is written atomically, and actions against a
manifest replaced with different contents require reloading the panel.

Each of 1–6 integer controls has exactly `id, label, type: "integer", min, max,
default`; the complete range must fit every native parameter it feeds. Each
of 1–3 filters has exactly `type, settings`. Provide each native setting as an
integer literal or `{"control":"control-id"}`. Every control must be used.

| Filter | Settings |
| --- | --- |
| `photoGray` | none |
| `gaussianBlur` | `x, y` each 0–24 |
| `posterize` | `levels` 2–32 |
| `sharpen` | `amount` 0–200, `radius` 1–6, `threshold` 0–64 |

This is a **visual-only declarative subset** of the editor's SDK milestone.
There is no audio contract, arbitrary third-party effect code, shader runtime,
external plugins, plugin-specific I/O callbacks, VST/UXP compatibility, or MCP
control. Package data cannot name files, URLs, assets, executable filters or
commands. The selected local JSON manifest is the only additional file read by
this UI. Filters use the existing preview/render implementations.

## Verification

Run `CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_effect_packages_browser.cjs`
on the Mac test environment. The test uses an isolated app profile, synthetic
color image and actual H.264 and PNG output; renders after reopening and
uninstalling are pixel-identical to renders before uninstall. It rejects
unknown fields, unsupported contracts, nonnative filter types/fields, invalid
ranges, duplicate keys/IDs, stale catalog references, oversize data and apply
while disabled.
