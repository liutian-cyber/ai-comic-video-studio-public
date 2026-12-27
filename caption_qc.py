#!/usr/bin/env python3
"""Offline subtitle conversion and technical media QA (not perceptual QA)."""
import argparse
import array
import json
import math
import re
import subprocess
from pathlib import Path

STAMP = re.compile(r"(\d{2}):(\d{2}):(\d{2})[,.](\d{3})")
PUNCT = "，。！？、；：,.!?;:）】》”’…"
def seconds(value):
    h, m, s, ms = map(int, STAMP.fullmatch(value).groups())
    return 3600*h + 60*m + s + ms/1000

def read_srt(path):
    cues = []
    for block in re.split(r"\n\s*\n", path.read_text(encoding="utf-8-sig").strip()):
        lines = block.splitlines()
        start, end = lines[1].split(" --> ")
        cues.append((seconds(start), seconds(end), " ".join(lines[2:])))
    return cues

def ass_time(s):
    cs = round(s*100)
    return f"{cs//360000}:{cs//6000%60:02}:{cs//100%60:02}.{cs%100:02}"

def wrap_cn(text, limit=14):
    # Prefer punctuation or whitespace at a line boundary; never begin with closing punctuation.
    parts = []
    while len(text) > limit:
        candidates = [i+1 for i, c in enumerate(text[:limit]) if c in PUNCT+" " and i+1 >= limit//2]
        cut = candidates[-1] if candidates else limit
        while cut < len(text) and text[cut] in PUNCT:
            cut += 1
        parts.append(text[:cut].strip())
        text = text[cut:].strip()
    parts.append(text)
    return parts

def safe_ass(s):
    # ASS markup is not accepted from user dialogue.
    return s.replace("\\", "／").replace("{", "｛").replace("}", "｝")

def to_ass(cues, path):
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
ScaledBorderAndShadow: yes
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Dialogue,Noto Sans CJK SC,70,&H00F8F8F8,&H00FFFFFF,&H00182733,&H90182733,-1,0,0,0,100,100,0,0,1,5,2,2,70,150,440,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    out = [header]
    for start, end, text in cues:
        role = ""
        if text[:2] in ("男：","女："):
            role, text = text[0], text[2:]
        color = "&H00E7C06E&" if role == "男" else "&H009ACBF9&"
        # Role is separated visually. The dialogue wraps at Chinese phrase boundaries.
        prefix = ("{\\fs44\\c"+color+"}"+role+"主{\\fs70\\c&H00F8F8F8&}\\N") if role else ""
        rendered = prefix + "\\N".join(safe_ass(x) for x in wrap_cn(text))
        out.append(f"Dialogue: 0,{ass_time(start)},{ass_time(end)},Dialogue,,0,0,0,,{rendered}\n")
    path.write_text("".join(out), encoding="utf-8")

def audit(video, cues):
    info = json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(video)]))
    duration = float(info["format"]["duration"])
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    a = next(s for s in info["streams"] if s["codec_type"] == "audio")
    subprocess.run(["ffmpeg","-v","error","-xerror","-i",str(video),"-f","null","-"],check=True)
    samples = array.array("h", subprocess.check_output(["ffmpeg","-v","error","-i",str(video),"-vn","-ac","1","-ar","16000","-f","s16le","-"]))
    rows = []
    for i, (start,end,caption) in enumerate(cues):
        pcm = samples[round(start*16000):round(end*16000)]
        rms = math.sqrt(sum(x*x for x in pcm)/max(1,len(pcm)))
        db = 20*math.log10(max(rms,1)/32768)
        rows.append({"cue":i+1,"start":start,"end":end,"rms_dbfs":round(db,1),"caption":caption,
                     "valid_timing":0<=start<end<=duration+0.05 and (i==0 or start>=cues[i-1][1]),
                     "non_silent":db>-50})
    return {"duration_seconds":round(duration,3),"video":{k:v.get(k) for k in ("codec_name","width","height","r_frame_rate")},
            "audio":{k:a.get(k) for k in ("codec_name","sample_rate","channels")},
            "decode_ok":True,"technical_pass":all(x["valid_timing"] and x["non_silent"] for x in rows),
            "cues":rows,"limitations":"Non-silent energy is not intelligibility, dialogue alignment, pronunciation or naturalness. Visual and listening QA separately required."}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("video",type=Path)
    p.add_argument("srt",type=Path)
    p.add_argument("--ass",type=Path,required=True)
    args=p.parse_args()
    cues=read_srt(args.srt)
    to_ass(cues,args.ass)
    report=audit(args.video,cues)
    print(json.dumps(report,ensure_ascii=False,indent=2))
    return 0 if report["technical_pass"] else 1

if __name__=="__main__":
    raise SystemExit(main())
