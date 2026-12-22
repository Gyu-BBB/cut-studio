"""Opt-in diagnostics for only the three fixed native Apple audio workers."""
import argparse
import json
import math
from pathlib import Path
import struct
import tempfile
import wave

import apple_au_preflight
import apple_eq_local as effects

PLANS = {
    "eq": ("nbeq", False, {"gainDb": -6, "centerHz": 1000}, (8500, 19000, 1000, -6.0, .30)),
    "highpass": ("hpas", True, {"cutoffHz": 120}, (8500, 19000, 20, -31.0, 3.0)),
    "dynamics": ("dcmp", "dynamics", {"thresholdDb": -25}, (8500, 19000, 1000, -14.2, .5)),
}
RATE = 48000
FRAMES = 24000


def _amplitude(samples, frequency, start, stop):
    phase = math.tau * frequency / RATE
    return math.hypot(
        sum(samples[i] * math.cos(i * phase) for i in range(start, stop)),
        sum(samples[i] * math.sin(i * phase) for i in range(start, stop)),
    )


def inspect(mode):
    if type(mode) is not str or mode not in PLANS:
        raise ValueError("Unsupported fixed Apple audio effect.")
    subtype, helper, recipe, criteria = PLANS[mode]
    declaration = next((row for row in apple_au_preflight.inspect()["units"] if row["subtype"] == subtype), {})
    result = {"schema": "cut-studio.fixed-apple-au-self-check.v1", "effect": mode,
              "component": {"type": "aufx", "subtype": subtype, "manufacturer": "appl"},
              "systemManifestVersion": declaration.get("manifestVersion"),
              "liveComponentVersion": None, "fixedRecipe": recipe, "frames": FRAMES,
              "exercisedAudio": "generated-signal-only", "thirdPartyHosting": False}
    if not effects.available(helper):
        return {**result, "status": "worker-unavailable"}

    a, b, frequency, expected, tolerance = criteria
    try:
        with tempfile.TemporaryDirectory(prefix="cut-au-diagnostic-") as tmp:
            original, generated = Path(tmp) / "fixed.wav", Path(tmp) / "output.wav"
            amplitude = .65 if mode == "dynamics" else .14
            source = [round(amplitude * math.sin(i * math.tau * frequency / RATE) * 32768) for i in range(FRAMES)]
            interleaved = tuple(v for sample in source for v in (sample, sample // 2))
            with wave.open(str(original), "wb") as f:
                f.setparams((2, 2, RATE, FRAMES, "NONE", "not compressed"))
                f.writeframes(struct.pack(f"<{len(interleaved)}h", *interleaved))
            asset = {"type": "audio", "appleEqPcmSource": {"frames": FRAMES, "bits": 16}}
            if mode == "eq":
                proof = effects.derive(asset, original, recipe["gainDb"], generated, center=recipe["centerHz"])
            elif mode == "highpass":
                proof = effects.derive_highpass(asset, original, recipe["cutoffHz"], generated)
            else:
                proof = effects.derive_dynamics(asset, original, recipe["thresholdDb"], generated)
            with wave.open(str(generated), "rb") as f:
                if (f.getnchannels(), f.getsampwidth(), f.getframerate(), f.getnframes()) != (2, 3, RATE, FRAMES):
                    return {**result, "status": "output-check-failed"}
                out = f.readframes(FRAMES)
            if (proof["frames"] != FRAMES or any(proof.get(k) != v for k, v in recipe.items())
                    or len(out) != FRAMES * 6):
                return {**result, "status": "output-check-failed"}
            levels = []
            for ch in range(2):
                native = [int.from_bytes(out[i:i + 3], "little", signed=True) / (1 << 23)
                          for i in range(ch * 3, len(out), 6)]
                original_samples = [v / 32768 for v in interleaved[ch::2]]
                ratio = _amplitude(native, frequency, a, b) / _amplitude(original_samples, frequency, a, b)
                if ratio <= 0:
                    return {**result, "status": "signal-check-failed"}
                levels.append(20 * math.log10(ratio))
            if any(abs(level - expected) > tolerance for level in levels):
                return {**result, "status": "signal-check-failed"}
    except (OSError, ValueError, EOFError, wave.Error):
        return {**result, "status": "worker-failed-or-busy"}
    return {**result, "status": "signal-verified", "toneHz": frequency,
            "measuredGainDb": [round(level, 3) for level in levels]}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("effect", choices=PLANS)
    print(json.dumps(inspect(cli.parse_args().effect), indent=2))


if __name__ == "__main__":
    main()
