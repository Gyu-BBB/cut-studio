# Fixed Apple DynamicsProcessor WAV copy (Apple Silicon, opt-in)

This is an offline copy tool, not a track insert, real-time plug-in host, VST3 bridge,
or generic AU loader. It instantiates only the Apple SDK DynamicsProcessor identity,
requires the exact reported 256-sample latency at 48 kHz, offsets that delay with a
bounded zero-padded input, and returns exactly the source clock length. It sets and
reads back all seven DSP parameters. The threshold is −15, −25 or −35 dB; 5 dB
headroom, unity expansion (−60 dB threshold), 1 ms attack, 50 ms release and 0 dB
makeup gain are fixed. Apple describes headroom as controlling compression amount
rather than exposing a fixed ratio, so this tool does not advertise one.

Build in the intended Apple Silicon checkout by operator choice only:
```sh
python3 -I -B apple_eq_local.py --build-dynamics
```
No compilation happens inside the application. The helper takes no source path and
passes synthetic/registered PCM only through stdin/stdout. Its exact output size,
finite values, PCM24 peak and FFprobe registration proof must pass before publication.
The dialog makes a separate WAV based on a registered original (48 kHz stereo PCM16
or PCM24, max 10 seconds). It does not change the original or place the copy on the
timeline; use the new asset explicitly. A saved copy records its recipe and precise
original PCM identity. Replay needs confirmation and refuses a changed original.
Clipped/unrepresentable output is rejected by the worker or PCM24 staging; no
proprietary binary or fixture is distributed.

References: installed macOS SDK AudioToolbox/audiounit AudioUnitParameters.h
(`kDynamicsProcessorParam_*`), AudioUnitProperties.h/AudioComponentDescription
(`kAudioUnitSubType_DynamicsProcessor`), AVAudioEngine offline manual rendering
and AUAudioUnit latency interfaces.

Mac proof uses low-priority isolated tests:
```sh
CUT_STUDIO_QA_DYNAMICS_WORKER="$PWD/.apple-dynamics-local-v1/worker" \
    nice -n 18 python3 -B qa/test_apple_offline_dynamics_worker.py
CUT_STUDIO_QA_LOOPBACK_ONLY=1 nice -n 18 node qa/test_apple_dynamics_asset_browser.cjs
```
The SDK-level acceptance checks independently generated tone, phase and endpoint
impulses, and repeatability at all three thresholds. Browser QA measures the
quiet-to-loud behavior independently and also matches direct Float32 worker
output within half a PCM24 LSB. It checks save/reopen, byte-exact state replay,
approval, unsupported arguments, source invariance and modified same-size PCM refusal.
