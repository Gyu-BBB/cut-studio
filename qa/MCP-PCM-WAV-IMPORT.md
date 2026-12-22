# MED-03: local MCP PCM WAV registration

An operator places a mode-0600 `TOKEN.wav` file in the mode-0700
`mcp-media-import` directory of the selected private Cut Studio data root.
The operator enables `--approve-audio-import TOKEN SHA256` for one exact file
and calls `apply_approved_audio_import` with that opaque token. The receipt
contains only the asset ID, duration, channels, rate and bit depth. No caller
path, audio bytes, original name or source URL crosses MCP.

The subset is 48 kHz PCM16/24 mono or stereo, at most 30 seconds, classic RIFF
or explicit PCM WAVE_FORMAT_EXTENSIBLE, with only a format and one complete
sample data chunk. Other metadata/chunks, codecs or rates are not approved.
Cut Studio uses existing native registration in private staging, verifies its
exact audio sample clock and bytes, then publishes original WAV and metadata
without overwrite or derivative. Projects are unchanged until a person
attaches and saves the asset using the normal editor.

Run the focused official SDK and Chrome comparison:
`CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_MCP_QA_PYTHON=... node qa/test_mcp_audio_import_browser.cjs`.
Use `CUT_STUDIO_QA_REQUIRE_MCP_AUDIO_DIALOG=1` in the integrated build to require
the native registered-audio attach dialog. Without that switch, a pre-dialog
feature branch can separately test the real attach API and real editor
placement, save, reopen and WAV export.
