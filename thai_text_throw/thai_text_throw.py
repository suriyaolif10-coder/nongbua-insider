#!/usr/bin/env python3
"""
เอฟเฟกต์ "ปาข้อความ" (Thai text throw) ด้วย moviepy

ข้อความพุ่งจากขวาไปซ้ายเหมือนถูกปา มี motion blur + speed lines
เด้ง (bounce) ตอนถึงกลางจอ แล้วค้างไว้ 2 วินาที จากนั้นพุ่งออกซ้าย

ติดตั้ง:
    pip install moviepy pillow numpy

รัน:
    python thai_text_throw.py input.mp4 output.mp4
    python thai_text_throw.py input.mp4 output.mp4 --font Kanit-ExtraBold.ttf

ฟอนต์: ถ้าไม่ระบุ --font สคริปต์จะดาวน์โหลด Kanit ExtraBold (Google Fonts, OFL)
มาไว้ข้างสคริปต์ให้อัตโนมัติ หรือใช้ฟอนต์ไทยตัวหนาอื่นที่มีในเครื่องก็ได้
(ต้องมี Pillow ที่รองรับ libraqm เพื่อจัดวางสระ/วรรณยุกต์ภาษาไทยให้ถูกต้อง
 ตรวจได้ด้วย: python -c "from PIL import features;print(features.check('raqm'))")
"""
import argparse
import json
import math
import os
import re
import subprocess
import urllib.request

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from moviepy import VideoClip, VideoFileClip

# ----------------------------- ตั้งค่า -----------------------------
LINES = ["มาพักผ่อน", "วันหยุด"]
START = 0.5          # เริ่มเอฟเฟกต์ (วินาที)
FLY = 0.45           # เวลาพุ่งจากขวาเข้ากลางจอ
BOUNCE = 0.55        # เวลาเด้งจนนิ่ง
HOLD = 2.0           # ค้างไว้
EXIT = 0.35          # เวลาพุ่งออกซ้าย (ตั้งเป็น 0 ถ้าอยากให้ค้างจนจบคลิป)
TEXT_WIDTH_RATIO = 0.90   # ความกว้างข้อความเทียบกับความกว้างจอ
FONT_URL_CSS = "https://fonts.googleapis.com/css2?family=Kanit:wght@800"
# -------------------------------------------------------------------


def get_font(path):
    if path:
        return path
    here = os.path.dirname(os.path.abspath(__file__))
    local = os.path.join(here, "Kanit-ExtraBold.ttf")
    if not os.path.exists(local):
        print("กำลังดาวน์โหลดฟอนต์ Kanit ExtraBold ...")
        css = urllib.request.urlopen(FONT_URL_CSS).read().decode()
        url = re.search(r"url\((https://[^)]+)\)", css).group(1)
        urllib.request.urlretrieve(url, local)
    return local


def video_rotation(path):
    """อ่านค่าหมุนภาพ (คลิปมือถือแนวตั้งมักเก็บเป็น landscape + rotation)"""
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream_side_data=rotation:stream_tags=rotate",
             "-of", "json", path], capture_output=True, text=True).stdout
        s = json.loads(out)["streams"][0]
        for sd in s.get("side_data_list", []):
            if "rotation" in sd:
                return int(sd["rotation"])
        return int(s.get("tags", {}).get("rotate", 0))
    except Exception:
        return 0


def star(draw, cx, cy, r, color):
    """ดาวประกาย 4 แฉก"""
    w = r * 0.22
    pts = [(cx, cy - r), (cx + w, cy - w), (cx + r, cy), (cx + w, cy + w),
           (cx, cy + r), (cx - w, cy + w), (cx - r, cy), (cx - w, cy - w)]
    draw.polygon(pts, fill=color)


def render_text_layer(frame_w, font_path):
    """สร้างภาพข้อความ RGBA: ตัวขาว ขอบดำหนา เงา"""
    target_w = frame_w * TEXT_WIDTH_RATIO
    size = 200
    font = ImageFont.truetype(font_path, size)
    widest = max(font.getbbox(l)[2] - font.getbbox(l)[0] for l in LINES)
    size = int(size * target_w / widest)
    font = ImageFont.truetype(font_path, size)

    stroke = max(4, int(size * 0.085))
    line_h = int(size * 1.12)
    pad = stroke * 4
    widths = [font.getbbox(l, stroke_width=stroke)[2] - font.getbbox(l, stroke_width=stroke)[0] for l in LINES]
    W = max(widths) + pad * 2
    H = line_h * len(LINES) + pad * 2 + int(size * 0.35)

    def draw_text(img, fill, stroke_fill, off=(0, 0)):
        d = ImageDraw.Draw(img)
        for i, l in enumerate(LINES):
            bb = font.getbbox(l, stroke_width=stroke)
            x = (W - (bb[2] - bb[0])) / 2 - bb[0] + off[0]
            y = pad + i * line_h + off[1]
            d.text((x, y), l, font=font, fill=fill, stroke_width=stroke,
                   stroke_fill=stroke_fill)

    # เงา (เลื่อนลงขวา + เบลอ)
    shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    so = int(size * 0.06)
    draw_text(shadow, (0, 0, 0, 170), (0, 0, 0, 170), (so, so))
    shadow = shadow.filter(ImageFilter.GaussianBlur(size * 0.04))

    text = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw_text(text, (255, 255, 255, 255), (0, 0, 0, 255))
    layer = Image.alpha_composite(shadow, text)
    return np.asarray(layer).astype(np.float32) / 255.0, size


def h_blur(rgba, length):
    """motion blur แนวนอน (box blur) บน premultiplied alpha"""
    L = int(length)
    if L < 2:
        return rgba
    a = rgba[..., 3:4]
    pm = np.concatenate([rgba[..., :3] * a, a], axis=2)
    pmp = np.pad(pm, ((0, 0), (L, L), (0, 0)))
    c = np.cumsum(pmp, axis=1, dtype=np.float32)
    c = np.concatenate([np.zeros_like(c[:, :1]), c], axis=1)
    out = (c[:, L:] - c[:, :-L]) / L      # กว้างขึ้น ~L px (จัดกึ่งกลางตอนวาง)
    rgb = np.where(out[..., 3:4] > 1e-4, out[..., :3] / np.maximum(out[..., 3:4], 1e-4), 0)
    return np.concatenate([rgb, out[..., 3:4]], axis=2)


def ease_out_cubic(p):
    return 1 - (1 - p) ** 3


def make_motion(frame_w, text_w):
    """ตำแหน่ง x (กึ่งกลางข้อความ เทียบกึ่งกลางจอ), squash, มุมเอียง ตามเวลา"""
    start_x = frame_w / 2 + text_w / 2 + 40           # อยู่นอกจอด้านขวา
    end_x = -(frame_w / 2 + text_w / 2 + 40)          # ออกนอกจอด้านซ้าย
    overshoot = -frame_w * 0.07                       # เลยกลางไปทางซ้ายนิดหน่อย

    def state(t):
        t = t - START
        if t < 0:
            return None
        if t < FLY:  # พุ่งเข้า
            p = ease_out_cubic(t / FLY)
            x = start_x + (overshoot - start_x) * p
            return x, 1.0, -4 * (1 - p)
        t -= FLY
        if t < BOUNCE:  # เด้งแบบสปริงหน่วง
            p = t / BOUNCE
            x = overshoot * math.cos(p * math.pi * 2.5) * math.exp(-p * 5)
            squash = 1 - 0.10 * math.exp(-p * 7) * abs(math.cos(p * math.pi * 2.5))
            return x, squash, 0.0
        t -= BOUNCE
        if t < HOLD or EXIT <= 0:  # ค้าง
            return 0.0, 1.0, 0.0
        t -= HOLD
        if t < EXIT:  # พุ่งออกซ้าย
            p = (t / EXIT) ** 2
            return end_x * p, 1.0, 3 * p
        return None

    return state


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--font", help="ไฟล์ฟอนต์ไทยตัวหนา (.ttf/.otf)")
    ap.add_argument("--crf", default="18")
    args = ap.parse_args()

    src = VideoFileClip(args.input)
    rot = video_rotation(args.input) % 360
    fh, fw = src.get_frame(0).shape[:2]
    if rot in (90, 270) and fw > fh:
        # คลิปมือถือแนวตั้ง: ffmpeg หมุนภาพให้แล้ว แต่ moviepy บางเวอร์ชันบีบภาพลงขนาด
        # แนวนอนเดิม -> โหลดใหม่โดยบอกขนาดแนวตั้งที่ถูกต้อง (กว้าง x สูง)
        src.close()
        src = VideoFileClip(args.input, target_resolution=(fh, fw))
        fh, fw = src.get_frame(0).shape[:2]
    print(f"ขนาดวิดีโอ {fw}x{fh} @ {src.fps:.2f}fps, rotation={rot}")

    layer, fsize = render_text_layer(fw, get_font(args.font))
    lh, lw = layer.shape[:2]
    state = make_motion(fw, lw)
    rng = np.random.default_rng(7)
    sparkles = [(rng.uniform(0.02, 0.98), rng.uniform(0.0, 1.0),
                 rng.uniform(0.35, 0.8), rng.uniform(0, 6.28)) for _ in range(9)]
    speed_lines = [(rng.uniform(0.1, 0.9), rng.uniform(0.4, 1.0), rng.uniform(2, 5))
                   for _ in range(14)]
    dt = 1.0 / src.fps

    def frame_fn(t):
        frame = src.get_frame(t)
        st = state(t)
        if st is None:
            return frame
        x, squash, angle = st
        prev = state(t - dt)
        vx = (x - prev[0]) / dt if prev else 0.0       # px/วินาที
        blur_len = min(abs(vx) * dt * 1.2, lw * 0.6)

        img = Image.fromarray((h_blur(layer, blur_len) * 255).astype(np.uint8), "RGBA")
        if squash != 1.0:
            img = img.resize((int(img.width * squash), int(img.height / squash)), Image.BILINEAR)
        if abs(angle) > 0.05:
            img = img.rotate(angle, resample=Image.BICUBIC, expand=True)

        over = Image.new("RGBA", (fw, fh), (0, 0, 0, 0))
        d = ImageDraw.Draw(over)
        cx = fw / 2 + x
        cy = fh * 0.42
        top = cy - lh / 2

        # speed lines ตามหลังข้อความ (ด้านขวา เพราะวิ่งไปซ้าย)
        speed = min(abs(vx) / (fw * 3.0), 1.0)
        if speed > 0.05:
            sign = 1 if vx < 0 else -1
            edge = cx + sign * lw * 0.1   # เริ่มใต้ตัวอักษร ลากยาวไปด้านหลัง
            for ry, rl, th in speed_lines:
                y = top + ry * lh
                length = rl * fw * 0.9 * min(1.0, speed * 1.5)
                x0 = edge + sign * rng.uniform(0, 40)
                a = int(230 * min(1.0, speed * 1.6))
                d.line([(x0, y), (x0 + sign * length, y)], fill=(255, 255, 255, a), width=int(th * fsize / 60))

        over.alpha_composite(img, (int(cx - img.width / 2), int(cy - img.height / 2)))

        # ประกายดาวเล็กๆ ระยิบระยับตอนนิ่ง
        if speed < 0.2:
            tt = t - START - FLY
            for sx, sy, ss, ph in sparkles:
                tw = 0.5 + 0.5 * math.sin(tt * 7 + ph)
                r = fsize * 0.24 * ss * (0.4 + 0.6 * tw)
                px = cx - lw / 2 + sx * lw
                py = top + sy * lh
                col = (255, 240, 150, int(255 * (0.4 + 0.6 * tw)))
                star(d, px, py, r, (0, 0, 0, col[3] // 2))  # ขอบดำบางๆ ให้ดาวเด่น
                star(d, px, py, r * 0.8, col)
                star(d, px, py, r * 0.35, (255, 255, 255, col[3]))

        ov = np.asarray(over).astype(np.float32) / 255.0
        a = ov[..., 3:4]
        out = frame.astype(np.float32) * (1 - a) + ov[..., :3] * 255 * a
        return out.astype(np.uint8)

    clip = VideoClip(frame_fn, duration=src.duration).with_fps(src.fps)
    if src.audio is not None:
        clip = clip.with_audio(src.audio)
    clip.write_videofile(args.output, codec="libx264", audio_codec="aac",
                         preset="medium", ffmpeg_params=["-crf", args.crf, "-pix_fmt", "yuv420p"])


if __name__ == "__main__":
    main()
