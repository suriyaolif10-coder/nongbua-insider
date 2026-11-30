import math, os, sys
from PIL import Image, ImageDraw, ImageFont, ImageFilter
SK = '/home/user/nongbua-insider/.claude/skills/community-promo-video'
sys.path.insert(0, SK + '/scripts'); import promo
KAN = SK + '/assets/fonts/Kanit-ExtraBold.ttf'
LG = SK + '/assets/logos/'
W, H = 1920, 1080
DG = (18, 84, 46); G = (46, 139, 72); LGR = (150, 205, 120); GOLD = (242, 183, 5); CREAM = (255, 248, 225); WHT = (255, 255, 255)
WX0, WY0, WX1, WY1 = 56, 214, 1864, 955          # transparent video window
S = 2                                               # supersample

def F(s): return ImageFont.truetype(KAN, s * S)

im = Image.new('RGBA', (W * S, H * S), DG + (255,)); d = ImageDraw.Draw(im)
# soft diagonal texture
for i in range(0, (W + H) * S, 70 * S): d.line([(i, 0), (i - H * S, H * S)], fill=(22, 92, 52, 255), width=26 * S)
# top banner wave + bottom band
d.polygon([(0, 0), (W * S, 0), (W * S, 190 * S)] + [(x * S, (190 + 10 * math.sin(x / 70)) * S) for x in range(W, -1, -8)], fill=G + (255,))
d.rectangle([0, 0, W * S, 12 * S], fill=GOLD + (255,))

def leaf(d, x, y, L, ang, col):
    pts = []
    for k in range(0, 41):
        t = k / 40; w = math.sin(math.pi * t) * L * .28
        pts.append((t * L, w))
    pts += [(t * L, -math.sin(math.pi * t) * L * .28) for t in [k / 40 for k in range(40, -1, -1)]]
    c, s = math.cos(ang), math.sin(ang)
    d.polygon([((x + px * c - py * s) * S, (y + px * s + py * c) * S) for px, py in pts], fill=col)
    d.line([(x * S, y * S), ((x + L * c) * S, (y + L * s) * S)], fill=DG + (255,), width=2 * S)

def rice(d, x, y, h, lean, n=11):
    """a bending rice stalk from (x,y) upward, grains hanging on the outer side"""
    pts = [(x + lean * (t ** 2) * h, y - t * h) for t in [k / 30 for k in range(31)]]
    d.line([(px * S, py * S) for px, py in pts], fill=GOLD + (255,), width=4 * S, joint='curve')
    for k in range(n):
        t = .45 + .55 * k / (n - 1); px, py = x + lean * (t ** 2) * h, y - t * h
        for side in (-1, 1):
            gx, gy = px + side * 11, py + 6
            d.ellipse([(gx - 6) * S, (gy - 10) * S, (gx + 6) * S, (gy + 10) * S], fill=GOLD + (255,), outline=(190, 130, 0, 255), width=S)

# video window: shadow, white border, cut out
sh = Image.new('RGBA', im.size, (0, 0, 0, 0)); ImageDraw.Draw(sh).rounded_rectangle(
    [(WX0 - 4) * S, (WY0 + 8) * S, (WX1 + 12) * S, (WY1 + 16) * S], 34 * S, fill=(0, 0, 0, 120))
im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(12 * S))); d = ImageDraw.Draw(im)
d.rounded_rectangle([(WX0 - 12) * S, (WY0 - 12) * S, (WX1 + 12) * S, (WY1 + 12) * S], 34 * S, fill=WHT + (255,))
d.rounded_rectangle([(WX0 - 5) * S, (WY0 - 5) * S, (WX1 + 5) * S, (WY1 + 5) * S], 28 * S, fill=GOLD + (255,))
hole = Image.new('L', im.size, 0); ImageDraw.Draw(hole).rounded_rectangle([WX0 * S, WY0 * S, WX1 * S, WY1 * S], 24 * S, fill=255)
a = im.split()[3]; a.paste(0, (0, 0), hole); im.putalpha(a)
d = ImageDraw.Draw(im)
# bottom decoration: rice + leaves at the corners
for x, h, lean in [(70, 150, .35), (110, 190, .5), (150, 140, .25)]: rice(d, x, 1080, h, lean)
for x, h, lean in [(1850, 150, -.35), (1810, 190, -.5), (1770, 140, -.25)]: rice(d, x, 1080, h, lean)
for x, y, L, a in [(200, 1075, 120, -2.4), (230, 1075, 140, -2.0), (1720, 1075, 120, -0.75), (1690, 1075, 140, -1.1)]:
    leaf(d, x, y, L, a, LGR + (255,))


# logos (top-left)
x = 30
for name in ('cdd.png', 'province-seal.png'):
    lg = Image.open(LG + name).convert('RGBA'); size = 150
    disc = Image.new('RGBA', (size * S, size * S), (0, 0, 0, 0)); ImageDraw.Draw(disc).ellipse([0, 0, size * S - 1, size * S - 1], fill=WHT + (255,), outline=GOLD + (255,), width=5 * S)
    lg = lg.resize((int(size * .84) * S, int(size * .84 * lg.height / lg.width) * S), Image.LANCZOS)
    disc.paste(lg, ((size * S - lg.width) // 2, (size * S - lg.height) // 2), lg)
    im.alpha_composite(disc, (x * S, 22 * S)); x += size + 16
d = ImageDraw.Draw(im)

# title, two lines, centred in the space right of the logos
tx0, tx1 = x + 10, W - 30; cx = (tx0 + tx1) / 2
def text_fit(s, y, size, fill, stroke, sf, maxw):
    while True:
        f = F(size); b = d.textbbox((0, 0), s, font=f, stroke_width=stroke * S)
        if b[2] - b[0] <= maxw * S or size < 20: break
        size -= 2
    d.text((cx * S - (b[2] + b[0]) / 2, y * S), s, font=f, fill=fill, stroke_width=stroke * S, stroke_fill=sf)
text_fit('โครงการการเรียนรู้และพัฒนาชุมชน', 6, 76, WHT + (255,), 5, DG + (255,), tx1 - tx0)
text_fit('ตามหลักปรัชญาของเศรษฐกิจพอเพียง', 92, 64, CREAM + (255,), 5, DG + (255,), tx1 - tx0)
im = im.resize((W, H), Image.LANCZOS)

# subtitle: long-shadow ribbon at the bottom centre
g = promo.Gfx({'theme': 'pink'}, '.', '.')
sub = g.title_image(['จากแนวคิดสู่การปฏิบัติจริง'], {'fill': '#FFE600', 'shadow': '#0F3D22', 'depth': 6, 'blur': 10, 'rotate': -1.5, 'font': 'Kanit-ExtraBold.ttf'}, size=70)
rib = Image.new('RGBA', (sub.width + 120, 112), (0, 0, 0, 0))
ImageDraw.Draw(rib).rounded_rectangle([0, 6, rib.width - 1, 106], 50, fill=DG + (255,), outline=GOLD + (255,), width=6)
rib.alpha_composite(sub, ((rib.width - sub.width) // 2, (rib.height - sub.height) // 2 - 4))
im.alpha_composite(rib, ((W - rib.width) // 2, H - rib.height - 4))
out = sys.argv[1]; im.save(out); print(out, im.size)
