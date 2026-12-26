# KDL-OUT-04 partial — lossless stereo FLAC edit-mix export

New explicit full/range FLAC buttons in standard render settings and range
dialog, Korean/English labels, same current-page render queue, distinct
.flac output and safe local download path. Fixed software FLAC, 48 kHz
stereo, S32 encoder input quantized to 24-bit PCM, compression level 5.
Uses existing WAV audio-only timeline mix (including effects, gain, mute,
solo, gaps and existing master limiter), no new mix path, no video encode,
no source modification or project schema change. No playback/measurement,
normalization, output FPS/size/bitrate or hardware setting advertised for
this profile; private/MCP export profile remains unchanged. Encoder list
must explicitly contain FLAC before scheduling; no codec fallback.
Pre-publication independent first-block STREAMINFO gate verifies 48 kHz,
2 channels, 24 bits and exact selected timeline sample count. A wrong/missing
header refuses publication. This is structural verification, not a full
bitstream CRC/decoder integrity proof.

Primary evidence: FFmpeg n7.1.1 [FLAC encoder](https://raw.githubusercontent.com/FFmpeg/FFmpeg/n7.1.1/libavcodec/flacenc.c)
S32 input with 24 raw bits shifts eight bits; [PCM encoder](https://raw.githubusercontent.com/FFmpeg/FFmpeg/n7.1.1/libavcodec/pcm.c)
PCM24 also S32; [output raw bit option](https://raw.githubusercontent.com/FFmpeg/FFmpeg/n7.1.1/fftools/ffmpeg_opt.c).
FLAC STREAMINFO field order: [RFC 9639](https://www.rfc-editor.org/rfc/rfc9639.html).
No claim that these source observations establish actual mix PCM equality;
that requires independent decoding.

Prepared three Python and two Node deterministic tests (not run due held
pure runtime). Source/syntax/diff checks only. Held native acceptance:
tiny fixed nonmusical 48k stereo synthetic PCM (no real music/media),
native registration, known timeline mix whole and nonzero range, ordinary
WAV and FLAC exports of each, independent FFprobe and decoding to PCM24
compare every sample, range length, channels, gap/impulse oracle; verify
4 outputs and unchanged input/prior project with exact local downloads.
No external client/host/browser/MCP, MP3/ALAC/OGG, multichannel/mono,
loudness normalization, performance benchmark or complete KDL-OUT-04 claim.
