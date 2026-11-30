"""Ad-break bumper (16:9, ~6 s): rotating sun rays, the logo popping in, long-shadow text.
usage: bumper.py logo.png out.mp4 "big line" "small line" [seconds]"""
import math, os, subprocess, sys, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
SK = '/home/user/nongbua-insider/.claude/skills/community-promo-video'
sys.path.insert(0, SK + '/scripts'); import promo
logo_p, out, big, small = sys.argv[1:5]; DUR = float(sys.argv[5]) if len(sys.argv) > 5 else 6.0
W, H, FPS, SR = 1920, 1080, 30, 48000
N = int(DUR * FPS)
GREEN, DEEP, GOLD, CREAM = (86, 178, 74), (20, 92, 48), (255, 214, 60), (255, 250, 225)
KAN = SK + '/assets/fonts/Kanit-ExtraBold.ttf'

def ease_back(t):            # 0..1 with overshoot
    t = min(max(t, 0), 1); c = 1.9; return 1 + (c + 1) * (t - 1) ** 3 + c * (t - 1) ** 2
def ease_out(t): t = min(max(t, 0), 1); return 1 - (1 - t) ** 3

# --- static layers ---
bg = Image.new('RGB', (W, H), GREEN)
yy, xx = np.mgrid[0:H, 0:W]; r = np.hypot(xx - 620, yy - 540) / 1300
grad = np.clip(1 - r, 0, 1)[..., None]
bg = Image.fromarray((np.array(bg) * (0.55 + 0.45 * grad) + np.array((170, 230, 120)) * 0.0).astype('uint8'))
R = 1500; rays = Image.new('RGBA', (R * 2, R * 2), (0, 0, 0, 0)); d = ImageDraw.Draw(rays)
for k in range(18):
    a0 = k * 20; d.pieslice([0, 0, R * 2, R * 2], a0, a0 + 10, fill=(255, 245, 160, 60))
# rolling hills at the bottom
hills = Image.new('RGBA', (W, H), (0, 0, 0, 0)); hd = ImageDraw.Draw(hills)
hd.polygon([(0, H)] + [(x, 930 + 40 * math.sin(x / 260)) for x in range(0, W + 1, 10)] + [(W, H)], fill=(58, 150, 62, 255))
hd.polygon([(0, H)] + [(x, 985 + 30 * math.sin(x / 190 + 2)) for x in range(0, W + 1, 10)] + [(W, H)], fill=DEEP + (255,))
logo = Image.open(logo_p).convert('RGBA'); LH = 780
logo = logo.resize((round(logo.width * LH / logo.height), LH), Image.LANCZOS)
sh = Image.new('RGBA', logo.size, (0, 0, 0, 0)); sh.paste((0, 0, 0, 110), mask=logo.split()[3]); sh = sh.filter(ImageFilter.GaussianBlur(14))
g = promo.Gfx({'theme': 'pink'}, '.', '.')
style = {'fill': '#FFE600', 'shadow': '#0F3D22', 'depth': 8, 'blur': 12, 'rotate': -2, 'font': 'Prompt-Black.ttf'}
big_im = g.title_image([big], style, size=210)
if big_im.width > 860: big_im = big_im.resize((860, round(big_im.height * 860 / big_im.width)), Image.LANCZOS)
sm = Image.new('RGBA', (1000, 140), (0, 0, 0, 0)); sd = ImageDraw.Draw(sm)
f = ImageFont.truetype(KAN, 64); b = sd.textbbox((0, 0), small, font=f, stroke_width=7)
while b[2] - b[0] > 900: f = ImageFont.truetype(KAN, f.size - 2); b = sd.textbbox((0, 0), small, font=f, stroke_width=7)
pw = b[2] - b[0] + 90
sd.rounded_rectangle([(1000 - pw) / 2, 10, (1000 + pw) / 2, 130], 60, fill=DEEP + (255,), outline=GOLD + (255,), width=7)
sd.text((500 - (b[2] + b[0]) / 2, 70 - (b[3] + b[1]) / 2), small, font=f, fill=CREAM)
sm = sm.crop(sm.getbbox())
TX = 1390                                         # text column centre

def leaf_sprite(c):
    s = Image.new('RGBA', (60, 30), (0, 0, 0, 0)); ImageDraw.Draw(s).ellipse([0, 0, 59, 29], fill=c); return s
leaves = [leaf_sprite(c) for c in ((120, 200, 90, 230), (60, 150, 70, 230), (255, 214, 60, 230))]
rng = np.random.default_rng(3); parts = [(rng.uniform(0, W), rng.uniform(-200, H), rng.uniform(40, 110), rng.uniform(0, 360), rng.integers(0, 3)) for _ in range(22)]

def frame(i):
    t = i / FPS
    im = bg.copy().convert('RGBA')
    rr = rays.rotate(t * 12, resample=Image.BILINEAR); im.alpha_composite(rr, (620 - R, 540 - R))
    for (x0, y0, v, a0, k) in parts:                      # falling leaves
        y = (y0 + v * t) % (H + 200) - 100; x = x0 + 30 * math.sin(t * 1.5 + a0)
        l = leaves[k].rotate(a0 + t * 90, expand=True); im.alpha_composite(l, (int(x), int(y)))
    im.alpha_composite(hills)
    # logo: pop in 0.15..0.75 s, then gentle bob
    s = ease_back((t - .15) / .6) if t < .75 else 1 + 0.015 * math.sin((t - .75) * 3)
    if s > .02:
        lw, lh = max(1, int(logo.width * s)), max(1, int(logo.height * s))
        L = logo.resize((lw, lh), Image.BILINEAR); S = sh.resize((lw, lh), Image.BILINEAR)
        cx, cy = 540, 520 + (0 if t < .75 else 8 * math.sin((t - .75) * 2.2))
        im.alpha_composite(S, (int(cx - lw / 2 + 14), int(cy - lh / 2 + 18))); im.alpha_composite(L, (int(cx - lw / 2), int(cy - lh / 2)))
    # big text slides + pops at 0.7 s, small pill at 1.1 s
    for img, t0, y in ((big_im, .7, 300), (sm, 1.1, 640)):
        if t > t0:
            p = ease_back((t - t0) / .45); w2, h2 = max(1, int(img.width * p)), max(1, int(img.height * p))
            im.alpha_composite(img.resize((w2, h2), Image.BILINEAR), (int(TX - w2 / 2), int(y + (img.height - h2) / 2)))
    # fade in / out
    k = min(1, t / .25, (DUR - t) / .35)
    if k < 1: im = Image.blend(Image.new('RGBA', (W, H), (255, 255, 255, 255)) if t < .5 else Image.new('RGBA', (W, H), (0, 0, 0, 255)), im, max(k, 0))
    return im.convert('RGB')

# --- audio: whoosh, pop x2, a short bright jingle (a sting, not background music) ---
NA = int(DUR * SR); au = np.zeros(NA); rgen = np.random.default_rng(1)
def add(t0, sig):
    i = int(t0 * SR); j = min(NA, i + len(sig)); au[i:j] += sig[:j - i]
def pluck(f, dur, v):
    t = np.arange(int(dur * SR)) / SR
    return (np.sin(2 * np.pi * f * t) + .4 * np.sin(4 * np.pi * f * t) + .15 * np.sin(6 * np.pi * f * t)) * np.exp(-t * 5) * v
n = int(.5 * SR); x = rgen.normal(0, 1, n); tt = np.arange(n) / SR
a = np.exp(-2 * np.pi * (300 + 5000 * np.sin(np.pi * tt / .5) ** 2) / SR); y = np.zeros(n); p = 0.0
for k in range(n): p = (1 - a[k]) * x[k] + a[k] * p; y[k] = p
add(0.0, y * np.sin(np.pi * tt / .5) ** 2 * 1.2)
for t0 in (.7, 1.1):
    tt = np.arange(int(.12 * SR)) / SR; add(t0, np.sin(2 * np.pi * (500 + 1800 * tt / .12) * tt) * np.exp(-tt * 35) * .5)
mtof = lambda m: 440 * 2 ** ((m - 69) / 12)
for k, m in enumerate([72, 76, 79, 84, 79, 84, 88]):
    add(.2 + k * .16, pluck(mtof(m), .9, .28))
for m in (60, 64, 67, 72): add(.2, pluck(mtof(m), 2.5, .12)); add(1.32, pluck(mtof(m + 5), 2.5, .1))
au = np.clip(au * np.clip((DUR - np.arange(NA) / SR) / .4, 0, 1), -1, 1)
wav = out + '.wav'
with wave.open(wav, 'wb') as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((au * 30000).astype('<i2').tobytes())

pr = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                       '-i', wav, '-c:v', 'libx264', '-preset', 'medium', '-crf', '19', '-pix_fmt', 'yuv420p',
                       '-c:a', 'aac', '-b:a', '192k', '-ac', '2', '-shortest', '-movflags', '+faststart', out], stdin=subprocess.PIPE)
for i in range(N): pr.stdin.write(frame(i).tobytes())
pr.stdin.close(); pr.wait(); os.remove(wav); print(out)
