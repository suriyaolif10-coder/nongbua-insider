#!/usr/bin/env python3
"""Build a landscape (16:9) community-product promo video from phone clips.

Usage:  python3 promo.py config.json [--preview]

--preview writes the static graphics plus a contact sheet and stops before encoding,
so the layout can be checked first.

Layout (1920x1080): a top bar with logos and the event title, the clip in a white-framed
16:9 box on the left, a "what's on sale" column of polaroids on the right, and a ribbon
under the clip. An intro card comes first and an end card comes last. Captions pop in
over the lower corner of the clip that has no face in it.
Audio: each clip's own speech (loudness-normalised, with optional muted ranges),
synthesised sound effects (whoosh on cuts, pop on captions, chime on the cards) and,
optionally, a synthesised background tune (no copyright issues, no downloads).
See SKILL.md for the config format.
"""
import json, math, os, random, subprocess, sys, tempfile, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, '..', 'assets')
W, H = 1920, 1080
CX, CY, CW, CH = 60, 190, 1312, 738          # clip box
FPS, SR = 30, 48000

THEMES = {
    'pink':   dict(bg=(255, 133, 184), stripe=(255, 150, 195), hot=(232, 40, 122), light=(255, 214, 232), ink=(90, 16, 52)),
    'yellow': dict(bg=(255, 214, 0), stripe=(255, 224, 60), hot=(218, 30, 40), light=(255, 240, 170), ink=(74, 30, 14)),
    'green':  dict(bg=(120, 200, 120), stripe=(135, 210, 135), hot=(30, 130, 60), light=(215, 245, 215), ink=(20, 60, 30)),
}
WHT = (255, 255, 255)


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.exit('ffmpeg failed:\n' + ' '.join(cmd) + '\n' + r.stderr[-3000:])


def probe_duration(path):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', path],
                       capture_output=True, text=True)
    return float(r.stdout.strip())


class Gfx:
    def __init__(self, cfg, base, work):
        self.cfg, self.base, self.work = cfg, base, work
        self.T = THEMES[cfg.get('theme', 'pink')] if isinstance(cfg.get('theme', 'pink'), str) else \
            {k: tuple(v) for k, v in cfg['theme'].items()}
        self.font = os.path.join(ASSETS, 'fonts', 'Kanit-ExtraBold.ttf')

    # ---- helpers ----
    def path(self, p):
        if os.path.isabs(p): return p
        for root in (self.base, os.path.join(ASSETS, 'logos')):
            q = os.path.join(root, p)
            if os.path.exists(q): return q
        sys.exit(f'file not found: {p}')

    def F(self, s): return ImageFont.truetype(self.font, s)

    def text_c(self, d, cx, y, s, size, fill, stroke=0, maxw=None):
        f = self.F(size); b = d.textbbox((0, 0), s, font=f, stroke_width=stroke)
        while maxw and b[2] - b[0] > maxw and size > 20:
            size -= 2; f = self.F(size); b = d.textbbox((0, 0), s, font=f, stroke_width=stroke)
        d.text((cx - (b[2] + b[0]) / 2, y), s, font=f, fill=fill, stroke_width=stroke, stroke_fill=self.T['ink'])

    def doodles(self, d, w, h, seed, box=None):
        r = random.Random(seed)
        for _ in range(40):
            x, y = r.randint(0, w), r.randint(0, h); s = r.randint(10, 20)
            if box and box[0] - 30 < x < box[2] + 30 and box[1] - 30 < y < box[3] + 30: continue
            k = r.random()
            if k < .35:
                c = self.T['light']
                d.ellipse([x - s, y - s, x, y], fill=c); d.ellipse([x, y - s, x + s, y], fill=c)
                d.polygon([(x - s, y - s / 2), (x + s, y - s / 2), (x, y + s)], fill=c)
            elif k < .7:
                d.line([(x - s, y), (x + s, y)], fill=WHT, width=5); d.line([(x, y - s), (x, y + s)], fill=WHT, width=5)
            else:
                d.ellipse([x - s, y - s, x + s, y + s], outline=WHT, width=5)

    def stripes(self, img):
        d = ImageDraw.Draw(img)
        for i in range(0, W + H, 90): d.line([(i, 0), (i - H, H)], fill=self.T['stripe'], width=34)

    def logo(self, p, h):
        im = Image.open(self.path(p)).convert('RGBA')
        return im.resize((max(1, round(im.width * h / im.height)), h), Image.LANCZOS)

    def disc(self, p, size):
        o = Image.new('RGBA', (size, size), (0, 0, 0, 0)); ImageDraw.Draw(o).ellipse([0, 0, size - 1, size - 1], fill=WHT)
        im = self.logo(p, int(size * .86)); o.paste(im, ((size - im.width) // 2, (size - im.height) // 2), im)
        return o

    def logo_row(self, img, x, cy, size, gap, dry=False):
        for p in self.cfg.get('round_logos', []):
            if not dry: dd = self.disc(p, size); img.paste(dd, (x, cy - size // 2), dd)
            x += size + gap
        for p in self.cfg.get('tall_logos', []):
            y = self.logo(p, int(size * 1.08))
            if not dry:
                card = Image.new('RGBA', (y.width + 16, y.height + 8), (0, 0, 0, 0))
                ImageDraw.Draw(card).rounded_rectangle([0, 0, card.width - 1, card.height - 1], 18, fill=WHT)
                card.paste(y, (8, 4), y); img.paste(card, (x, cy - card.height // 2), card)
            x += y.width + 16 + gap
        return x

    def frame_at(self, clip, t, name):
        out = os.path.join(self.work, name)
        run(['ffmpeg', '-v', 'error', '-y', '-ss', str(t), '-i', self.path(clip), '-frames:v', '1', '-vf', 'scale=640:-1', out])
        return out

    def title_image(self, lines, st, size=220):
        """'Bold Long Shadow' title: Prompt Black, solid fill, a stepped 1px..depth diagonal
        shadow, a soft drop shadow under it, and a slight tilt (CSS: rotate(-1.5deg))."""
        hexrgb = lambda h: tuple(int(h.lstrip('#')[i:i + 2], 16) for i in (0, 2, 4))
        fill, sh = hexrgb(st.get('fill', '#FFE600')), hexrgb(st.get('shadow', '#7A0C14'))
        k = size / 84.0                                   # the CSS was written for 84px
        depth = round(st.get('depth', 8) * k); blur = st.get('blur', 12) * k
        f = ImageFont.truetype(os.path.join(ASSETS, 'fonts', st.get('font', 'Prompt-Black.ttf')), size)
        dd = ImageDraw.Draw(Image.new('L', (1, 1)))
        boxes = [dd.textbbox((0, 0), s, font=f) for s in lines]
        lh = size * st.get('line_height', 0.9); top_pad = size * .45
        wmax = max(b[2] - b[0] for b in boxes)
        Wc = int(wmax + depth * 2 + blur * 4 + 40); Hc = int(top_pad + lh * (len(lines) - 1) + size * 1.35 + depth + blur * 4)
        mask = Image.new('L', (Wc, Hc), 0); md = ImageDraw.Draw(mask)
        for i, (s, b) in enumerate(zip(lines, boxes)):
            md.text(((Wc - depth - (b[2] - b[0])) / 2 - b[0], top_pad + i * lh), s, font=f, fill=255)
        out = Image.new('RGBA', (Wc, Hc), (0, 0, 0, 0))
        soft = Image.new('RGBA', (Wc, Hc), (0, 0, 0, 0))
        soft.paste((0, 0, 0, round(255 * .45)), (depth + 1, depth + 1), mask)
        out.alpha_composite(soft.filter(ImageFilter.GaussianBlur(blur / 2)))
        for j in range(depth, 0, -1):
            layer = Image.new('RGBA', (Wc, Hc), (0, 0, 0, 0)); layer.paste(sh + (255,), (j, j), mask); out.alpha_composite(layer)
        face = Image.new('RGBA', (Wc, Hc), (0, 0, 0, 0)); face.paste(fill + (255,), (0, 0), mask); out.alpha_composite(face)
        out = out.rotate(-st.get('rotate', -1.5), expand=True, resample=Image.BICUBIC)
        return out.crop(out.getbbox())

    # ---- graphics ----
    def build(self):
        c, T, wk = self.cfg, self.T, self.work
        if c.get('title_text'):          # draw the title from text instead of using a logo file
            p = os.path.join(wk, 'title_text.png')
            self.title_image(c['title_text'], c.get('title_style', {})).save(p); c['title_logo'] = p
        # background with every static element
        G = Image.new('RGB', (W, H), T['bg']); self.stripes(G); d = ImageDraw.Draw(G)
        d.polygon([(0, 0), (W, 0), (W, 120)] + [(x, 120 + 18 * math.sin(x / 90)) for x in range(W, -1, -10)], fill=T['hot'])
        self.doodles(d, W, H, 5, (CX, CY, CX + CW, CY + CH))
        x = self.logo_row(G, 36, 62, 100, 12)
        if c.get('title_logo'):
            t = self.logo(c['title_logo'], 108); G.paste(t, (x + 10, 6), t); x += t.width + 50
        d = ImageDraw.Draw(G)
        if c.get('topbar_text'):
            f = self.F(64); d.text((x, 14), c['topbar_text'], font=f, fill=WHT, stroke_width=6, stroke_fill=T['ink'])
            x = d.textbbox((x, 14), c['topbar_text'], font=f)[2] + 24
        if c.get('topbar_pill'):
            f = self.F(50); b = d.textbbox((0, 0), c['topbar_pill'], font=f); pw = b[2] - b[0] + 60
            d.rounded_rectangle([x, 28, x + pw, 104], 38, fill=WHT); self.text_c(d, x + pw / 2, 30, c['topbar_pill'], 50, T['hot'])
        sh = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(sh).rounded_rectangle([CX - 6, CY + 8, CX + CW + 22, CY + CH + 26], 30, fill=T['ink'] + (120,))
        sh = sh.filter(ImageFilter.GaussianBlur(12)); G.paste(sh, (0, 0), sh)
        d = ImageDraw.Draw(G)
        d.rounded_rectangle([CX - 14, CY - 14, CX + CW + 14, CY + CH + 14], 28, fill=WHT)
        if c.get('ribbon'):
            d.rounded_rectangle([CX + 140, 965, CX + CW - 140, 1055], 45, fill=T['hot'], outline=WHT, width=6)
            self.text_c(d, CX + CW / 2, 970, c['ribbon'], 58, WHT, maxw=CW - 340)
        RX = 1400; RW = W - RX
        if c.get('side_title'): self.text_c(d, RX + RW / 2, 150, c['side_title'], 72, WHT, 7, maxw=RW - 20)
        spots = [(RX + 40, 250, 4), (RX + 140, 512, -4), (RX + 45, 775, 3)]
        for (px, py, ang), p in zip(spots, c.get('products', [])[:3]):
            src = self.frame_at(p['clip'], p.get('at', 1), f'prod_{px}_{py}.jpg') if 'clip' in p else self.path(p['image'])
            im = ImageOps.fit(Image.open(src).convert('RGB'), (300, 186))
            card = Image.new('RGB', (324, 264), WHT); card.paste(im, (12, 12))
            self.text_c(ImageDraw.Draw(card), 162, 202, p['label'], 38, T['hot'], maxw=300)
            card = card.convert('RGBA').rotate(ang, expand=True, resample=Image.BICUBIC)
            s = Image.new('RGBA', card.size, (0, 0, 0, 0)); s.paste(T['ink'] + (100,), mask=card.split()[3])
            s = s.filter(ImageFilter.GaussianBlur(8)); G.paste(s, (px + 8, py + 12), s); G.paste(card, (px, py), card)
        G.save(os.path.join(wk, 'bg.png'))

        # captions
        for i, clip in enumerate(c['clips']):
            for j, cap in enumerate(clip.get('captions', [])):
                self.sticker(cap['lines'], os.path.join(wk, f'cap_{i}_{j}.png'))

        # intro card
        it = c.get('intro')
        if it:
            I = Image.new('RGB', (W, H), T['bg']); self.stripes(I); d = ImageDraw.Draw(I)
            d.rounded_rectangle([-40, -40, W + 40, 250], 60, fill=T['hot'])
            self.doodles(d, W, H, 11, (300, 260, 1620, 900))
            rw = self.logo_row(None, 0, 125, 170, 24, dry=True) - 24
            self.logo_row(I, (W - rw) // 2, 125, 170, 24); d = ImageDraw.Draw(I)
            if it.get('kicker'): self.text_c(d, W / 2, 285, it['kicker'], 84, WHT, 8, maxw=1700)
            if it.get('pill'):
                f = self.F(84); b = d.textbbox((0, 0), it['pill'], font=f); pw = b[2] - b[0] + 120
                d.rounded_rectangle([W / 2 - pw / 2, 830, W / 2 + pw / 2, 950], 60, fill=T['hot'], outline=WHT, width=8)
                self.text_c(d, W / 2, 836, it['pill'], 84, WHT)
            if it.get('sub'): self.text_c(d, W / 2, 965, it['sub'], 58, WHT, 6)
            I.save(os.path.join(wk, 'intro_bg.png'))
            if c.get('title_logo'):
                self.logo(c['title_logo'], 420).save(os.path.join(wk, 'intro_title.png'))
            else:  # no title logo: use big text instead
                t = Image.new('RGBA', (1700, 420), (0, 0, 0, 0))
                self.text_c(ImageDraw.Draw(t), 850, 120, it.get('title', ''), 170, WHT, 12, maxw=1650)
                t.save(os.path.join(wk, 'intro_title.png'))

        # end card (clip-box sized)
        en = c.get('end', {})
        E = Image.new('RGB', (CW, CH), T['hot']); d = ImageDraw.Draw(E)
        self.doodles(d, CW, CH, 9); d.ellipse([-200, 470, CW + 200, 1200], fill=T['light'])
        self.text_c(d, CW / 2, 70, en.get('line1', 'แวะมาอุดหนุน'), 150, WHT, 10, maxw=CW - 80)
        self.text_c(d, CW / 2, 270, en.get('line2', 'กันนะ!'), 150, T['light'], 10, maxw=CW - 80)
        if en.get('sub'): self.text_c(d, CW / 2, 488, en['sub'], 58, T['ink'], maxw=CW - 80)
        if c.get('title_logo'):
            t = self.logo(c['title_logo'], 160); E.paste(t, ((CW - t.width) // 2, 565), t)
        E.save(os.path.join(wk, 'end.png'))

    def sticker(self, lines, out):
        T = self.T
        im = Image.new('RGBA', (1000, 500), (0, 0, 0, 0)); d = ImageDraw.Draw(im); y = 10
        for s, kind in lines:
            size = 88 if kind == 'box' else 64
            f = self.F(size); b = d.textbbox((0, 0), s, font=f, stroke_width=8)
            while b[2] - b[0] > 900: size -= 4; f = self.F(size); b = d.textbbox((0, 0), s, font=f, stroke_width=8)
            tw = b[2] - b[0]
            if kind == 'box':
                x0 = 500 - tw / 2 - 22
                d.rounded_rectangle([x0, y + b[1] - 10, x0 + tw + 44, y + b[3] + 10], 24, fill=T['hot'], outline=WHT, width=6)
                d.text((500 - (b[2] + b[0]) / 2, y), s, font=f, fill=WHT)
            else:
                d.text((500 - (b[2] + b[0]) / 2, y), s, font=f, fill=WHT, stroke_width=8, stroke_fill=T['ink'])
            y += b[3] + 24
        im.crop(im.getbbox()).save(out)


def pop_scale(t0, base=1.0):
    """ffmpeg scale expression: pop from 30% to 115% then settle at 100%."""
    return (f"max(2,{base}*iw*if(lt(t,{t0}),0.02,if(lt(t,{t0}+0.18),0.3+0.85*(t-{t0})/0.18,"
            f"if(lt(t,{t0}+0.3),1.15-0.15*(t-{t0}-0.18)/0.12,1))))")


def render(cfg, base, wk, gfx):
    segs, pops, cuts = [], [], []
    t_acc = 0.0
    enc = ['-c:v', 'libx264', '-preset', 'medium', '-crf', '20', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '160k']
    silent = ['-f', 'lavfi', '-i', f'anullsrc=r={SR}:cl=stereo']
    it = cfg.get('intro')
    if it:
        d = float(it.get('seconds', 3)); out = os.path.join(wk, 'seg_00.mp4')
        run(['ffmpeg', '-v', 'error', '-y', '-loop', '1', '-framerate', str(FPS), '-i', os.path.join(wk, 'intro_bg.png'),
             '-loop', '1', '-framerate', str(FPS), '-i', os.path.join(wk, 'intro_title.png'), *silent,
             '-filter_complex', f"[1:v]scale=w='{pop_scale(0.3)}':h=-1:eval=frame[k];[0:v][k]overlay=960-w/2:600-h/2[v]",
             '-map', '[v]', '-map', '2:a', '-t', str(d), *enc, out])
        segs.append(out); pops.append(0.3); t_acc += d; cuts.append(t_acc)
    for i, clip in enumerate(cfg['clips']):
        src = gfx.path(clip['src']); ss = float(clip.get('start', 0))
        dur = float(clip.get('duration', probe_duration(src) - ss))
        X = {'left': 400, 'right': 1080}.get(clip.get('caption_side', 'left'), clip.get('caption_side'))
        inputs = ['-ss', str(ss), '-t', str(dur), '-i', src, '-i', os.path.join(wk, 'bg.png')]
        fc = (f"[0:v]fps={FPS},scale={CW}:{CH},setsar=1[c];[1:v]loop=-1:1,fps={FPS},trim=duration={dur}[bg];"
              f"[bg][c]overlay={CX}:{CY}:shortest=1[v0]")
        last, n = 'v0', 2
        for j, cap in enumerate(clip.get('captions', [])):
            a, b = float(cap['from']), float(cap['to'])
            inputs += ['-loop', '1', '-framerate', str(FPS), '-i', os.path.join(wk, f'cap_{i}_{j}.png')]
            fc += (f";[{n}:v]scale=w='{pop_scale(a, 0.8)}':h=-1:eval=frame[k{n}];"
                   f"[{last}][k{n}]overlay=x={X}-w/2:y={CY + CH - 28}-h:enable='between(t,{a},{b})':shortest=1[v{n}]")
            last = f'v{n}'; n += 1; pops.append(t_acc + a)
        mute = clip.get('mute', [])
        vol = '1' if not mute else ''.join(f'if(between(t,{a},{b}),0,' for a, b in mute) + '1' + ')' * len(mute)
        if clip.get('mute_all'):
            inputs += silent; aud = f'[{n}:a]anull[aout]'
        else:
            aud = (f"[0:a]loudnorm=I=-15:TP=-1.5,aresample={SR},aformat=channel_layouts=stereo,volume='{vol}':eval=frame,"
                   f"afade=t=in:d=0.15,afade=t=out:st={max(0, dur - 0.25)}:d=0.25,apad,atrim=duration={dur}[aout]")
        out = os.path.join(wk, f'seg_{i + 1:02d}.mp4')
        run(['ffmpeg', '-v', 'error', '-y', *inputs, '-filter_complex', fc + ';' + aud,
             '-map', f'[{last}]', '-map', '[aout]', '-t', str(dur), *enc, out])
        segs.append(out); t_acc += probe_duration(out); cuts.append(t_acc)
    en = cfg.get('end', {}); d = float(en.get('seconds', 3.5)); out = os.path.join(wk, 'seg_99.mp4')
    run(['ffmpeg', '-v', 'error', '-y', '-loop', '1', '-framerate', str(FPS), '-i', os.path.join(wk, 'bg.png'),
         '-loop', '1', '-framerate', str(FPS), '-i', os.path.join(wk, 'end.png'), *silent,
         '-filter_complex', f"[1:v]scale=w='{CW}*min(1,0.6+t*1.6)':h=-1:eval=frame[e];[0:v][e]overlay={CX + CW // 2}-w/2:{CY + CH // 2}-h/2[v]",
         '-map', '[v]', '-map', '2:a', '-t', str(d), *enc, out])
    segs.append(out); end_start = t_acc; t_acc += d
    cuts = cuts[:-1] + [end_start] if cuts and cuts[-1] != end_start else cuts
    return segs, t_acc, end_start, sorted(set(round(c, 3) for c in cuts)), pops, (float(it.get('seconds', 3)) if it else 0)


def make_bed(path, total, end_start, cuts, pops, intro_len, music, sfx):
    N = int(total * SR); t_all = np.arange(N) / SR; rng = np.random.default_rng(1)
    def add(buf, start, sig):
        i = int(start * SR)
        if 0 <= i < len(buf): j = min(len(buf), i + len(sig)); buf[i:j] += sig[:j - i]
    def pluck(f, dur, vol):
        t = np.arange(int(dur * SR)) / SR
        return (np.sin(2 * np.pi * f * t) + .45 * np.sin(4 * np.pi * f * t) + .2 * np.sin(6 * np.pi * f * t)) * np.exp(-t * 7) * vol
    mtof = lambda m: 440 * 2 ** ((m - 69) / 12)
    bed = np.zeros(N)
    if music:
        mus = np.zeros(N); beat = 60 / 116; bar = 4 * beat
        chords = [[60, 64, 67], [55, 59, 62], [57, 60, 64], [53, 57, 60]]; bass = [36, 43, 45, 41]
        mel = [72, 74, 76, 79, 76, 74, 72, 74, 74, 76, 79, 81, 79, 76, 74, 71, 72, 76, 81, 79, 76, 72, 76, 74, 72, 74, 77, 76, 74, 72, 69, 72]
        for b in range(int(total / bar) + 1):
            t0 = b * bar
            for k in range(8):
                for i, m in enumerate(chords[b % 4]): add(mus, t0 + k * beat / 2 + i * .012, pluck(mtof(m + 12), .35, .16 if k % 2 else .1))
            for k in (0, 2, 2.5):
                tt = np.arange(int(.5 * SR)) / SR; f = mtof(bass[b % 4])
                add(mus, t0 + k * beat, (np.sin(2 * np.pi * f * tt) + .09 * np.sign(np.sin(2 * np.pi * f * tt))) * np.exp(-tt * 4) * .45)
            if b % 8 >= 4:
                for k in range(8): add(mus, t0 + k * beat / 2, pluck(mtof(mel[(b % 4) * 8 + k]), .3, .22))
            for k in range(4):
                tt = np.arange(int(.18 * SR)) / SR
                add(mus, t0 + k * beat, np.sin(2 * np.pi * (110 * np.exp(-tt * 18) + 45) * tt) * np.exp(-tt * 14) * .7)
                if k % 2:
                    n = int(.15 * SR); add(mus, t0 + k * beat, rng.normal(0, 1, n) * np.exp(-np.arange(n) / SR * 22) * .25)
                h = rng.normal(0, 1, int(.04 * SR)); h = np.diff(h, prepend=0) * np.exp(-np.arange(len(h)) / SR * 90)
                add(mus, t0 + k * beat + beat / 2, h * .12)
        mus /= np.max(np.abs(mus)) + 1e-9
        lvl = np.full(N, .16); lvl[t_all < max(intro_len, .6)] = .55; lvl[t_all >= end_start] = .6
        k = int(.4 * SR); lvl = np.convolve(lvl, np.ones(k) / k, mode='same')
        bed += mus * lvl * np.clip((total - t_all) / 1.2, 0, 1)
    if sfx:
        for c in cuts:  # whoosh: band-swept noise
            n = int(.45 * SR); x = rng.normal(0, 1, n); tt = np.arange(n) / SR
            a = np.exp(-2 * np.pi * (300 + 5000 * np.sin(np.pi * tt / .45) ** 2) / SR); y = np.zeros(n); p = 0.0
            for i in range(n): p = (1 - a[i]) * x[i] + a[i] * p; y[i] = p
            add(bed, c - .22, y * np.sin(np.pi * tt / .45) ** 2 * 1.4)
        for p0 in pops:
            tt = np.arange(int(.12 * SR)) / SR; add(bed, p0, np.sin(2 * np.pi * (500 + 1800 * tt / .12) * tt) * np.exp(-tt * 35) * .55)
        for t0 in ([0.1] if intro_len else []) + [end_start + .1]:
            for i, m in enumerate([84, 88, 91, 96]): add(bed, t0 + i * .09, pluck(mtof(m), 1.2, .3))
    out = np.clip(np.stack([bed, bed], 1), -1, 1)
    with wave.open(path, 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((out * 32000).astype('<i2').tobytes())


def main():
    if len(sys.argv) < 2: sys.exit(__doc__)
    cfg_path = os.path.abspath(sys.argv[1]); base = os.path.dirname(cfg_path)
    cfg = json.load(open(cfg_path, encoding='utf-8'))
    out = cfg.get('out', 'promo.mp4'); out = out if os.path.isabs(out) else os.path.join(os.getcwd(), out)
    wk = cfg.get('workdir') or tempfile.mkdtemp(prefix='promo-'); os.makedirs(wk, exist_ok=True)
    g = Gfx(cfg, base, wk); g.build()
    if '--preview' in sys.argv:
        bg = Image.open(os.path.join(wk, 'bg.png')); e = Image.open(os.path.join(wk, 'end.png')); bg.paste(e, (CX, CY))
        sheet = Image.new('RGB', (W, H * 2)); sheet.paste(bg, (0, H))
        if os.path.exists(os.path.join(wk, 'intro_bg.png')):
            i = Image.open(os.path.join(wk, 'intro_bg.png')); t = Image.open(os.path.join(wk, 'intro_title.png'))
            i.paste(t, ((W - t.width) // 2, 600 - t.height // 2), t); sheet.paste(i, (0, 0))
        p = os.path.join(wk, 'preview.jpg'); sheet.resize((960, 1080)).save(p); print('preview:', p); return
    segs, total, end_start, cuts, pops, intro_len = render(cfg, base, wk, g)
    bed = os.path.join(wk, 'bed.wav')
    make_bed(bed, total, end_start, cuts, pops, intro_len, cfg.get('music', False), cfg.get('sfx', True))
    lst = os.path.join(wk, 'list.txt'); open(lst, 'w').write(''.join(f"file '{s}'\n" for s in segs))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', lst, '-i', bed, '-filter_complex',
         '[0:a][1:a]amix=inputs=2:normalize=0:duration=first,alimiter=limit=0.95[a]',
         '-map', '0:v', '-map', '[a]', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart', out])
    cover = os.path.splitext(out)[0] + '-cover.jpg'
    run(['ffmpeg', '-v', 'error', '-y', '-ss', str(min(2, intro_len or 2)), '-i', out, '-frames:v', '1', '-vf', 'scale=1280:-1', cover])
    print(json.dumps({'video': out, 'cover': cover, 'seconds': round(total, 2), 'workdir': wk}, ensure_ascii=False))


if __name__ == '__main__':
    main()
