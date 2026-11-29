#!/usr/bin/env python3
"""Find who is talking in a clip without speech-to-text: lists speech segments
(time, level, median pitch) and writes a contact sheet of the on-camera person's
face at each segment, so you can see whether their mouth moves.

Usage: python3 speech_check.py clip.mp4 FACE_X FACE_Y [out.jpg]
  FACE_X / FACE_Y = centre of the face in the source frame (pixels at full size).

Read the sheet: mouth moving = the on-camera person (keep); mouth closed or face
missing while there is speech = someone off camera, usually the interviewer
(add that range to the clip's "mute", or trim it off with start/duration).
"""
import subprocess, sys, tempfile, os, wave
import numpy as np
from PIL import Image, ImageDraw

src, fx, fy = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
out = sys.argv[4] if len(sys.argv) > 4 else os.path.splitext(src)[0] + '-speech.jpg'
tmp = tempfile.mkdtemp()
wav = os.path.join(tmp, 'a.wav')
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', src, '-ac', '1', '-ar', '16000', wav], check=True)
w = wave.open(wav); x = np.frombuffer(w.readframes(w.getnframes()), '<i2').astype(float) / 32768
SR, hop, win = 16000, 160, 640
n = (len(x) - win) // hop
db = np.array([20 * np.log10(np.sqrt(np.mean(x[i * hop:i * hop + win] ** 2)) + 1e-9) for i in range(n)])
f0 = np.zeros(n)
for i in range(n):
    if db[i] < -38: continue
    fr = x[i * hop:i * hop + win] - x[i * hop:i * hop + win].mean()
    ac = np.correlate(fr, fr, 'full')[win - 1:]; lo, hi = SR // 400, SR // 70
    k = np.argmax(ac[lo:hi]) + lo
    if ac[k] > .45 * ac[0]: f0[i] = SR / k
act = np.convolve(db > np.percentile(db, 30) + 10, np.ones(25), 'same') > 3
segs, s = [], None
for i, a in enumerate(list(act) + [False]):
    if a and s is None: s = i
    if not a and s is not None:
        if i - s > 15: segs.append((s / 100, i / 100))
        s = None
rows = []
for a, b in segs:
    sl = slice(int(a * 100), int(b * 100)); p = f0[sl]; p = p[p > 0]
    print(f'{a:6.2f}-{b:6.2f}s  level {np.median(db[sl]):5.1f} dB  pitch {np.median(p) if len(p) else 0:4.0f} Hz')
    ims = []
    for k in range(4):
        t = a + (b - a) * (k + .5) / 4; f = os.path.join(tmp, 'f.jpg')
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', str(t), '-i', src, '-frames:v', '1', '-vf',
                        f'crop=440:440:{max(0, fx - 220)}:{max(0, fy - 220)},scale=150:150', f], check=True)
        ims.append(Image.open(f).copy())
    rows.append((a, b, ims))
g = Image.new('RGB', (110 + 4 * 150, max(1, len(rows)) * 150), 'white'); d = ImageDraw.Draw(g)
for i, (a, b, ims) in enumerate(rows):
    d.text((5, i * 150 + 65), f'{a:.1f}-{b:.1f}s', fill='black')
    for k, im in enumerate(ims): g.paste(im, (110 + k * 150, i * 150))
g.save(out); print('sheet:', out)
