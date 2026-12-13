#!/usr/bin/env python3
"""
คลิปมุขแซวสไตล์รายการทีวี: "ม่วนจอยเกินไปปะพ่อ" (แนวตั้ง 9:16)
รัน:  python make_joke_tamoo.py SOURCE.mp4 out/tamoo_9x16.mp4 SFX.mp3
ใช้ฟังก์ชันจาก make_joke.py (ตัวหนังสือ 3D, ตราประทับ, เสียงตลกจากไฟล์ผู้ใช้)
"""
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageFilter

import make_joke as mj
from make_joke import Caption, emoji, seg_audio, sfx, stamp

mj.OW, mj.OH = OW, OH = 1080, 1920

# ตัวหนังสือโทนชมพู (ปกติ = ชมพูอ่อน, คำสำคัญ = ชมพูเข้ม)
import build_clip  # noqa: E402
build_clip.FACE.update({False: ((255, 240, 248), (255, 182, 218)), True: ((255, 150, 205), (255, 45, 145))})
build_clip.SIDE.update({False: ((225, 120, 170), (120, 30, 80)), True: ((200, 20, 110), (95, 0, 55))})
FPS, SR = 30, 48000
VCROP = "crop=404:720:436:0"  # ภาพแนวตั้งในกรอบแนวนอนของต้นฉบับ

# (ชนิด, เวลาต้นฉบับ, ยาว, ภาพ v=แนวตั้ง / land=แนวนอนเต็มจอ, คำบรรยาย, เอฟเฟกต์)
EDL = [
    ("play", 0.00, 3.00, "v", "คืนนี้ คอนเสิร์ต[ตาหมู พงษ์เทพ] 🎤", {}),
    ("play", 5.40, 1.00, "v", "[พ่อ]มาแล้ว!! 😳", {"punch": (0.50, 0.30, 1.30), "sfx": "u2"}),
    ("freeze", 6.50, 1.70, "v", "[ม่วนจอย]เกินไปปะ[พ่อ]!? 🤣", {"zoom": (0.35, 0.32, 1.45), "stamp": "ม่วนจอย!", "sfx": "u1", "sfx_at": 0.25}),
    ("play", 6.60, 2.90, "v", "เต้นไม่หยุดเลยจ้า 💃", {}),
    ("play", 9.50, 2.90, "v", "สงสัยชอบ[ตาหมู พงษ์เทพ]\nมากๆ 😍", {"hearts": True, "sfx": "u4"}),
    ("play", 15.00, 3.00, "v", "น้าๆ ก็[ม่วนจอย]นำ ✌️", {}),
    ("play", 19.00, 1.50, "v", "ส่วนคนนี้...\n[ม่วนกับของกิน] 🍗", {}),
    ("play", 26.00, 3.50, "land", "[ม่วน]ทั้งงาน! 🎉", {}),
    ("freeze", 6.50, 2.40, "v", "สรุป... [แฟนคลับตาหมู]\nตัวจริง 😆", {"zoom": (0.35, 0.32, 1.30), "stamp2": "จบทริปแบบม่วนจอย", "sfx": "u3"}),
]


def read_frames(path, t0, dur, mode):
    n = max(1, int(round(dur * FPS)))
    if mode == "v":
        vf = f"trim=start={t0}:duration={dur},setpts=PTS-STARTPTS,fps={FPS},{VCROP},scale={OW}:{OH}:flags=lanczos"
        size = (OW, OH)
    else:
        vf = f"trim=start={t0}:duration={dur},setpts=PTS-STARTPTS,fps={FPS},scale=1920:1080:flags=lanczos"
        size = (1920, 1080)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vf", vf, "-frames:v", str(n),
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    fr = [Image.fromarray(f) for f in np.frombuffer(raw, np.uint8).reshape(-1, size[1], size[0], 3)]
    while len(fr) < n:
        fr.append(fr[-1])
    if mode == "land":  # แนวนอน -> จัตุรัสกลางจอ + พื้นหลังเบลอ
        out = []
        for f in fr:
            sq = f.crop((420, 0, 1500, 1080))
            bg = f.crop((656, 0, 1264, 1080)).resize((135, 240), Image.BILINEAR)
            bg = bg.filter(ImageFilter.GaussianBlur(5)).resize((OW, OH), Image.BILINEAR).point(lambda v: int(v * 0.5))
            bg.paste(sq, (0, 420))
            out.append(bg)
        fr = out
    return fr[:n]


def zoom(img, cx, cy, s):
    if s <= 1.001:
        return img
    w, h = OW / s, OH / s
    x = min(max(cx * OW - w / 2, 0), OW - w)
    y = min(max(cy * OH - h / 2, 0), OH - h)
    return img.resize((OW, OH), Image.BICUBIC, box=(x, y, x + w, y + h))


def caption_bg(fr, im, y):
    """แถบมืดจางๆ หลังคำบรรยาย ให้อ่านง่ายบนภาพสว่าง"""
    pad = 30
    band = Image.new("RGBA", (OW, im.height + pad * 2), (0, 0, 0, 0))
    a = np.zeros((band.height, OW), np.uint8)
    a[:] = (np.sin(np.linspace(0, np.pi, band.height)) * 120).astype(np.uint8)[:, None]
    band.putalpha(Image.fromarray(a))
    fr.alpha_composite(band, (0, y - pad))


def main():
    src, out, _sfx = sys.argv[1], sys.argv[2], sys.argv[3]
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    tmp_v, tmp_a = out + ".v.mp4", out + ".a.wav"
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{OW}x{OH}",
                            "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "18", "-preset", "medium",
                            "-pix_fmt", "yuv420p", tmp_v], stdin=subprocess.PIPE)
    audio, cues, T = [], [], 0.0
    for kind, t0, dur, mode, text, fx in EDL:
        cap = Caption(text, 100, OW - 80) if text else None
        if kind == "play":
            frames = read_frames(src, t0, dur, mode)
            a = seg_audio(src, t0, dur, 1.0)
        else:
            frames = read_frames(src, t0, 0.05, mode)[:1] * int(round(dur * FPS))
            a = np.zeros((int(dur * SR), 2), np.float32)
        n = len(frames)
        need = int(round(n / FPS * SR))
        a = np.pad(a, ((0, max(0, need - len(a))), (0, 0)))[:need].copy()
        f = int(0.012 * SR)
        a[:f] *= np.linspace(0, 1, f)[:, None]
        a[-f:] *= np.linspace(1, 0, f)[:, None]
        audio.append(a)
        if "sfx" in fx:
            cues.append((T + fx.get("sfx_at", 0.05), fx["sfx"]))
        for i, fr in enumerate(frames):
            age = i / FPS
            if "zoom" in fx:
                cx, cy, s = fx["zoom"]
                p = 1 - (1 - min(age / 0.35, 1)) ** 3
                fr = zoom(fr, cx, cy, 1 + (s - 1) * p)
            if "punch" in fx:
                cx, cy, s = fx["punch"]
                sc = 1 + (s - 1) * min(age / 0.18, 1) - 0.06 * np.sin(min(age / 0.4, 1) * np.pi)
                fr = zoom(fr, cx, cy, sc)
                if age < 0.5:
                    dx = int(14 * np.sin(age * 70) * (1 - age / 0.5))
                    fr = fr.transform((OW, OH), Image.AFFINE, (1, 0, dx, 0, 1, 0))
            fr = fr.convert("RGBA")
            if fx.get("hearts"):
                mj.draw_hearts(fr, age)
            if "stamp" in fx and age > 0.25:
                st = stamp(fx["stamp"], age - 0.25)
                fr.alpha_composite(st, (OW // 2 - st.width // 2, 250 - st.height // 2))
            if "stamp2" in fx and age > 0.9:
                st = stamp(fx["stamp2"], age - 0.9, color=(20, 20, 20), angle=6, size=95)
                fr.alpha_composite(st, (OW // 2 - st.width // 2, 250 - st.height // 2))
            if cap:
                im = cap.image(age)
                y = OH - 330 - im.height // 2
                caption_bg(fr, cap.image(1.0), OH - 330 - cap.image(1.0).height // 2)
                fr.alpha_composite(im, ((OW - im.width) // 2, y))
            enc.stdin.write(fr.convert("RGB").tobytes())
        T += n / FPS
        print(f"{kind:6s} {t0:6.2f} -> จบที่ {T:6.2f}s  {text!r}")
    enc.stdin.close()
    enc.wait()

    mix = np.concatenate(audio)
    for at, k in cues:
        s = sfx(k)
        i0 = int(at * SR)
        i1 = min(len(mix), i0 + len(s))
        mix[i0:i1] *= 0.55
        mix[i0:i1] += s[: i1 - i0, None] * 0.9
    fo = int(0.4 * SR)
    mix[-fo:] *= np.linspace(1, 0, fo)[:, None]
    peak = np.abs(mix).max()
    if peak > 0.98:
        mix *= 0.98 / peak
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-", tmp_a],
                   input=mix.astype(np.float32).tobytes(), check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", tmp_v, "-i", tmp_a, "-map", "0:v", "-map", "1:a",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", out], check=True)
    os.remove(tmp_v)
    os.remove(tmp_a)
    print("เสร็จ:", out, f"{T:.2f}s")


if __name__ == "__main__":
    main()
