#!/usr/bin/env python3
"""Portrait illustration + existing dialogue montage. No lip-sync or real venue claim."""
import argparse
import base64
import json
import math
import re
import subprocess as sp
import tempfile
from pathlib import Path
from caption_qc import read_srt, to_ass, ass_time, safe_ass

def probe_duration(path):
    return float(json.loads(sp.check_output(["ffprobe","-v","error","-show_entries",
        "format=duration","-of","json",str(path)]))["format"]["duration"])

def label(start,end,text,style,layer=1):
    return f"Dialogue: {layer},{ass_time(start)},{ass_time(end)},{style},,0,0,0,,{text}\n"

def render(image, audio, srt, offer, output):
    image,audio,srt,output=map(lambda x:Path(x).resolve(),(image,audio,srt,output))
    product=json.loads(Path(offer).read_text(encoding="utf-8"))
    for key in ("price","benefits","restriction","cta"):
        if not product.get(key): raise ValueError("Missing required offer field: "+key)
    fps=24
    audio_duration=probe_duration(audio)
    if not 0 < audio_duration <= 90: raise ValueError("Expected a short dialogue less than or equal to 90s")
    card_at=math.ceil(audio_duration*fps)/fps
    duration=card_at+4.5
    levels=sp.run(["ffmpeg","-hide_banner","-i",str(audio),"-vn","-af","volumedetect","-f","null","-"],
                  capture_output=True,text=True,check=True).stderr
    match=re.search(r"max_volume:\s*(-?[0-9.]+) dB",levels)
    gain=0.0 if not match else max(0.0,min(5.0,-1.5-float(match[1])))
    frames=math.ceil(duration*fps)
    with tempfile.TemporaryDirectory() as tmp:
        tmp=Path(tmp)
        if image.suffix == ".b64":
            decoded=tmp/"reference.webp"
            decoded.write_bytes(base64.b64decode(image.read_text(encoding="ascii"),validate=True))
            image=decoded
        ass=tmp/"captions.ass"
        cues=read_srt(srt)
        if any(a<0 or b>card_at or a>=b for a,b,_ in cues):
            raise ValueError("Invalid subtitle timing")
        to_ass(cues,ass)
        content=ass.read_text("utf-8")
        styles="""Style: Label,Noto Sans CJK SC,38,&H00FFFFFF,&H00FFFFFF,&H001F232B,&H781A2027,-1,0,0,0,100,100,0,0,3,12,0,7,66,130,110,1
Style: Card,Noto Sans CJK SC,63,&H00FFFFFF,&H00FFFFFF,&H001A1B1D,&H801A1B1D,-1,0,0,0,100,100,0,0,1,3,0,8,65,155,0,1

"""
        content=content.replace("[Events]",styles+"[Events]")
        tag=lambda x,y,fs,col: r"{\an8\pos("+str(x)+","+str(y)+r")\fs"+str(fs)+r"\c&H"+col+"&}"
        center=490
        content+=label(0,card_at,"AI剧情演绎","Label")
        content+=label(card_at,duration,tag(center,360,56,"E4E3DE")+"周末双人套餐","Card")
        content+=label(card_at,duration,tag(center,485,144,"6DDBFF")+safe_ass(product["price"]),"Card")
        for i,b in enumerate(product["benefits"]):
            content+=label(card_at,duration,tag(center,725+i*108,62,"FFFFFF")+safe_ass(b),"Card")
        content+=label(card_at,duration,tag(center,1125,55,"6DDBFF")+safe_ass(product["cta"]),"Card")
        content+=label(card_at,duration,tag(center,1290,44,"FFFFFF")+r"\N".join(safe_ass(t) for t in product["restriction"]),"Card")
        ass.write_text(content,"utf-8")
        # 8% push-in with small horizontal camera shift; both full heads remain visible.
        motion=("scale=2160:3840:force_original_aspect_ratio=increase,crop=2160:3840,"
            "zoompan=z='1.015+0.065*sin(PI*on/"+str(frames)+")':"
            "x='(iw-iw/zoom)*(0.50+0.18*sin(2*PI*on/"+str(frames)+"))':"
            "y='(ih-ih/zoom)*0.28':d="+str(frames)+":s=1080x1920:fps=24,"
            "drawbox=x=0:y=0:w=iw:h=ih:color=0x171C24@0.90:t=fill:enable='gte(t,"+str(card_at)+")',"
            "ass=captions.ass")
        output.parent.mkdir(parents=True,exist_ok=True)
        sp.run(["ffmpeg","-hide_banner","-loglevel","error","-y","-i",str(image),"-i",str(audio),
            "-map","0:v:0","-map","1:a:0","-vf",motion,"-af",f"volume={gain}dB,apad","-t",str(duration),
            "-c:v","libx264","-preset","veryfast","-crf","22","-pix_fmt","yuv420p",
            "-threads","2","-c:a","aac","-b:a","128k","-movflags","+faststart",str(output)],
            cwd=tmp,check=True)
        print(json.dumps({"audio_duration":audio_duration,"offer_card_start":card_at,"render_duration":duration,"audio_gain_db":gain},ensure_ascii=False))

def main():
    p=argparse.ArgumentParser()
    for option in ("image","audio","srt","offer","output"): p.add_argument("--"+option,required=True)
    a=p.parse_args()
    render(a.image,a.audio,a.srt,a.offer,a.output)
if __name__=="__main__": main()
