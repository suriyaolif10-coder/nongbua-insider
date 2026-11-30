---
name: community-promo-video
description: Make a landscape (16:9) promo video inviting people to come see and buy community / OTOP products, from the user's own phone clips of vendors. Use when the user sends vendor or market clips and asks for a clip that invites people to come and buy (เชิญชวนมาชมซื้อสินค้า, คลิปโปรโมทของดีชุมชน, ของดีอำเภอ, งานแพรพรรณลุ่มภู, Nong Bua Lam Phu event clips), or asks for "the same style as last time".
---

# Community product promo video

Builds the video with `ffmpeg` + Python (Pillow, numpy) from the user's real footage.
Everything is local: fonts and the event logos are in `assets/`, and the sound effects
(plus the optional tune) are synthesised in code, so nothing has to be downloaded.

## What the finished video looks like
- **1920x1080 landscape.** The user's clip plays full-frame in a white-framed 16:9 box (left).
- **Top bar:** round logos, the tall 33-years logo, the event title logo, "ชม • ชิม • ช้อป" and a pill such as "ของดีอำเภอโนนสัง".
- **Right column:** "มีอะไรบ้าง?" plus 3 polaroids of the products, each a frame grabbed from a clip.
- **Ribbon** under the clip, e.g. "แวะมาอุดหนุน ของดีอำเภอโนนสัง!".
- **Intro card (3 s):** logo row, kicker line, the title logo popping in, a pill and a sub line.
- **End card (3.5 s):** "แวะมาอุดหนุน กันนะ!" with the title logo.
- **Captions:** pop-in stickers with a product name in a box and a short line, in the
  **lower corner of the clip with no face** (`caption_side`).
- **Audio:** the vendors' own voices, loudness-normalised. Whoosh on each cut, pop on each
  caption, chime on the cards. Background music is off by default.

## What this user asked for (keep these defaults)
1. Landscape, with the clip full-frame (not cropped to vertical).
2. Pink theme (`"theme": "pink"`; `yellow` and `green` also exist).
3. Captions must never cover a face. Check frames and pick `caption_side` per clip.
4. Remove the **interviewer's** voice but keep every vendor's voice.
   The person talking on camera in a selfie clip is **not** the interviewer: keep their voice.
5. No background music (`"music": false`); keep the sound effects.
6. Include the logos in `assets/logos/` and the wording "ของดีอำเภอโนนสัง".
7. The event year is **2027**. Leave out "ภูมิภาค ครั้งที่ 2".
8. The title uses the user's **"Bold Long Shadow"** style, drawn from text (`title_text` + `title_style`).
   Its CSS: Prompt 900, colour #FFE600, eight 1px…8px #7A0C14 shadows, then `9px 9px 12px rgba(0,0,0,.45)`,
   line-height 0.9, `rotate(-1.5deg)`. Depth and blur scale with the font size (they were written for 84px).
   The pink 3D title logo (`title-2027.png`) is kept as an alternative.

## Steps
1. **Look at every clip.** Extract a strip of frames per clip with ffmpeg and read them, to learn:
   - what product each vendor sells (read the signs in the stall);
   - where the face is, which sets `caption_side`: `left`, `right`, or a pixel x for the caption centre;
   - good frames for the product polaroids.

   Uploads can contain byte-identical duplicates. Compare them with `md5sum` and use each clip once.
2. **Find the interviewer's voice** with `python3 scripts/speech_check.py clip.mp4 FACE_X FACE_Y`.
   - Speech while the on-camera mouth is closed, or with no face in frame, comes from off camera.
   - Mute those ranges (`"mute": [[a, b]]`). If the range is at the start or end, trim it with `start` / `duration`.
   - If you are unsure, keep the audio and tell the user.
   - Speech-to-text models cannot be downloaded in this environment, so do not rely on one.
3. **Write a config** by copying `examples/nonsang-2027.json`.
   - Point `src` / `clip` at the user's files, relative to the config file or absolute.
   - Logo names resolve from the config folder first, then from `assets/logos/`.
4. **Check the layout first:** `python3 scripts/promo.py config.json --preview`, then read the preview.jpg it prints.
5. **Render:** `python3 scripts/promo.py config.json`. This takes about 1.5 min for a 70 s video.
   - It writes the video and a `-cover.jpg` next to it.
   - Check 3–4 frames with ffmpeg `select` + `tile`.
6. **Deliver:**
   - Copy the result into `output/`, send it with SendUserFile, then commit and push.
   - Offer a caption for the post, with hashtags such as #ของดีโนนสัง #หนองบัวลำภู33ปี #แพรพรรณลุ่มภูสู่สากล2027.

## Config reference
| key | meaning |
|---|---|
| `out`, `workdir` | output video path; scratch folder (optional) |
| `theme` | `pink` / `yellow` / `green`, or `{bg, stripe, hot, light, ink}` RGB lists |
| `round_logos`, `tall_logos`, `title_logo` | logo files (see `assets/logos/`) |
| `title_text`, `title_style` | draw the title from text instead of `title_logo`: lines + `{fill, shadow, depth, blur, rotate, line_height, font}` |
| `topbar_text`, `topbar_pill`, `side_title`, `ribbon` | texts |
| `intro` | `{seconds, kicker, pill, sub}`; omit to skip the intro |
| `end` | `{seconds, line1, line2, sub}` |
| `products` | up to 3 `{clip, at, label}` (or `{image, label}`) |
| `music`, `sfx` | booleans |
| `clips[]` | `{src, start, duration, caption_side, mute: [[a,b]], mute_all, captions: [{from, to, lines: [[text, "box"\|"text"]]}]}` |

## Notes
- **Thai text** uses `assets/fonts/Kanit-ExtraBold.ttf`. `Prompt-Black.ttf` matches the digits in the title logo.
- **Changing the year on the title logo:** don't redraw the whole logo.
  - Erase the old digit, its outline and its 26 px diagonal shadow.
  - Draw the new digit with Prompt Black: pink `#FF3D9A`, 3 px dark outline `#3A0E52`, shadow extruded down-right.
  - Where the old digit hid the previous digit's shadow, restore that shadow.
  - `title-2026.png` is kept as the original.
- **The province seal and OTOP logos** were cropped from a banner, so they are low-res.
  Replace them in `assets/logos/` if the user sends proper files.
- **Product names** come from what is visible on screen. Tell the user which names were guessed.
