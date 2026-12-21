# MED-05: browser-compatible previews

The media bin source monitor and timeline resolve a compatible preview when the
original container/video/audio combination is not intended for the direct
browser path. This is a derivative; manual full and marked-range exports
continue to use the uploaded original. The optional editing proxy remains a
different derivative and overrides compatible preview only in proxy mode.

- H.264 4:2:0 MP4/M4V stays direct if it is silent or has mono/stereo AAC-LC.
  Compatible H.264 video with incompatible first audio also gets a
  browser-ready MP4, rather than letting the browser silently omit the audio.
- Compatible video derivatives map the first real video (not attached cover
  art) and first audio, when present. They encode H.264 4:2:0 with even sides
  fitting within 1280×1280 and stereo AAC-LC. The compatible audio derivative
  is AAC-LC/M4A; ALAC/M4A and non-PCM WAV are not assumed to decode directly.
  Conversion failure (including timeout) cleans the partial derivative and
  copied original before the import is registered.
- Scope: preserves the established extension allowlist; MXF is not added.
  Conversion depends on the installed FFmpeg's ability to decode the original.
  The browser derivative is SDR 8-bit and does not preserve an alpha channel,
  surround or alternate audio streams. This is not a claim of browser
  HDR/color/alpha fidelity or playback support in other browsers.

Run on the Mac:
```sh
node qa/test_browser_compatible_preview.cjs
node qa/test_browser_preview_codecs.cjs
```

The two tests launch real Chrome and a localhost server with temporary app
data, without access to production projects. The first uploads a synthetic
ProRes 422/PCM MOV through the app; source monitor and timeline decode its
H.264/AAC MP4 from the byte-range preview route. It then replaces only that test
preview with green video and a 913 Hz tone. Chrome plays the replaced preview
even after reopening, but full export (60 frames) and range export (15 frames)
still match the decoded pixel and PCM hashes from before the replacement. These
exports retain the red/cyan original and its 431 Hz tone. With the original
temporarily absent, full and range exports both refuse, even though the
preview exists. The original's file hash is unchanged.

The second test verifies real Chrome decodes newly transcoded H.264+ALAC MP4,
ALAC M4A and a 321×241 FFV1/Matroska asset (320×240 derivative). A normal
H.264/AAC MP4 still loads the original URL, without a derivative.
