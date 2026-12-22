# MOV-family AAC: sample-exact source trims for ordinary exports

The original 48 kHz AAC-LC stream gets a sample-clock certificate only when the
container and selected audio start at zero and decoder frame timestamps match
decoded sample counts continuously. Only one mono/stereo AAC stream in a local
MOV, MP4, M4V or M4A qualifies. The allowed original is at most 30 seconds.
Seek-free prefix decoding preserves AAC decoder/priming context. Source trims and
program placement use integer sample counts; declared source audio end prevents
including final encoder padding. Picture seeking and proxy behavior are unchanged
when an independent original audio input is used for H.264 MP4.

Supported path: ordinary 1× H.264 MP4, PCM24 WAV and float WAV track-stem export,
with at most 120 seconds of aggregate decoded source prefixes. Other formats,
sample rates, reverse/retime and over-budget timelines stay on the ordinary
paths without a sample-exact claim. No change to existing master limiter or
AAC re-encode; PCM before/after output coding is not generally identical.

The synthetic Mac Chrome test uses real AAC encoding, short VFR AVC, fractional
millisecond project positions and separate audible stereo channels. It compares
both WAV export types against independently decoded input samples after project
placement and confirms VFR MP4 picture hold and zero best-fit AAC lag at 48 kHz.
This does not establish MED-10 long phone capture acceptance.

## Long phone original acquisition checkpoint

No rights-clear >5 minute candidate with original phone-container VFR and known
audio/video sync events was verified. Only the first and last 1 MiB per file
were read to check the metadata of the longer [Immich public-domain test
assets](https://github.com/immich-app/test-assets): `train.mov` (iPhone 12 Pro,
1920×1080 HEVC with AAC 44.1 kHz, 21.738333 s / 34,941,781 bytes);
`eiffel-tower.mp4` (22.616236 s); `waterfall.mp4` (10.358733 s). Packet/media
proof was not run from sparse files. [Accord's phone dataset](https://huggingface.co/datasets/BE2R/accord-phone-rig)
has some relevant frame timing durations but is released as image archives,
not original camera A/V. [UT Austin LIVE UGC-HDR](https://live.ece.utexas.edu/research/LIVE_UGC_HDR/index.html)
does not publicly identify a qualifying clip's duration, event timing and size;
access requires a separate form submission. [Wikimedia's long phone
clip](https://commons.wikimedia.org/wiki/File:Shooting_selfie_video_with_a_phone.ogv)
is not the original phone bitstream. None substitute for a genuine native
long-form sync fixture.

Follow-up search found a first-hand [iPhone XR report](https://forum.videohelp.com/threads/403069-Some-videos-of-my-Iphone-camera-don-t-fit-all-the-screen)
with 5m38s of VFR HEVC and stereo AAC metadata, but no licensed complete
file with calibrated sync events. [EgoADL's own acquisition guide](https://github.com/Samsonsjarkal/EgoADL)
uses a GoPro for image recording and a compressed copy for annotation;
the smartphone supplies sensor/audio data, not the tested camera stream.
[Time-Lapse Artifacts' real-time report](https://maxwellinked.github.io/time-lapse-artifacts/real-time-recordings.html)
lists 4K long takes with sound but explicitly disclaims independent
camera-original and calibrated alignment proof, and lists multi-GB
sources. These are useful leads, not validation files; no large or
unlicensed source was downloaded.

The authors' [Jiku synchronization ground truth](https://protyposis.github.io/JikuMVD-SynchronizationGroundTruth/)
is another possible research lead: its alignments use audio across devices
and the authors explicitly report that physical audio/video offsets depend
on each camera's distance from the scene. The [hosting catalog](https://traces.cs.umass.edu/docs/traces/multimedia/#the-jiku-mobile-video-dataset)
links a download script and selective archive, but no candidate's unaltered
phone VFR, separate visible/audio event reference, and redistribution license
were verified together; the selective archive was not accessible when checked.
The catalog's website license alone does not prove rights to every event clip.
No downloader or large dataset was fetched.
