# AUD-05: local MCP native clip low-level noise reduction

Enable `--enable-clip-noise-reduction-preview` to preview the exact saved
clip operation without reading media or writing files. The one-use private
write approval is:

    --approve-clip-noise-reduction-copy SOURCE_ID CLIP_ID TRACK_ID REVISION SETTING_JSON

For example, the exact required JSON object is

    {"enabled":true,"threshold":-36,"depth":12}

The mode exposes `preview_clip_noise_reduction` and (only with matching
operator approval) `apply_approved_clip_noise_reduction_copy`. Neither
tool is enabled at ordinary startup. The copy changes only the native
inspector's `audioFX.noiseReduction` block and writes a new private
project, not the original or any media. Native EQ, compressor, limiter
and other audio settings stay unchanged.

Specify Boolean enabled, a finite threshold from −55 to −20 dBFS and a
finite maximum reduction depth from 3 to 24 dB. Values must be exactly
representable to five native decimal places. Extra fields, stale or wrong
approvals, noncanonical snapshots, locked tracks and linked, retimed or
crossfade-associated audio are refused. This is a native low-level gate
(tone under the threshold is attenuated), not source separation or
removal of noise overlapping speech, nor a generic plugin host.

Official SDK 2.4.0 acceptance exercises the actual stdio tools and exact
settings in the saved copy. Mac Chrome manually set the same controls in
a separate project; submitted WAV render and approved MCP copy output
were bit-identical across 61,440 decoded stereo PCM24 sample frames.
Independent before/after level comparison measured a synthetic quiet
interval at −11.999 dB peak and −12.000 dB RMS change; a louder interval's
peak and RMS stayed unchanged. Native EQ and limiter stayed unchanged
and source project/media bytes were independently rechecked.

    PYTHONPATH=.:qa /path/to/pinned-sdk/python -B -m unittest \
       qa.test_mcp_clip_noise_reduction qa.test_mcp_capability_report
    CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_MCP_QA_PYTHON=/path/to/pinned-sdk/python \
       nice -n 18 node qa/test_mcp_clip_noise_reduction_browser.cjs
