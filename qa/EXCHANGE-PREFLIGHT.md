# QA-05 — Local exchange preflight

Open **Exchange → Project exchange preflight**, choose Final Cut FCPXML, FCP 7 XML, or CMX3600 EDL, then run. The check invokes the same supported-format validator and serializer as the matching regular export, on the current project and authorized local sources. It reports a format-specific blocker or omission counts without returning serialized XML/EDL, source paths, marker names or title contents, and it creates or downloads no file. Inspect the result before choosing the existing export action. Normal FCP 7 XML export and its confirmation now also report omitted markers and custom export ranges.

The result does not certify interoperability in Premiere, Final Cut, or another external editor. It covers the existing supported subset only; broader interchange, third-party validation, and approval of actual user projects are not assumed.

`node qa/test_exchange_preflight_browser.cjs` on Mac Chrome verifies clean FCPXML, format-specific omissions in all three formats, the two-active-video-track FCPXML blocker, scope wording in English, no paths/payloads in the preflight response and no saved-project or output-file changes. `python3 -B -m unittest qa.test_exchange_preflight qa.test_exchange` verifies sanitization and the existing exchange regression.
