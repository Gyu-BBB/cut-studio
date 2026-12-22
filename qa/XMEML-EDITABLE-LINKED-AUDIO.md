# xmeml: opt-in editable linked audio

Use **Export XML with linked audio** for native synchronized picture/sound
pairs already detached on the Cut Studio timeline. In the receiving Cut Studio
project, register both source videos and use **Import XML with separate
linked audio** to create a new editable copy. The picture and sound remain
separate native clips with a reciprocal link (which may be unlinked through
the ordinary clip editing tools). Only the explicit linked variant enables
this behavior. The old FCP 7 XML export and generic interchange preflight
still refuse detached audio; the old XML import keeps its implicit source
audio behavior.

The exported xmeml v5 uses the [Apple element catalog](https://developer.apple.com/library/archive/documentation/AppleApplications/Reference/FinalCutPro_XML/Elements/Elements.html)
link, linkclipref, mediatype, trackindex, clipindex and sourcetrack shapes.
Both sides must reciprocally point to both clip records in the ordinary
single-source pair. Timeline start/end and source in/out lengths, normalized
frame rate, track/clip indices, and source asset must all agree. Source
track index is one, actual local registered MP4/MOV is checked for one
non-attached video, one zero-origin 48 kHz mono/stereo stream and matching
reported integer frame rate. No XML path is opened; names only match
registered assets. Static Audio Levels gain is kept. Standalone WAV, titles
and sequence point markers are unchanged. Arbitrary stream selection,
independent audio timing, unsupported links, unlinked detached assets,
external media paths, multi-audio-stream/crossfade and other effect
interchange are not enabled by this feature. No host compatibility or
Premiere .prproj support is claimed.

Isolated Mac Chrome: two registered sources give four clip items and two
confirmed reciprocal links. Source in frames 9/15, record start frames
6/27, durations 15/18 and gain 0.50/0.75 are checked from the delivered XML
and saved project. Source index two is refused. Actual FFmpeg-decoded MP4
audio contains expected 530/710 Hz at amplitudes about 0.072/0.111, while
leading/gap tones and wrong-source frequencies are absent. The original
native project stays unchanged. Run:

    CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_xmeml_linked_audio_browser.cjs
    python3 -B -m unittest qa.test_exchange qa.test_exchange_preflight
