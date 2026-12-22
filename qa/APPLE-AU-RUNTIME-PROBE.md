# Local self-check for the three fixed Apple audio workers

If the optional app-local worker for the chosen effect is already built,
`python3 -E -s -B apple_au_runtime_probe.py eq` (or `highpass`, `dynamics`)
will exercise it on a half-second generated stereo tone. The app exposes the
same diagnostic at its protected local POST /api/audio/apple-au-self-check
with exactly `{"effect":"eq","approve":true}`. Neither path uses a registered
original, writes a project/media asset, installs a worker, or enumerates other
plug-ins. Outputs are temporary and removed after each test.

The existing receipt check and worker process deadline are reused. A passing
status proves one exact filter recipe, bounded PCM duration and measured tone
gain on this machine; it does not constitute vendor plug-in validation. The
component code and the system manifest version are reported separately from
live unit version (not queried and consequently null). Worker unavailable,
busy/failure, bad output and implausible gain are not readiness outcomes.

The disposable Mac Chrome test uses all three local workers; it confirms
the supported expected gains (−6, −31.038, and −14.201 dB per channel),
a missing receipt isolates only its worker, and saved project/media/export
bytes remain unchanged. It intentionally renames only the disposable
Dynamics receipt and always restores it; explicit
CUT_STUDIO_QA_DISPOSABLE_AU=1 is mandatory. The separate
test_apple_au_worker_failure_browser.cjs tests actual after-output HiPass
nonzero exit and timeout against the project/media write route.
