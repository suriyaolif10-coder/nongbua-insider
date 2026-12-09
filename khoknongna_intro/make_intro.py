#!/usr/bin/env python3
"""
คลิปเปิดรายการ "โคก หนอง นา Next Step" (10 วินาที, 16:9, 1920x1080)

สไตล์สารคดี: เช้าตรู่ แสงทอง หมอกเหนือหนองน้ำ ภาพเคลื่อนช้าๆ (Ken Burns)
ใช้เฟรมแรกจากวิดีโอต้นฉบับ (ไม่แก้ไขเนื้อหาภาพ แค่ปรับโทนสี/แสง/หมอก)
เพลงประกอบ: เสียงพิณ + แคน สังเคราะห์ด้วยโค้ด (เบาๆ ไม่กลบเสียงบรรยาย)

ติดตั้ง:  pip install numpy pillow     (และต้องมี ffmpeg)
รัน:
    python make_intro.py source.mp4 intro.mp4
    python make_intro.py source.mp4 intro.mp4 --voice narration.wav   # ใส่เสียงบรรยาย
เสียงบรรยายจะเริ่มที่วินาที VO_START (1.0) และเพลงจะลดเสียงลงอัตโนมัติขณะพูด
"""
import argparse
import math
import os
import subprocess
import tempfile
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FONT = lambda n: os.path.join(HERE, "fonts", n)
W, H, FPS, DUR = 1920, 1080, 30, 10.0
SR = 48000
VO_START = 1.0

TITLE = "โคก หนอง นา Next Step"
SUB = "มาแล้วครับ จากแปลงเรียนรู้ สู่การท่องเที่ยวชุมชน"
PLACE = "ต.กุดดู่ อ.โนนสัง จ.หนองบัวลำภู  By BANYEN"
END1 = "Check In - Share - Gift"
END2 = "ธันวาคม 2569  เทศกาลคริสต์มาส ปีใหม่"

CREAM = (255, 246, 228)
GOLD = (233, 190, 112)


# ============================== ภาพ ==============================
def smooth(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def fade(t, a, b, c=None, d=None):
    """0 ก่อน a, ขึ้นถึง 1 ที่ b, (ลงจาก c ถึง 0 ที่ d)"""
    v = smooth((t - a) / (b - a))
    if c is not None:
        v *= 1 - smooth((t - c) / (d - c))
    return v


def grade(img):
    """โทนเช้าตรู่ แสงทอง อบอุ่น (ปรับสีเท่านั้น ไม่แก้รูปทรงในภาพ)"""
    a = np.asarray(img).astype(np.float32) / 255.0
    lum = a @ np.array([0.299, 0.587, 0.114], np.float32)
    a = lum[..., None] + (a - lum[..., None]) * 0.82            # ลดความสดลงเล็กน้อย
    a = a * np.array([1.07, 1.0, 0.82]) + np.array([0.03, 0.012, -0.005])  # อุ่นขึ้น
    a = np.clip(a, 0, 1)
    a = a - 0.12 * np.sin(2 * np.pi * a) / (2 * np.pi) * 1.0     # S-curve นุ่มๆ
    a = 0.025 + a * 0.95                                         # ยกเงาเล็กน้อยแบบฟิล์ม
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    # ท้องฟ้าเช้าตรู่: เปลี่ยนเฉพาะ "ฟ้า" (พิกเซลโทนฟ้าด้านบน) เป็นไล่สีทอง-พีช
    src = np.asarray(img).astype(np.float32) / 255.0
    blue = np.clip((src[..., 2] - src[..., 0]) * 6.0, 0, 1) * np.clip((src.sum(2) / 3 - 0.30) * 4, 0, 1)
    top = np.clip(1 - yy / (H * 0.56), 0, 1) ** 0.35
    skym = np.asarray(Image.fromarray((blue * top * 255).astype(np.uint8))
                      .filter(ImageFilter.GaussianBlur(6)), np.float32)[..., None] / 255
    g = np.clip(yy / (H * 0.50), 0, 1)[..., None]
    sky_col = (1 - g) * np.array([0.90, 0.76, 0.58]) + g * np.array([1.0, 0.86, 0.60])
    a = a * (1 - skym * 0.92) + sky_col * skym * 0.92
    # ดวงอาทิตย์ขึ้นมุมขวาบน
    d = np.sqrt((xx - W * 0.80) ** 2 + (yy - H * 0.06) ** 2) / W
    glow = np.exp(-(d / 0.20) ** 2)[..., None]
    a = 1 - (1 - a) * (1 - glow * 0.55 * np.array([1.0, 0.82, 0.55], np.float32))
    # vignette
    v = np.sqrt(((xx - W / 2) / (W * 0.62)) ** 2 + ((yy - H / 2) / (H * 0.70)) ** 2)
    a *= (1 - 0.32 * np.clip(v - 0.5, 0, 1) ** 1.6)[..., None]
    return np.clip(a, 0, 1)


def fbm(w, h, seed, scale=0.004, octaves=5):
    """noise นุ่มๆ สำหรับทำหมอก"""
    rng = np.random.default_rng(seed)
    out = np.zeros((h, w), np.float32)
    amp, tot = 1.0, 0.0
    for o in range(octaves):
        cw = max(2, int(w * scale * 2 ** o)) + 1
        ch = max(2, int(h * scale * 2 ** o * 2.2)) + 1
        small = Image.fromarray((rng.random((ch, cw)) * 255).astype(np.uint8))
        out += amp * np.asarray(small.resize((w, h), Image.BICUBIC), np.float32) / 255
        tot += amp
        amp *= 0.5
    out /= tot
    return np.clip((out - 0.28) / 0.45, 0, 1) ** 1.3


def text_layer(items):
    """items: [(text, font, size, y, color, tracking)] -> RGBA (ตัวหนังสือ, เงา)"""
    txt = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    shd = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dt, ds = ImageDraw.Draw(txt), ImageDraw.Draw(shd)
    for text, fname, size, y, color, track in items:
        f = ImageFont.truetype(FONT(fname), size)
        bb = f.getbbox(text)
        tw = bb[2] - bb[0] + track * (len(text) - 1)
        x = (W - tw) / 2 - bb[0]
        if track:   # ตัวอักษรห่าง (ใช้กับอังกฤษ/ตัวเลขเท่านั้น จะไม่แยกสระไทย)
            for ch in text:
                for d in (dt, ds):
                    d.text((x, y), ch, font=f, fill=color if d is dt else (20, 12, 4, 200))
                x += f.getlength(ch) + track
        else:
            dt.text((x, y), text, font=f, fill=color)
            ds.text((x, y), text, font=f, fill=(20, 12, 4, 210))
    shd = shd.filter(ImageFilter.GaussianBlur(7))
    shd = Image.alpha_composite(shd, shd)   # เงาเข้มขึ้น
    shd2 = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    shd2.paste(shd, (0, 4))
    return np.asarray(shd2).astype(np.float32) / 255, np.asarray(txt).astype(np.float32) / 255  # (เงา, ตัวหนังสือ)


def gold_line(y, half):
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for i in range(-half, half):
        a = int(230 * (1 - abs(i) / half) ** 0.6)
        d.point((W // 2 + i, y), fill=GOLD + (a,))
        d.point((W // 2 + i, y + 1), fill=GOLD + (a // 2,))
    d.ellipse((W // 2 - 4, y - 3, W // 2 + 4, y + 5), fill=GOLD + (255,))
    return np.asarray(im).astype(np.float32) / 255


def over(base, layer, alpha):
    if alpha <= 0.001:
        return base
    a = layer[..., 3:4] * alpha
    return base * (1 - a) + layer[..., :3] * a


def render_frames(src_png, pipe):
    base = grade(Image.open(src_png).convert("RGB").resize((W, H)))
    base_img = Image.fromarray((base * 255).astype(np.uint8))

    # หมอก 2 ชั้น ลอยเหนือทุ่ง/หนองน้ำ (แถบกลางล่างของภาพ)
    mist1, mist2 = fbm(W * 2, H, 1), fbm(W * 2, H, 2, scale=0.008)
    yy = np.arange(H, dtype=np.float32)[:, None]
    band1 = np.exp(-((yy - H * 0.58) / (H * 0.10)) ** 2)
    band2 = np.exp(-((yy - H * 0.68) / (H * 0.10)) ** 2)
    mist_col = np.array([1.0, 0.95, 0.86], np.float32)

    # ตัวหนังสือ
    t_main = text_layer([(TITLE, "NotoSerifThai-Bold.ttf", 132, 330, CREAM + (255,), 0)])
    t_sub = text_layer([(SUB, "Sarabun-Medium.ttf", 58, 540, CREAM + (255,), 0)])
    t_place = text_layer([(PLACE, "Sarabun-Light.ttf", 38, 640, (245, 232, 205, 255), 0)])
    line1 = gold_line(512, 330)
    e1 = text_layer([(END1, "NotoSerifThai-Medium.ttf", 96, 400, CREAM + (255,), 2)])
    e2 = text_layer([(END2, "Sarabun-Medium.ttf", 56, 590, (245, 232, 205, 255), 0)])
    line2 = gold_line(565, 260)
    # ฉากหลังมืดนุ่มๆ หลังตัวหนังสือ ให้อ่านง่ายบนหมอก
    xx = np.arange(W, dtype=np.float32)[None, :]
    scrim = np.exp(-(((xx - W / 2) / (W * 0.38)) ** 2 + ((yy - H * 0.47) / (H * 0.26)) ** 2))[..., None]

    rng = np.random.default_rng(3)
    n = int(DUR * FPS)
    for i in range(n):
        t = i / FPS
        p = t / DUR
        # Ken Burns: ดันเข้าช้าๆ + เลื่อนซ้ายเล็กน้อย
        z = 1.04 + 0.10 * (p * 0.85 + 0.15 * smooth(p))
        cw, ch = W / z, H / z
        cx = W / 2 + 40 - 70 * p
        cy = H / 2 + 10 - 20 * p
        fr = base_img.transform((W, H), Image.EXTENT,
                                (cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2), Image.BICUBIC)
        f = np.asarray(fr).astype(np.float32) / 255

        # หมอกลอยช้าๆ ค่อยๆ บางลงเมื่อแดดขึ้น
        o1 = int(t * 26) % W
        o2 = int(t * 48) % W
        m = (mist1[:, o1:o1 + W] * band1 * 0.55 + mist2[:, o2:o2 + W] * band2 * 0.45)
        m *= 1.0 - 0.25 * p
        m = m[..., None]
        f = f * (1 - m * 0.75) + mist_col * m * 0.75
        # แสงอาทิตย์หายใจเบาๆ
        f = 1 - (1 - f) * (1 - 0.04 * (0.5 + 0.5 * math.sin(t * 1.3)) * np.array([1, .8, .5]))

        # ไตเติ้ล
        a_title = fade(t, 1.0, 2.4, 6.6, 7.3)
        a_sub = fade(t, 2.6, 3.6, 6.6, 7.3)
        a_place = fade(t, 3.9, 4.9, 6.6, 7.3)
        a_end = fade(t, 7.5, 8.4)
        a_scrim = max(a_title, a_end) * 0.30
        f = f * (1 - scrim * a_scrim)
        if a_title > 0:
            rise = int(18 * (1 - a_title))
            for layer, a in ((t_main, a_title), (t_sub, a_sub), (t_place, a_place)):
                sh, tx = layer
                if rise and layer is t_main:
                    sh, tx = np.roll(sh, rise, 0), np.roll(tx, rise, 0)
                f = over(f, sh, a * 0.85)
                f = over(f, tx, a)
            f = over(f, line1, fade(t, 2.2, 3.2, 6.6, 7.3))
        if a_end > 0:
            for sh, tx in (e1, e2):
                f = over(f, sh, a_end * 0.85)
                f = over(f, tx, a_end)
            f = over(f, line2, fade(t, 7.9, 8.8))

        # เกรนฟิล์ม + เปิด/ปิดจากดำ
        f += (rng.standard_normal((H // 2, W // 2, 1)).astype(np.float32)
              .repeat(2, 0).repeat(2, 1)) * 0.012
        f *= fade(t, 0.0, 1.4) * (1 - 0.92 * smooth((t - 9.2) / 0.8))
        pipe.write((np.clip(f, 0, 1) * 255).astype(np.uint8).tobytes())
        if i % 60 == 0:
            print(f"  frame {i}/{n}")


# ============================== เสียง ==============================
def pluck(freq, dur, bright=0.6, seed=0):
    """เสียงพิณ: Karplus-Strong + ลำตัวกลวงๆ"""
    rng = np.random.default_rng(seed)
    n = int(SR * dur)
    p = int(SR / freq)
    buf = rng.uniform(-1, 1, p).astype(np.float32)
    buf = np.convolve(buf, [bright, 1 - bright], "same")
    out = np.zeros(n, np.float32)
    for i in range(n):
        j = i % p
        v = buf[j]
        out[i] = v
        buf[j] = 0.996 * 0.5 * (v + buf[(j + 1) % p])
    # attack ของปิ๊ก + โทนแหลมแบบพิณ
    out[:200] *= np.linspace(0, 1, 200)
    return out


def khaen(freqs, dur):
    """เสียงแคน: ลิ้นโลหะ (ฮาร์โมนิกเยอะ) + ลมหายใจ"""
    t = np.arange(int(SR * dur)) / SR
    out = np.zeros_like(t)
    for k, f0 in enumerate(freqs):
        vib = 1 + 0.003 * np.sin(2 * np.pi * 4.6 * t + k)
        ph = 2 * np.pi * f0 * np.cumsum(vib) / SR
        for h in range(1, 12):
            amp = (1.0 / h) * (1.25 if h % 2 else 0.8)
            out += amp * np.sin(h * ph + k * h)
    breath = 0.65 + 0.35 * np.sin(2 * np.pi * t / 2.6 - 1.2) ** 2
    rng = np.random.default_rng(9)
    noise = np.convolve(rng.standard_normal(len(t)), np.ones(30) / 30, "same") * 0.15
    return ((out / len(freqs)) * 0.25 + noise * 0.1) * breath


def reverb(x, sec=1.6, mix=0.28):
    rng = np.random.default_rng(5)
    n = int(SR * sec)
    ir = rng.standard_normal(n) * np.exp(-np.arange(n) / (SR * sec / 6))
    ir = np.convolve(ir, np.ones(8) / 8, "same")
    ir /= np.sqrt((ir ** 2).sum())
    wet = np.fft.irfft(np.fft.rfft(x, len(x) + n) * np.fft.rfft(ir, len(x) + n))[:len(x)]
    return x * (1 - mix) + wet * mix


def bird(t0, f0, sr_total):
    n = int(SR * 0.09)
    tt = np.arange(n) / SR
    f = f0 * (1 + 0.6 * np.sin(np.pi * tt / tt[-1]))
    s = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.sin(np.pi * tt / tt[-1]) ** 2
    out = np.zeros(sr_total, np.float32)
    i = int(t0 * SR)
    out[i:i + n] += s[: max(0, min(n, sr_total - i))]
    return out


def make_music():
    N = int(SR * DUR)
    # สเกลเพนทาโทนิกแบบลายอีสาน (A C D E G)
    A3, C4, D4, E4, G4, A4, C5, D5, E5 = 220, 261.6, 293.7, 329.6, 392, 440, 523.3, 587.3, 659.3
    beat = 60 / 84
    melody = [  # (จังหวะที่, โน้ต)
        (0.5, E4), (1.0, G4), (1.5, A4), (2.5, G4), (3.0, E4), (3.5, D4), (4.5, E4),
        (5.5, A4), (6.0, C5), (6.5, A4), (7.5, G4), (8.0, E4), (9.0, D4), (9.5, E4),
        (10.5, A3), (11.0, C4), (11.5, D4), (12.5, E4),
    ]
    phin = np.zeros(N, np.float32)
    for k, (b, f) in enumerate(melody):
        i = int((0.6 + b * beat) * SR)
        if i >= N:
            continue
        s = pluck(f, 2.2, seed=k) * (0.55 + 0.1 * (k % 3))
        phin[i:i + len(s)] += s[: N - i]
    for b in np.arange(0, 13.5, 1.0):          # สายเสียงโดรนของพิณ (เบาๆ)
        i = int((0.6 + b * beat) * SR)
        if i < N:
            s = pluck(110, 1.6, bright=0.3, seed=100 + int(b)) * 0.18
            phin[i:i + len(s)] += s[: N - i]
    # คอร์ดจบตอนขึ้น end card
    for k, f in enumerate((A3, E4, A4, C5)):
        i = int((7.55 + k * 0.06) * SR)
        s = pluck(f, 2.4, seed=200 + k) * 0.5
        phin[i:i + len(s)] += s[: N - i]

    drone = khaen([110, 164.8, 220], DUR)[:N]
    birds = sum(bird(t0, f0, N) for t0, f0 in
                [(0.4, 3600), (0.55, 4100), (2.1, 3900), (4.7, 3400), (4.82, 3800), (8.9, 4200)])
    rng = np.random.default_rng(1)
    air = np.convolve(rng.standard_normal(N), np.ones(200) / 200, "same") * 0.25

    tt = np.arange(N) / SR
    mix = (reverb(phin) * 0.55 + drone * np.clip(tt / 2.5, 0, 1) * 0.35 + birds * 0.05 + air * 0.08)
    return mix.astype(np.float32)


def read_wav(path):
    tmp = tempfile.mktemp(suffix=".wav")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", path, "-ac", "1", "-ar", str(SR), tmp], check=True)
    with wave.open(tmp) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
    os.remove(tmp)
    return x


def make_audio(voice_path, out_wav):
    N = int(SR * DUR)
    music = make_music()
    music *= 0.30 / (np.abs(music).max() + 1e-9)          # ระดับเพลงพื้นหลัง
    vo = np.zeros(N, np.float32)
    if voice_path:
        v = read_wav(voice_path)
        v *= 0.80 / (np.abs(v).max() + 1e-9)
        i = int(VO_START * SR)
        vo[i:i + len(v)] = v[: N - i]
        # ducking: ลดเพลงลงขณะมีเสียงพูด
        env = np.convolve(np.abs(vo), np.ones(SR // 10) / (SR // 10), "same")
        duck = 1 - 0.55 * np.clip(env / 0.03, 0, 1)
        duck = np.convolve(duck, np.ones(SR // 5) / (SR // 5), "same")
        music *= duck
    tt = np.arange(N) / SR
    music *= np.clip(tt / 1.0, 0, 1) * np.clip((DUR - tt) / 1.0, 0, 1)
    # สเตอริโอกว้างนิดๆ ให้เพลง เสียงพูดอยู่กลาง
    d = int(SR * 0.012)
    L = music + vo
    R = np.concatenate([np.zeros(d), music[:-d]]) + vo
    st = np.clip(np.stack([L, R], 1), -1, 1)
    with wave.open(out_wav, "wb") as w:
        w.setnchannels(2), w.setsampwidth(2), w.setframerate(SR)
        w.writeframes((st * 32767).astype(np.int16).tobytes())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source", help="วิดีโอต้นฉบับ (ใช้เฟรมแรก)")
    ap.add_argument("output")
    ap.add_argument("--voice", help="ไฟล์เสียงบรรยาย (wav/mp3/m4a) เริ่มที่วินาที 1.0")
    args = ap.parse_args()

    tmpd = tempfile.mkdtemp()
    first = os.path.join(tmpd, "first.png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", args.source, "-frames:v", "1", first], check=True)
    wav = os.path.join(tmpd, "audio.wav")
    print("สร้างเสียง ...")
    make_audio(args.voice, wav)
    print("เรนเดอร์ภาพ ...")
    ff = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
         "-r", str(FPS), "-i", "-", "-i", wav, "-c:v", "libx264", "-preset", "slow", "-crf", "17",
         "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest",
         "-movflags", "+faststart", args.output], stdin=subprocess.PIPE)
    render_frames(first, ff.stdin)
    ff.stdin.close()
    ff.wait()
    print("เสร็จ:", args.output)


if __name__ == "__main__":
    main()
