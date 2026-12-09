#!/usr/bin/env python3
"""
ตัดคลิปเปิดรายการ "โคก หนอง นา Next Step" + ซับไตเติ้ลสไตล์วาไรตี้ (ขาว ขอบดำหนา คำสำคัญสีเหลืองเด้ง)
ส่งออก 2 แบบ: 16:9 (1920x1080) และ 9:16 (1080x1920)

ติดตั้ง:  pip install numpy pillow     (และต้องมี ffmpeg)
รัน:
    python build_clip.py PRESENTER.mp4 FARM.mp4 out_dir/

แก้คำในซับ: แก้เฉพาะข้อความในตาราง SUBS / SECTIONS ด้านล่างแล้วรันใหม่
  [คำ]  = คำสำคัญ (สีเหลือง ขยาย 110% เด้ง)
  \n    = ขึ้นบรรทัดใหม่
"""
import os
import subprocess
import sys
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
F_BOLD = os.path.join(HERE, "fonts", "Kanit-Bold.ttf")
F_XBOLD = os.path.join(HERE, "fonts", "Kanit-ExtraBold.ttf")
F_EMOJI = os.path.join(HERE, "fonts", "NotoColorEmoji.ttf")
FPS = 30
SR = 48000
YELLOW = (255, 222, 0)
WHITE = (255, 255, 255)

OUTPUTS = ["16x9"]  # ใส่ "9x16" เพิ่มถ้าต้องการแนวตั้ง
A_OFFSET = 3.0  # คลิปพิธีกรเริ่มที่วินาทีที่ 3 ของคลิปตัด (หลังไตเติ้ลเปิด)

# ---------------- ซับตามเสียงพูด (เวลา = เวลาในคลิปพิธีกร) ----------------
SUBS = [
    (0.28, 1.50, "สวัสดีครับ"),
    (1.74, 4.05, "[ธันวานี้] ไม่มีที่ไปใช่ไหม"),
    (4.43, 5.82, "[โคก หนอง นา] ของเราวันนี้ 🌾"),
    (5.88, 7.58, "พร้อมแล้วที่จะจัดกิจกรรม"),
    (7.96, 9.50, "ต้อนรับ[ปีใหม่] 🎄"),
    (9.93, 12.40, "วันนี้เราจะพาทุกท่านนะครับ"),
    (12.89, 14.06, "มาชม[โคก หนอง นา]"),
    (14.29, 15.10, "จาก[ศูนย์เรียนรู้]เล็กๆ"),
    (15.28, 16.50, "ตอนนี้กลายเป็น"),
    (16.76, 18.25, "[แหล่งท่องเที่ยว]ของชุมชนแล้ว"),
    (18.70, 20.10, "ไปชมกันเลยครับ"),
]

# ---------------- ช่วงภาพ (ไม่มีเสียงพูด) : ป้ายหัวข้อ + ข้อความตามสคริปต์ ----------------
# (เริ่ม, จบ, ป้ายมุมจอ, ข้อความ)   เวลา = เวลาในคลิปตัด
SECTIONS = [
    (24.30, 28.10, "📍 CHECK IN", "📍 จุด[เช็คอิน]\nถ่ายรูปกับป้ายไม้"),
    (28.25, 30.50, "SHARE", "พาชม [หนอง]"),
    (30.58, 32.35, "SHARE", "พาชม หนอง - [นา] 🌾"),
    (32.41, 33.80, "SHARE", "พาชม หนอง - นา - [โคก]"),
    (33.86, 35.35, "SHARE", "ชวน[แชร์]"),
    (35.45, 39.20, "🎁 GIFT", "🎁 รับ[ของขวัญ]\nผักสดๆ จากแปลง"),
    (39.35, 43.10, "", "🎄 ชวนมาเทศกาล[คริสต์มาส ปีใหม่]\n[ธันวาคม 2569]"),
]

TITLE = ["[โคก หนอง นา] Next Step",
         "จากแปลงเรียนรู้ สู่การท่องเที่ยวชุมชน",
         "ต.กุดดู่ อ.โนนสัง จ.[หนองบัวลำภู] By BANYEN"]
TITLE_POP = "[มาแล้วครับ!]"

# ---------------- ลำดับภาพ ----------------
# (src, เริ่มในต้นฉบับ, ความยาวต้นฉบับ, ความเร็ว, โหมด 9:16, cx)
#   still = ภาพนิ่งซูมช้าๆ ; crop = ครอปกลาง ; fit = ภาพเต็มกว้าง + พื้นหลังเบลอ
EDL = [
    ("Bstill", 0.70, 3.00, 1.0, "crop", 0.50),   # ผู้หญิงยิ้มกลางทุ่งดอกเหลือง (ไตเติ้ล)
    ("A", 0.00, 12.89, 1.0, "crop", 0.42),       # พิธีกร
    ("B", 3.90, 1.40, 1.0, "crop", 0.50),        # หนองน้ำ
    ("B", 10.50, 1.50, 1.0, "crop", 0.50),       # โคก/ต้นไม้
    ("B", 12.50, 1.40, 1.0, "fit", 0.50),        # มุมกว้างแปลงนา
    ("B", 15.00, 1.21, 1.0, "crop", 0.55),       # เดินในแปลง
    ("A", 18.40, 2.78, 1.0, "crop", 0.42),       # พิธีกร "ไปชมกันเลยครับ"
    ("B", 5.90, 4.00, 1.0, "fit", 0.50),         # CHECK IN: ป้ายไม้
    ("B", 1.50, 2.40, 1.0, "crop", 0.50),        # SHARE: หนอง
    ("B", 13.85, 1.00, 0.55, "fit", 0.50),       # SHARE: นา
    ("B", 11.20, 1.25, 0.86, "crop", 0.50),       # SHARE: โคก
    ("B", 16.00, 0.85, 0.55, "crop", 0.55),      # SHARE: ชวนแชร์
    ("B", 17.20, 1.70, 0.44, "crop", 0.50),      # GIFT: ถือแตงกวา (เริ่มหลังรอยตัด 17.17 จบก่อนต้นฉบับมืดลง)
    ("Bstill", 0.30, 4.00, 1.0, "crop", 0.50),   # ปิด: ผู้หญิงกลางทุ่ง
]


# ============================ ตัวหนังสือ ============================
def is_emoji(ch):
    return ord(ch) >= 0x2600


def parse(line):
    """'มาชม[โคก หนอง นา] 🌾' -> [(text, kind)] kind: n / k / e"""
    runs, buf, kw = [], "", False
    for ch in line:
        if ch == "[" or ch == "]":
            if buf:
                runs.append((buf, "k" if kw else "n"))
            buf, kw = "", ch == "["
        elif is_emoji(ch) or ch == "️":
            if ch == "️":
                continue
            if buf:
                runs.append((buf, "k" if kw else "n"))
            buf = ""
            runs.append((ch, "e"))
        else:
            buf += ch
    if buf:
        runs.append((buf, "k" if kw else "n"))
    return runs


_font_cache = {}


def font(path, size):
    k = (path, size)
    if k not in _font_cache:
        _font_cache[k] = ImageFont.truetype(path, size)
    return _font_cache[k]


def render_run(text, kind, size):
    """คืนภาพ RGBA และตำแหน่ง baseline (y)"""
    if kind == "e":
        ef = font(F_EMOJI, 109)
        im = Image.new("RGBA", (150, 150), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((10, 10), text, font=ef, embedded_color=True)
        im = im.crop(im.getbbox())
        h = int(size * 0.95)
        im = im.resize((int(im.width * h / im.height), h), Image.LANCZOS)
        pad = int(size * 0.12)
        out = Image.new("RGBA", (im.width + pad * 2, im.height + pad * 2), (0, 0, 0, 0))
        out.paste(im, (pad, pad), im)
        return out, int(size * 0.80) + pad
    s = int(size * 1.10) if kind == "k" else size
    f = font(F_XBOLD if kind == "k" else F_BOLD, s)
    return text3d(text, f, s, kind == "k")


# ตัวหนังสือมีมิติ: หน้าไล่สี + ขอบดำหนา + ความหนาแบบ 3D (extrude) + ไฮไลต์ขอบบน + เงา
FACE = {False: ((255, 255, 255), (214, 224, 238)), True: ((255, 244, 120), (255, 176, 0))}
SIDE = {False: ((150, 160, 185), (55, 60, 85)), True: ((225, 120, 0), (120, 50, 0))}


def text3d(text, f, s, kw):
    stroke = max(3, int(s * 0.065))
    depth = max(4, int(s * 0.13))
    asc, desc = f.getmetrics()
    w = int(f.getlength(text)) + stroke * 2 + depth + 24
    hgt = asc + desc + stroke * 2 + depth + int(s * 0.40)
    base = stroke + int(s * 0.25) + asc
    x0 = stroke + 8

    def mask(dx=0, dy=0, sw=0):
        m = Image.new("L", (w, hgt), 0)
        ImageDraw.Draw(m).text((x0 + dx, base + dy), text, font=f, anchor="ls", fill=255,
                               stroke_width=sw, stroke_fill=255)
        return m

    out = Image.new("RGBA", (w, hgt), (0, 0, 0, 0))
    # เงาฟุ้ง
    sh = mask(depth + s * 0.06, depth + s * 0.10, stroke).filter(ImageFilter.GaussianBlur(s * 0.07))
    out.paste((0, 0, 0, 255), (0, 0), sh.point(lambda v: int(v * 0.55)))
    # ความหนา (ชั้นซ้อนลงขวา-ล่าง ไล่สีเข้มขึ้น) + ขอบดำรอบนอกสุด
    c0, c1 = SIDE[kw]
    out.paste((0, 0, 0), (0, 0), mask(depth * 0.7, depth, stroke + 2))
    for i in range(depth, 0, -1):
        t = i / depth
        col = tuple(int(c0[j] * (1 - t) + c1[j] * t) for j in range(3))
        out.paste(col, (0, 0), mask(i * 0.7, i, stroke))
    # ขอบดำหน้า (บางกว่าเดิม ให้เห็นความหนา)
    out.paste((0, 0, 0), (0, 0), mask(0, 0, stroke))
    # หน้าตัวอักษรไล่สีบน->ล่าง
    top, bot = FACE[kw]
    yy = np.linspace(0, 1, hgt)[:, None]
    g0 = (base - asc) / hgt
    g1 = base / hgt
    tt = np.clip((yy - g0) / max(g1 - g0, 1e-3), 0, 1)
    grad = np.zeros((hgt, w, 3), np.uint8)
    for j in range(3):
        grad[..., j] = (top[j] * (1 - tt) + bot[j] * tt).astype(np.uint8)
    face = mask()
    out.paste(Image.fromarray(grad), (0, 0), face)
    # ไฮไลต์ขอบบน (bevel)
    hl = np.clip(np.asarray(face, np.int16) - np.asarray(mask(0, max(2, s // 28)), np.int16), 0, 255)
    out.paste((255, 255, 255), (0, 0), Image.fromarray((hl * 0.75).astype(np.uint8)))
    return out, base


class Caption:
    """ข้อความหลายบรรทัด: บรรทัดเด้งเข้า + คำสำคัญเด้งซ้ำ 110%"""

    def __init__(self, text, size, max_w):
        self.lines = []
        lines = text.split("\n")
        while True:
            built = []
            for ln in lines:
                runs = [render_run(t, k, size) + (k,) for t, k in parse(ln)]
                built.append(runs)
            widest = max(sum(r[0].width for r in runs) for runs in built)
            if widest <= max_w or size < 30:
                break
            size = int(size * max_w / widest * 0.98)
        self.lines = built
        self.size = size

    def image(self, age):
        """age = เวลาตั้งแต่ข้อความขึ้น (วินาที)"""
        rows = []
        for li, runs in enumerate(self.lines):
            parts = []
            for ri, (im, base, kind) in enumerate(runs):
                if kind in "ke":
                    a = age - 0.10 - 0.05 * ri   # คำสำคัญเด้งตามหลังเล็กน้อย
                    sc = 1.0 + 0.25 * np.exp(-max(a, 0) * 9) * (a > 0) if a > 0 else 0.85
                    if sc != 1.0:
                        im = im.resize((max(1, int(im.width * sc)), max(1, int(im.height * sc))), Image.BILINEAR)
                        base = int(base * sc)
                parts.append((im, base))
            above = max(b for _, b in parts)
            below = max(im.height - b for im, b in parts)
            w = sum(im.width for im, _ in parts) - 10 * (len(parts) - 1)
            row = Image.new("RGBA", (w, above + below), (0, 0, 0, 0))
            x = 0
            for im, b in parts:
                row.alpha_composite(im, (x, above - b))
                x += im.width - 10
            rows.append(row)
        gap = -int(self.size * 0.50)
        W = max(r.width for r in rows)
        H = sum(r.height for r in rows) + gap * (len(rows) - 1)
        out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        y = 0
        for r in rows:
            out.alpha_composite(r, ((W - r.width) // 2, y))
            y += r.height + gap
        # เด้งทั้งบรรทัดตอนขึ้น (Pop-up)
        if age < 0.30:
            p = age / 0.30
            sc = 0.6 + 0.4 * p + 0.12 * np.sin(p * np.pi)
            out = out.resize((max(1, int(W * sc)), max(1, int(H * sc))), Image.BILINEAR)
        return out


def chip(label, size):
    f = font(F_XBOLD, size)
    runs = parse(label)
    ims = []
    for t, k in runs:
        if k == "e":
            im, _ = render_run(t, "e", size)
            ims.append(im.crop((int(size * 0.12), int(size * 0.12), im.width - int(size * 0.12), im.height - int(size * 0.12))))
        else:
            w = int(f.getlength(t))
            im = Image.new("RGBA", (w, int(size * 1.4)), (0, 0, 0, 0))
            ImageDraw.Draw(im).text((0, int(size * 1.1)), t, font=f, anchor="ls", fill=(0, 0, 0))
            ims.append(im)
    pad = int(size * 0.5)
    W = sum(i.width for i in ims) + pad * 2 + int(size * 0.2) * (len(ims) - 1)
    H = int(size * 1.6)
    out = Image.new("RGBA", (W + 8, H + 8), (0, 0, 0, 0))
    d = ImageDraw.Draw(out)
    d.rounded_rectangle((6, 6, W + 6, H + 6), radius=H // 2, fill=(0, 0, 0, 120))
    d.rounded_rectangle((0, 0, W, H), radius=H // 2, fill=YELLOW + (255,), outline=(0, 0, 0), width=4)
    x = pad
    for im in ims:
        out.alpha_composite(im, (x, (H - im.height) // 2))
        x += im.width + int(size * 0.2)
    return out


# ============================ ภาพ ============================
def read_segment(path, t0, dur, speed):
    n = max(1, int(round(dur / speed * FPS)))
    vf = f"trim=start={t0}:duration={dur},setpts=(PTS-STARTPTS)/{speed}"
    if speed < 1:
        vf += f",minterpolate=fps={FPS}:mi_mode=blend"
    vf += f",fps={FPS},scale=1920:1080:flags=lanczos"
    cmd = ["ffmpeg", "-v", "error", "-i", path, "-vf", vf,  # ตัดแบบแม่นยำ
           "-frames:v", str(n), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    fr = np.frombuffer(raw, np.uint8).reshape(-1, 1080, 1920, 3)
    frames = [Image.fromarray(f) for f in fr]
    while len(frames) < n:
        frames.append(frames[-1])
    return frames[:n]


def read_still(path, t):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t}", "-i", path, "-frames:v", "1",
                          "-vf", "scale=1920:1080", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, check=True).stdout
    return Image.frombytes("RGB", (1920, 1080), raw)


def kenburns(img, p):
    z = 1.0 + 0.08 * p
    cw, ch = 1920 / z, 1080 / z
    cx, cy = 960, 540
    return img.transform((1920, 1080), Image.EXTENT, (cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2),
                         Image.BICUBIC)


def to_vertical(img, mode, cx):
    if mode == "crop":
        w = 1080 * 1080 / 1920
        x = min(max(cx * 1920 - w / 2, 0), 1920 - w)
        return img.resize((1080, 1920), Image.BICUBIC, box=(x, 0, x + w, 1080))
    # fit: ภาพเต็มกว้างกลางจอ + พื้นหลังภาพเดียวกันเบลอ
    bg = img.resize((240, 135)).filter(ImageFilter.GaussianBlur(6))
    w = 1080 * 135 / 1920 * 240 / 135
    bg = bg.resize((1080, 1920), Image.BICUBIC, box=(120 - 135 * 9 / 32, 0, 120 + 135 * 9 / 32, 135))
    bg = Image.eval(bg, lambda v: int(v * 0.6))
    fg = img.resize((1080, 608), Image.BICUBIC)
    bg.paste(fg, (0, 656))
    return bg


# ============================ เสียง ============================
def ks(freq, dur, seed, bright=0.5, decay=0.996):
    """Karplus-Strong (เวกเตอร์) = เสียงพิณ"""
    rng = np.random.default_rng(seed)
    p = max(2, int(SR / freq))
    n = int(SR * dur)
    out = np.zeros(n + p * 2, np.float32)
    nz = rng.uniform(-1, 1, p).astype(np.float32)
    out[:p] = np.convolve(nz, [bright, 1 - bright], "same")
    s = p
    while s < n:
        e = min(s + p - 1, n)
        out[s:e] = decay * 0.5 * (out[s - p:e - p] + out[s - p + 1:e - p + 1])
        s = e
    out = out[:n]
    out[:120] *= np.linspace(0, 1, 120)
    return out


def make_music(dur):
    N = int(SR * dur)
    t = np.arange(N) / SR
    # แคน: โดรน A + E
    dr = np.zeros(N)
    for k, f0 in enumerate((110, 164.8, 220)):
        ph = 2 * np.pi * f0 * t + 0.002 * np.sin(2 * np.pi * 4.6 * t + k) * 50
        for h in range(1, 10):
            dr += (1 / h) * (1.2 if h % 2 else 0.8) * np.sin(h * ph + k * h)
    dr *= (0.7 + 0.3 * np.sin(2 * np.pi * t / 2.8) ** 2) * 0.05
    # พิณ: ลายเพนทาโทนิก วนซ้ำ
    sc = [220, 261.6, 293.7, 329.6, 392, 440, 523.3, 587.3, 659.3]
    pat = [4, 5, 6, 5, 4, 3, 4, None, 6, 7, 8, 7, 6, 5, 4, None,
           3, 4, 5, 4, 3, 2, 3, None, 4, 3, 2, 1, 0, 2, 0, None]
    beat = 60 / 96 / 2
    phin = np.zeros(N, np.float32)
    i = 0
    tt = 0.2
    while tt < dur - 0.5:
        nidx = pat[i % len(pat)]
        if nidx is not None:
            s = ks(sc[nidx], 1.6, i) * (0.55 if i % 2 == 0 else 0.42)
            a = int(tt * SR)
            phin[a:a + len(s)] += s[: N - a]
        if i % 4 == 0:  # สายโดรนของพิณ
            s = ks(110, 1.2, 1000 + i, bright=0.3) * 0.2
            a = int(tt * SR)
            phin[a:a + len(s)] += s[: N - a]
        i += 1
        tt += beat
    # ฉิ่ง
    ching = np.zeros(N, np.float32)
    rng = np.random.default_rng(4)
    for k in range(int(dur / (beat * 4))):
        a = int((0.2 + k * beat * 4) * SR)
        m = int(0.25 * SR)
        tm = np.arange(m) / SR
        s = (np.sin(2 * np.pi * 2630 * tm) + 0.6 * np.sin(2 * np.pi * 3910 * tm)) * np.exp(-tm * 18)
        s *= 0.07 if k % 2 else 0.11
        ching[a:a + m] += s[: max(0, N - a)]
    mix = phin * 0.5 + dr + ching
    return mix / (np.abs(mix).max() + 1e-9)


def pop_sfx():
    m = int(0.09 * SR)
    tm = np.arange(m) / SR
    f = 900 * np.exp(-tm * 25) + 300
    return (np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tm * 40) * 0.25).astype(np.float32)


def read_audio(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", str(SR),
                          "-f", "s16le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768


def build_audio(a_path, total, cue_times, out_wav):
    N = int(SR * total)
    speech = np.zeros(N, np.float32)
    a = read_audio(a_path)
    i = int(A_OFFSET * SR)
    speech[i:i + len(a)] = a[: N - i]
    speech *= 0.85 / (np.abs(speech).max() + 1e-9)
    music = make_music(total)
    t = np.arange(N) / SR
    talk = ((t > A_OFFSET - 0.3) & (t < A_OFFSET + len(a) / SR + 0.2)).astype(np.float32)
    talk = np.convolve(talk, np.ones(SR // 3) / (SR // 3), "same")
    gain = 0.38 - 0.26 * talk                         # เพลงเบาลงตอนพูด
    gain *= np.clip(t / 0.6, 0, 1) * np.clip((total - t) / 1.5, 0, 1)
    music = music * gain
    sfx = np.zeros(N, np.float32)
    p = pop_sfx()
    for c in cue_times:
        j = int(c * SR)
        sfx[j:j + len(p)] += p[: max(0, N - j)]
    mix = np.clip(speech + music + sfx, -1, 1)
    st = np.stack([mix, mix], 1)
    with wave.open(out_wav, "wb") as w:
        w.setnchannels(2), w.setsampwidth(2), w.setframerate(SR)
        w.writeframes((st * 32767).astype(np.int16).tobytes())


# ============================ ประกอบ ============================
def main():
    a_path, b_path, out_dir = sys.argv[1], sys.argv[2], sys.argv[3]
    os.makedirs(out_dir, exist_ok=True)
    total = sum(d / s for _, _, d, s, _, _ in EDL)
    print(f"ความยาวคลิป {total:.2f} วินาที")

    # ข้อความทั้งหมดบนไทม์ไลน์: (start, end, text, chip)
    events = [(A_OFFSET + s, A_OFFSET + e, txt, "") for s, e, txt in SUBS]
    events += [(s, e, txt, c) for s, e, c, txt in SECTIONS]

    layouts = {
        "16x9": dict(W=1920, H=1080, sub_size=76, sub_max=1600, sub_y=905, chip_xy=(70, 60), chip_size=40,
                     title_y=330, t_sizes=(118, 62, 46), t_max=1700),
        "9x16": dict(W=1080, H=1920, sub_size=78, sub_max=940, sub_y=1390, chip_xy=(60, 230), chip_size=40,
                     title_y=640, t_sizes=(96, 54, 40), t_max=960),
    }
    layouts = {k: v for k, v in layouts.items() if k in OUTPUTS}
    caps = {k: {} for k in layouts}
    for k, L in layouts.items():
        for ev in events:
            caps[k][ev[2]] = Caption(ev[2], L["sub_size"], L["sub_max"])
        caps[k]["__title"] = [Caption(TITLE[0], L["t_sizes"][0], L["t_max"]),
                              Caption(TITLE[1], L["t_sizes"][1], L["t_max"]),
                              Caption(TITLE[2], L["t_sizes"][2], L["t_max"])]
        caps[k]["__pop"] = Caption(TITLE_POP, int(L["t_sizes"][0] * 0.8), L["t_max"])
        caps[k]["__chips"] = {c: chip(c, L["chip_size"]) for _, _, c, _ in SECTIONS if c}

    wav = os.path.join(out_dir, "_audio.wav")
    cues = []  # ไม่ใส่เสียงเอฟเฟกต์ตอนข้อความขึ้น
    build_audio(a_path, total, cues, wav)

    writers = {}
    for k, L in layouts.items():
        writers[k] = subprocess.Popen(
            ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{L['W']}x{L['H']}",
             "-r", str(FPS), "-i", "-", "-i", wav, "-c:v", "libx264", "-preset", "medium", "-crf", "18",
             "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
             os.path.join(out_dir, f"khoknongna_next_step_{k}.mp4")], stdin=subprocess.PIPE)

    fi = 0
    for src, t0, dur, speed, mode, cx in EDL:
        path = a_path if src == "A" else b_path
        if src == "Bstill":
            still = read_still(path, t0)
            n = int(round(dur * FPS))
            frames = (kenburns(still, j / n) for j in range(n))
        else:
            frames = read_segment(path, t0, dur, speed)
        for fr in frames:
            t = fi / FPS
            for k, L in layouts.items():
                img = fr if k == "16x9" else to_vertical(fr, mode, cx)
                img = img.convert("RGBA")
                W, H = L["W"], L["H"]
                # ไตเติ้ลเปิด 0-3 วิ
                if t < 3.0:
                    dark = Image.new("RGBA", (W, H), (0, 0, 0, int(90 * min(1, t / 0.3) * min(1, (3.0 - t) / 0.3))))
                    img.alpha_composite(dark)
                    y = L["title_y"]
                    for li, c in enumerate(caps[k]["__title"]):
                        age = t - 0.15 - 0.35 * li
                        if age < 0 or t > 2.92:
                            y += int(c.size * (1.3 if li == 0 else 1.25))
                            continue
                        im = c.image(age)
                        img.alpha_composite(im, ((W - im.width) // 2, y + (int(c.size * 1.25) - im.height) // 2))
                        y += int(c.size * (1.3 if li == 0 else 1.25))
                    if 1.6 <= t < 2.92:
                        im = caps[k]["__pop"].image(t - 1.6).rotate(4, expand=True, resample=Image.BICUBIC)
                        img.alpha_composite(im, ((W - im.width) // 2, y + 10))
                for s, e, txt, c in events:
                    if s <= t < e:
                        im = caps[k][txt].image(t - s)
                        if e - t < 0.08:
                            im.putalpha(im.getchannel("A").point(lambda v: int(v * (e - t) / 0.08)))
                        img.alpha_composite(im, ((W - im.width) // 2, L["sub_y"] - im.height // 2))
                        if c:
                            ch = caps[k]["__chips"][c]
                            img.alpha_composite(ch, L["chip_xy"])
                writers[k].stdin.write(img.convert("RGB").tobytes())
            fi += 1
            if fi % 150 == 0:
                print(f"  {t:.1f}/{total:.1f} วิ")
    for w in writers.values():
        w.stdin.close()
        w.wait()
    os.remove(wav)
    print("เสร็จ:", out_dir)


if __name__ == "__main__":
    main()
