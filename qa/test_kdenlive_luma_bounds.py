"""Compare the bundled MLT stock effect with FFmpeg eq; no product mode implied."""
import json
import os
from pathlib import Path
import subprocess
import tempfile


def run(args):
    return subprocess.run(args, check=True, stdin=subprocess.DEVNULL, capture_output=True, timeout=25).stdout


def main():
    bundle = Path(os.environ["CUT_STUDIO_KDENLIVE_BUNDLE"])
    melt = bundle / "Contents/MacOS/melt"
    ff = os.environ.get("FFMPEG", "/opt/homebrew/bin/ffmpeg")
    # Structured Y/U/V patches include both legal-range ends, strongly colored
    # samples, neutral gray and deliberately out-of-legal-range full-range values.
    cols = (0, 16, 24, 60, 107, 145, 179, 215, 235, 255)
    width, height = 320, 180
    rawf = ("color=s=320x180:r=30,geq=lum='"
            + "+".join(f"{y}*eq(floor(X/32),{i})" for i, y in enumerate(cols))
            + "':cb='32+64*floor(Y/30)':cr='224-64*floor(Y/30)'")
    report = {}
    with tempfile.TemporaryDirectory(prefix="cut-kdenlive-luma-") as td:
        for level in ("tv", "pc"):
            src = Path(td) / f"{level}.mp4"
            tags = ["-color_range", level, "-colorspace", "bt709", "-color_trc", "bt709", "-color_primaries", "bt709"]
            run([ff, "-v", "error", "-f", "lavfi", "-i", rawf, "-frames:v", "3", "-c:v", "libx264",
                 "-qp", "0", "-pix_fmt", "yuv420p", *tags, "-threads", "1", str(src)])
            entries = {}
            for brightness in ("0", "0.20", "-0.20"):
                native = Path(td) / f"native-{level}-{brightness}.mkv"
                test = Path(td) / f"test-{level}-{brightness}.mkv"
                # An explicit matching 320×180 profile avoids hidden scaling.
                profile = Path(td) / "profile"
                profile.write_text("description=QA 320x180 30p\nframe_rate_num=30\nframe_rate_den=1\n"
                                   "width=320\nheight=180\nprogressive=1\nsample_aspect_num=1\n"
                                   "sample_aspect_den=1\ndisplay_aspect_num=16\ndisplay_aspect_den=9\ncolorspace=709\n")
                run([melt, "-profile", str(profile), str(src), "in=0", "out=2", "-filter", "avfilter.eq",
                     "av.brightness=" + brightness, "-consumer", "avformat:" + str(native),
                     "vcodec=ffv1", "an=1", "threads=1", "real_time=-1", "-silent"])
                run([ff, "-v", "error", "-i", str(src), "-vf", f"eq=brightness={brightness}",
                     "-c:v", "ffv1", "-threads", "1", str(test)])
                fmt = ["-frames:v", "1", "-pix_fmt", "yuv420p", "-f", "rawvideo", "-threads", "1", "-"]
                a, b = [run([ff, "-v", "error", "-i", str(file), *fmt]) for file in (native, test)]
                assert len(a) == len(b) == width * height * 3 // 2
                entries[brightness] = {
                    "maxDeltaYUV": [max(abs(x-y) for x, y in zip(a[i:j], b[i:j])) for i, j in
                                    [(0, 57600), (57600, 72000), (72000, 86400)]],
                    "stockY": [a[90*width+16+32*i] for i in range(len(cols))],
                    "candidateY": [b[90*width+16+32*i] for i in range(len(cols))],
                }
            report[level] = entries
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
