# AI Comic Video Studio / AI 漫剧视频工具
Public technical utilities for subtitle timing, portrait montage composition and media preflight. These checks do not establish lip sync, visual realism or commercial-quality acceptance.
公开字幕时序、竖屏合成与媒体预检工具，不等于通过口型同步、画质、自然度或商业验收。

## Setup / 安装
Python 3; FFmpeg, FFprobe, and Noto Sans CJK SC fonts; `pip install -r requirements.txt` (only for motion analysis). All input media must be supplied by the operator with the necessary rights; no images, clips, model weights or customer data are included.
输入媒体须自备且有合法授权；不含人物图片、原始视频、模型权重或客户资料。

## Commands / 命令
- `python caption_qc.py INPUT.mp4 INPUT.srt --ass OUTPUT.ass`
- `python compose_montage.py --image IMAGE.png --audio VOICE.wav --srt INPUT.srt --offer OFFER.json --output OUTPUT.mp4` (`offer` JSON fields: `price`, `benefits`, `restriction`, `cta`; examples are not a factual business offer.)
- `python preflight_native_quality.py INPUT.mp4` (exit 2 rejects; exit 3 requires manual review).
- `python preflight_motion_gate.py INPUT.mp4 --duration 5` (motion-only triage).

Copyright reserved. Public visibility does not grant redistribution or commercial use. Third-party packages retain their own licenses.
保留版权，公开不等于授权再发布或商用；第三方依赖遵循各自许可。
