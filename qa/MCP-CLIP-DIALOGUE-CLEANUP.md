# AUD-09: exact native de-esser and dehum through local MCP

Use `--enable-clip-dialogue-cleanup-preview` for an explicit read-only
saved-settings preview. For a one-use private native project copy, launch:

    --approve-clip-dialogue-cleanup-copy SOURCE_ID CLIP_ID TRACK_ID REVISION SETTING_JSON

Example exact pair:

    {"dehum":{"enabled":true,"frequency":60},"deesser":{"enabled":true,"frequency":6500,"threshold":-20,"depth":8}}

`preview_clip_dialogue_cleanup` is exposed in either scoped launch,
and `apply_approved_clip_dialogue_cleanup_copy` is exposed only in
the approved-copy mode. Default MCP launch exposes neither tool. The
source project, media and other effects remain unchanged. For a change
to only one of the two effects, supply the other effect's unchanged
current settings in the same reviewed pair.

Only existing canonical native controls are accepted. Dehum frequency is
an exact integer 50 or 60 Hz, and the de-esser fields require finite
numbers at native five-decimal precision: frequency 4,500–9,500 Hz,
threshold −36 to −8 dBFS, depth 1–15 dB. Both enable switches are
strictly Boolean. Unknown fields, stale/changed approval, locked
tracks, malformed data, linked, retimed or crossfade-associated clips
are rejected. No media is read, verified or processed by MCP itself;
an actual later native render uses the normal audio graph. This does
not claim blanket voice denoise, mains harmonic removal, VST/AU
hosting, or identical algorithms between preview and export.

Actual Mac Chrome and official SDK: manual native inspector edits and
the MCP copy decoded bit-identical 99,840 stereo PCM24 frames. With a
48 kHz synthetic fixture (60 Hz hum, unselected 50 Hz, 500 Hz reference
and quiet/loud 6,500 Hz intervals), measured changes against bypass
were −103.373 dB at the exact synthetic 60 Hz bin, −4.531 dB on strong
6,500 Hz, 0.000 dB on its quiet interval, −0.012 dB on the 500 Hz
reference, and −0.219 dB at the unselected 50 Hz. These are controlled
fixture measurements, not real-speech or general dehum guarantees.
Original bytes and EQ/limiter settings were independently checked.

    PYTHONPATH=.:qa /path/to/pinned-sdk/python -B -m unittest \
       qa.test_mcp_clip_dialogue_cleanup qa.test_mcp_capability_report
    CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_MCP_QA_PYTHON=/path/to/pinned-sdk/python \
       nice -n 18 node qa/test_mcp_clip_dialogue_cleanup_browser.cjs
