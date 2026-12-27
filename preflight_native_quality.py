"""Fail closed on known low-resolution source / disallowed Qwen voice presets.
Use the ORIGINAL generator output, not an upscaled final export.
Dimensions are necessary, never sufficient evidence of sharpness or provenance.
"""
import argparse
import json
import subprocess
from pathlib import Path

def inspect(source: Path, speaker: str, min_resolution: int = 720):
    if min_resolution not in (720, 1080):
        raise ValueError("min_resolution must be 720 or 1080")
    min_width, min_height = {720: (720, 1280), 1080: (1080, 1920)}[min_resolution]
    data = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_streams", "-of", "json", str(source)
    ], timeout=15))
    v = data["streams"][0]
    w, h = int(v["width"]), int(v["height"])
    rotation = int(next((x["rotation"] for x in v.get("side_data_list", [])
                         if "rotation" in x), 0))
    if rotation % 180 == 90:
        w, h = h, w
    problems = []
    if rotation % 90:
        problems.append("unhandled_rotation")
    if v.get("sample_aspect_ratio") not in ("1:1", None, "N/A"):
        problems.append("non_square_pixels_need_review")
    # Full-frame vertical video with no enlargement; this is not for small inserts.
    if w < min_width or h < min_height:
        problems.append(f"source_cannot_fill_{min_width}x{min_height}_without_upscale")
    if w * 16 != h * 9:
        problems.append("source_not_9_16_full_frame")
    if speaker.strip().lower() in ("dylan", "eric"):
        problems.append("qwen_customvoice_regional_dialect_preset")
    return {
        "status": "REJECT" if problems else "HOLD_FOR_VISUAL_AND_LISTENING_REVIEW",
        "source_display_dimensions": [w, h],
        "minimum_native_dimensions": [min_width, min_height],
        "source_duration": v.get("duration"),
        "speaker": speaker,
        "reasons": problems,
        "limitation": "Original source provenance, actual sharpness, motion, lip sync and accent still require review. Do not use an enlarged export as source."
    }

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("--qwen-speaker", default="unknown",
                   help="Known source CustomVoice preset; unknown never passes listening review.")
    p.add_argument("--min-resolution", type=int, choices=(720, 1080), default=720,
                   help="Native short-edge pixel floor for full-frame 9:16 video (720 default).")
    args = p.parse_args()
    try:
        r = inspect(args.source, args.qwen_speaker, args.min_resolution)
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, IndexError) as e:
        r = {"status": "HOLD_FOR_MANUAL_REVIEW", "error": str(e)}
    print(json.dumps(r, ensure_ascii=False, indent=2))
    raise SystemExit(2 if r["status"] == "REJECT" else 3)
