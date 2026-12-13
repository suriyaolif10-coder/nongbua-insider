#!/usr/bin/env python3
"""
คลิปมุขตลกสไตล์รายการทีวี/ยูทูปเบอร์: "ปากว่าตาขยิบ"
ตอนแรกบอกไม่ชอบ -> ผ่านไป 5 นาที -> มีความสุขสุดๆ
ส่งออก 16:9 (1920x1080) 30 fps  ใช้เสียงต้นฉบับ + เอฟเฟกต์เสียงตลก (สังเคราะห์เอง)

รัน:  python make_joke.py SOURCE.mp4 out/joke_16x9.mp4
แก้คำ: แก้ข้อความในตาราง EDL ด้านล่าง   [คำ] = คำสำคัญสีเหลืองเด้ง
"""
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "khoknongna_subs"))
from build_clip import Caption, chip, font, render_run, F_XBOLD  # noqa: E402

W, H, FPS, SR = 1920, 1080, 30, 48000
ARGS = [a for a in sys.argv[1:] if not a.startswith("--")]
VERT = "--vertical" in sys.argv  # แนวตั้ง 9:16 (1080x1920)
OW, OH = (1080, 1920) if VERT else (W, H)
VY = 420  # แนวตั้ง: ตำแหน่งบนของภาพวิดีโอสี่เหลี่ยมจัตุรัส
BAND = "crop=720:404:0:438"  # ภาพแนวนอนที่อยู่กลางคลิปแนวตั้ง (ตัดขอบดำ)
SHOW = None  # ชื่อรายการมุมจอ (None = ไม่แสดง)

# ชนิด: play = เล่นปกติ, freeze = ภาพนิ่ง (ซูม), card = ไตเติ้ลคั่น
# (ชนิด, เวลาต้นฉบับ, ความยาวต้นฉบับ/ความยาวนิ่ง, speed, รูปแบบภาพ, คำบรรยาย, เอฟเฟกต์)
EDL = [
    ("play", 0.00, 2.00, 1.0, "home", "ชวนไปดู[คอนเสิร์ต] 🎤", {}),
    ("play", 2.00, 2.00, 1.0, "band", "ตอนแรกบอกว่า...", {"vcx": 0.62}),
    ("freeze", 4.00, 1.80, 1.0, "band", "\"[ไม่ชอบ]หรอก\" 😒", {"zoom": (0.63, 0.42, 1.45), "stamp": "ไม่ชอบ!", "sfx": "u1", "sfx_at": 0.25, "gray": True, "vcx": 0.63}),
    ("card", 0, 1.10, 1.0, None, "", {"sfx": "whoosh"}),
    ("play", 12.10, 1.30, 1.0, "band", "ไหนว่า[ไม่ชอบ]??? 😂", {"punch": (0.75, 0.70, 1.35), "sfx": "u2", "vcx": 0.70}),
    ("play", 13.40, 1.60, 1.0, "band", "[มีความสุขสุดๆ] 😍", {"hearts": True, "sfx": "u4", "vcx": 0.62}),
    ("play", 15.00, 6.00, 2.0, "band", "ถ่ายไม่หยุดเลยจ้า 📱", {"vcx": 0.62}),
    ("play", 21.00, 6.40, 1.0, "band", "[แฟนคลับตัวจริง] ❤️", {"vcx": 0.55}),
    ("freeze", 12.50, 2.40, 1.0, "band", "สรุป... [ชอบมาก!] 😆", {"zoom": (0.75, 0.70, 1.30), "stamp2": "จบข่าว", "sfx": "u3", "vcx": 0.70}),
]


# ============================ ภาพ ============================
def read_frames(path, t0, dur, speed, mode):
    n = max(1, int(round(dur / speed * FPS)))
    crop = BAND + "," if mode == "band" else ""
    vf = f"trim=start={t0}:duration={dur},setpts=(PTS-STARTPTS)/{speed},fps={FPS},{crop}"
    if mode == "band":
        vf += f"scale={W}:{H}:flags=lanczos"
        size = (W, H)
    elif VERT:
        vf += f"scale={OW}:{OH}:flags=lanczos"
        size = (OW, OH)
    else:
        vf += "scale=608:1080:flags=lanczos"
        size = (608, H)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vf", vf, "-frames:v", str(n),
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    fr = np.frombuffer(raw, np.uint8).reshape(-1, size[1], size[0], 3)
    frames = [Image.fromarray(f) for f in fr]
    while len(frames) < n:
        frames.append(frames[-1])
    if mode == "home" and not VERT:  # คลิปแนวตั้ง: วางกลาง พื้นหลังเบลอ
        out = []
        for f in frames:
            bg = f.resize((W, int(W * 1080 / 608)), Image.BILINEAR).crop((0, 600, W, 600 + H))
            bg = bg.filter(ImageFilter.GaussianBlur(30)).point(lambda v: int(v * 0.6))
            bg.paste(f, ((W - 608) // 2, 0))
            out.append(bg)
        frames = out
    return frames[:n]


def zoom(img, cx, cy, s):
    if s <= 1.001:
        return img
    w, h = W / s, H / s
    x = min(max(cx * W - w / 2, 0), W - w)
    y = min(max(cy * H - h / 2, 0), H - h)
    return img.resize((W, H), Image.BICUBIC, box=(x, y, x + w, y + h))


def stamp(text, age, color=(230, 30, 40), angle=-12, size=150):
    f = font(F_XBOLD, size)
    tw = int(f.getlength(text))
    k = size / 150
    pad = int(40 * k)
    hh = int(250 * k)
    im = Image.new("RGBA", (tw + pad * 2 + 20, hh), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((10, 10, tw + pad * 2 + 10, hh - 10), radius=int(30 * k), outline=color + (255,),
                        width=max(6, int(14 * k)), fill=(255, 255, 255, 60))
    d.text((pad + 10, int(200 * k)), text, font=f, anchor="ls", fill=color + (255,))
    im = im.rotate(angle, expand=True, resample=Image.BICUBIC)
    # ปั๊มลงแรง: ใหญ่ -> พอดี
    a = max(age, 0)
    sc = 1.0 + 1.6 * np.exp(-a * 14)
    im = im.resize((int(im.width * sc), int(im.height * sc)), Image.BILINEAR)
    if a < 0.07:
        alpha = np.asarray(im.getchannel("A"), np.float32) * (a / 0.07)
        im.putalpha(Image.fromarray(alpha.astype(np.uint8)))
    return im


def to_vertical(fr, cx):
    """ภาพแนวนอน -> แนวตั้ง: จัตุรัส 1080 ตรงกลาง (ไม่ซูมเพิ่ม ภาพไม่แตกกว่าเดิม) + พื้นหลังเบลอ"""
    x = int(min(max(cx * W - 540, 0), W - 1080))
    sq = fr.crop((x, 0, x + 1080, 1080))
    bx = int(min(max(cx * W - 304, 0), W - 608))
    bg = fr.crop((bx, 0, bx + 608, 1080)).resize((135, 240), Image.BILINEAR)
    bg = bg.filter(ImageFilter.GaussianBlur(5)).resize((OW, OH), Image.BILINEAR).point(lambda v: int(v * 0.5))
    bg.paste(sq, (0, VY))
    return bg


def burst_bg(t):
    """พื้นหลังลำแสงหมุนแบบรายการทีวี"""
    W, H = OW, OH
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    ang = np.arctan2(yy - H / 2, xx - W / 2) + t * 1.2
    ray = (np.sin(ang * 12) > 0)
    c1 = np.array([255, 205, 0], np.float32)
    c2 = np.array([255, 120, 0], np.float32)
    img = np.where(ray[..., None], c1, c2)
    r = np.sqrt((xx - W / 2) ** 2 + (yy - H / 2) ** 2) / (W / 2)
    img = img * (1 - 0.35 * np.clip(r, 0, 1))[..., None]
    return Image.fromarray(img.astype(np.uint8))


_emoji = {}


def emoji(ch, size):
    k = (ch, size)
    if k not in _emoji:
        _emoji[k] = render_run(ch, "e", size)[0]
    return _emoji[k]


HEARTS = [(np.random.RandomState(i).rand(), np.random.RandomState(i + 50).rand()) for i in range(14)]


def draw_hearts(fr, age):
    for i, (rx, rd) in enumerate(HEARTS):
        a = age - rd * 0.8
        if a < 0:
            continue
        x = int(60 + rx * (OW - 220) + 40 * np.sin(a * 4 + i))
        y = int(OH + 80 - a * 650 * OH / 1080)
        sz = 70 + int(60 * rx)
        e = emoji("😍" if i % 3 == 0 else "❤️"[0], sz)
        fr.alpha_composite(e, (x, y))


def place_caption(fr, cap, age):
    im = cap.image(age)
    if VERT:
        fr.alpha_composite(im, ((OW - im.width) // 2, VY + 1080 + 60))
    else:
        fr.alpha_composite(im, ((W - im.width) // 2, H - 40 - im.height))


# ============================ เสียง ============================
# เสียงตลกจากไฟล์ผู้ใช้ (python make_joke.py SRC OUT SFX.mp3): เวลาเริ่ม-จบของแต่ละเสียงในไฟล์
USER_SFX = {"u1": (0.25, 1.40),   # เสียงกระแทก/ดนตรีสั้น
            "u2": (1.90, 3.10),   # "โอ้โห"
            "u3": (3.22, 5.95),   # เสียงดนตรียาว
            "u4": (6.02, 7.05)}   # "โอ้ว!"
SFX_FILE = ARGS[2] if len(ARGS) > 2 else None


def sfx(kind):
    if kind in USER_SFX:
        a, b = USER_SFX[kind]
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(a), "-to", str(b), "-i", SFX_FILE,
                              "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True, check=True).stdout
        x = np.frombuffer(raw, np.float32).copy()
        f = int(0.01 * SR)
        x[:f] *= np.linspace(0, 1, f)
        x[-f:] *= np.linspace(1, 0, f)
        return x / max(np.abs(x).max(), 1e-6) * 0.7
    t = np.arange(int(SR * {"scratch": 0.55, "whoosh": 0.6, "boing": 0.7, "ding": 1.2}[kind])) / SR
    rng = np.random.RandomState(1)
    if kind == "scratch":  # แผ่นเสียงสะดุด
        n = rng.randn(len(t))
        mod = np.sin(2 * np.pi * (6 + 10 * t) * t)
        sig = np.convolve(n, np.ones(6) / 6, "same") * (0.5 + 0.5 * mod)
        sig += 0.4 * np.sin(2 * np.pi * np.cumsum(300 + 900 * mod) / SR)
        env = np.minimum(t / 0.01, 1) * np.exp(-t * 4)
    elif kind == "whoosh":
        n = rng.randn(len(t))
        k = np.ones(20) / 20
        sig = np.convolve(n, k, "same")
        env = np.sin(np.pi * t / t[-1]) ** 2
    elif kind == "boing":
        f = 180 + 420 * t / t[-1] + 60 * np.sin(2 * np.pi * 14 * t) * np.exp(-t * 3)
        sig = np.sin(2 * np.pi * np.cumsum(f) / SR)
        env = np.minimum(t / 0.005, 1) * np.exp(-t * 4)
    else:  # ding
        sig = np.sin(2 * np.pi * 1760 * t) + 0.5 * np.sin(2 * np.pi * 2640 * t) + 0.25 * np.sin(2 * np.pi * 3520 * t)
        env = np.minimum(t / 0.003, 1) * np.exp(-t * 3.5)
    s = sig * env
    return (s / np.abs(s).max() * 0.6).astype(np.float32)


def seg_audio(path, t0, dur, speed):
    af = f"atrim=start={t0}:duration={dur},asetpts=PTS-STARTPTS"
    if speed != 1:
        af += f",atempo={speed}"
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-af", af, "-ac", "2", "-ar", str(SR),
                          "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, 2)


# ============================ ประกอบ ============================
def main():
    src, out = ARGS[0], ARGS[1]
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    tmp_v = out + ".v.mp4"
    tmp_a = out + ".a.wav"
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{OW}x{OH}",
                            "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "18", "-preset", "medium",
                            "-pix_fmt", "yuv420p", tmp_v], stdin=subprocess.PIPE)
    show_chip = chip(SHOW, 40) if SHOW else None
    show_big = Caption(SHOW, 130, OW - 100).image(1.0) if SHOW and VERT else None
    audio, cues = [], []
    T = 0.0
    for kind, t0, dur, speed, mode, text, fx in EDL:
        cap = Caption(text, 96 if not VERT else 100, 1700 if not VERT else OW - 80) if text else None
        if kind == "play":
            frames = read_frames(src, t0, dur, speed, mode)
            a = seg_audio(src, t0, dur, speed)
        elif kind == "freeze":
            base = read_frames(src, t0, 0.05, 1.0, mode)[0]
            if fx.get("gray"):
                g = base.convert("L").convert("RGB")
                base = Image.blend(base, g, 0.6)
            n = int(round(dur * FPS))
            frames = [base] * n
            a = np.zeros((int(dur * SR), 2), np.float32)
        else:  # card
            n = int(round(dur * FPS))
            frames = [burst_bg(i / FPS) for i in range(n)]
            a = np.zeros((int(dur * SR), 2), np.float32)
        n = len(frames)
        # ความยาวเสียงให้ตรงกับภาพ
        need = int(round(n / FPS * SR))
        a = np.pad(a, ((0, max(0, need - len(a))), (0, 0)))[:need].copy()
        fade = int(0.012 * SR)
        a[:fade] *= np.linspace(0, 1, fade)[:, None]
        a[-fade:] *= np.linspace(1, 0, fade)[:, None]
        audio.append(a)
        if "sfx" in fx:
            cues.append((T + fx.get("sfx_at", 0.0 if kind != "play" else 0.05), fx["sfx"]))

        for i, fr in enumerate(frames):
            age = i / FPS
            if kind == "freeze" and "zoom" in fx:
                cx, cy, s = fx["zoom"]
                p = min(age / 0.35, 1)
                p = 1 - (1 - p) ** 3
                fr = zoom(fr, cx, cy, 1 + (s - 1) * p)
            if "punch" in fx:
                cx, cy, s = fx["punch"]
                p = min(age / 0.18, 1)
                sc = 1 + (s - 1) * p - 0.06 * np.sin(min(age / 0.4, 1) * np.pi)
                fr = zoom(fr, cx, cy, sc)
                if age < 0.5:  # สั่นกล้อง
                    dx = int(14 * np.sin(age * 70) * (1 - age / 0.5))
                    fr = fr.transform((W, H), Image.AFFINE, (1, 0, dx, 0, 1, 0))
            if VERT and mode == "band":
                fr = to_vertical(fr, fx.get("vcx", 0.6))
            fr = fr.convert("RGBA")
            if kind == "card":
                c = Caption("🕐 [ผ่านไป 5 นาที...]", 150, OW - 80).image(age)
                fr.alpha_composite(c, ((OW - c.width) // 2, (OH - c.height) // 2))
            if fx.get("hearts"):
                draw_hearts(fr, age)
            if "stamp" in fx and age > 0.25:
                st = stamp(fx["stamp"], age - 0.25)
                if VERT:
                    fr.alpha_composite(st, (OW // 2 - st.width // 2, VY + 40 - (st.height - 300) // 2))
                else:
                    fr.alpha_composite(st, (W // 2 - st.width // 2 - 420, 180 - (st.height - 300) // 2))
            if "stamp2" in fx and age > 0.9:
                st = stamp(fx["stamp2"], age - 0.9, color=(20, 20, 20), angle=8)
                fr.alpha_composite(st, (300 - st.width // 2, (VY + 160 if VERT else 260) - st.height // 2))
            if "badge" in fx:
                b = chip(fx["badge"], 56)
                fr.alpha_composite(b, (OW - b.width - 40, VY + 30 if VERT else 50))
            if cap:
                place_caption(fr, cap, age)
            if kind != "card" and SHOW:
                if VERT:
                    fr.alpha_composite(show_big, ((OW - show_big.width) // 2, VY - show_big.height - 30))
                else:
                    fr.alpha_composite(show_chip, (40, 40))
            enc.stdin.write(fr.convert("RGB").tobytes())
        T += n / FPS
        print(f"{kind:6s} {t0:6.2f} -> จบที่ {T:6.2f}s  {text}")
    # ภาพกระพริบขาวตอนตัดเข้าการ์ดทำในเสียงแทน: ไม่ต้อง
    enc.stdin.close()
    enc.wait()

    mix = np.concatenate(audio)
    # ลดเสียงเพลงลงเล็กน้อยช่วงเอฟเฟกต์
    for at, k in cues:
        s = sfx(k)
        i0 = int(at * SR)
        i1 = min(len(mix), i0 + len(s))
        mix[i0:i1] *= 0.55
        mix[i0:i1] += s[: i1 - i0, None] * 0.9
    fo = int(0.4 * SR)  # เฟดท้ายคลิป
    mix[-fo:] *= np.linspace(1, 0, fo)[:, None]
    peak = np.abs(mix).max()
    if peak > 0.98:
        mix *= 0.98 / peak
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-",
                    tmp_a], input=mix.astype(np.float32).tobytes(), check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", tmp_v, "-i", tmp_a, "-map", "0:v", "-map", "1:a",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", out], check=True)
    os.remove(tmp_v)
    os.remove(tmp_a)
    print("เสร็จ:", out, f"{T:.2f}s")


if __name__ == "__main__":
    main()
