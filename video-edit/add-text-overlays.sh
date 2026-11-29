#!/bin/bash
# Version 2: same edit + spoken subtitles, keyword chips and the 4 animated text templates
set -e
S=/tmp/claude-0/-home-user-nongbua-insider/11456405-258a-551b-ad31-248a1a0c35e2/scratchpad
U=/root/.claude/uploads/11456405-258a-551b-ad31-248a1a0c35e2
W=$S/work; OV=$S/ov; cd $W
LOGO=$U/8e4c97f6-image.png
VO=$U/89aaef16-ElevenLabs_2026-11-29T11_03_11_Will_-_Slow_Confident_and_Distant_pvc_s50_sim75_v4.mp3
ENC="-c:v libx264 -preset veryfast -crf 20 -pix_fmt yuv420p -r 30 -c:a aac -b:a 192k -ar 48000 -ac 2"
BASE="scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,fps=30,setsar=1"

# opening shot again, without the old "เชิญเที่ยว" text (the TITLE template replaces it)
d=6
ffmpeg -v error -y -ss 0 -t $d -i $U/90f147e7-*.mp4 -filter_complex \
 "[0:v]$BASE,scale=w='trunc(1920*(1+0.06*t/$d)/2)*2':h=-2:eval=frame,crop=1920:1080,eq=saturation=1.15:contrast=1.04,fade=in:st=0:d=0.25,fade=out:st=5.75:d=0.25[v];[0:a]volume=0.12,aresample=48000[a]" \
 -map "[v]" -map "[a]" -t $d $ENC a01b.mp4
sed 's/a01.mp4/a01b.mp4/' list.txt > list2.txt
ffmpeg -v error -y -f concat -safe 0 -i list2.txt -c copy joined2.mp4

# --- inputs
IN=(-i joined2.mp4 -i $LOGO -i "$VO")
n=3
FC="[1:v]scale=170:170,format=rgba,colorchannelmixer=aa=0.95[lg];[0:v][lg]overlay=W-w-40:36[v0];"
cur=v0
# animated templates: name start duration
for spec in "title 0.6 5" "location 16.2 5" "date 21.4 5" "call 117.7 3"; do
  set -- $spec; IN+=(-framerate 30 -i $OV/$1/%04d.png)
  FC+="[$n:v]format=rgba,fade=out:st=$(echo "$3-0.4"|bc):d=0.4:alpha=1,setpts=PTS-STARTPTS+$2/TB[t$n];[$cur][t$n]overlay=0:0:eof_action=pass[v$n];"
  cur=v$n; n=$((n+1))
done
# captions / chips from caps.json
while IFS='|' read id kind st en; do
  dur=$(echo "$en-$st"|bc)
  IN+=(-loop 1 -framerate 30 -t $dur -i $OV/$id.png)
  if [ "$kind" = chip ]; then X="'if(lt(t-$st\,0.35)\,-70+(t-$st)/0.35*70\,0)'"; else X=0; fi
  FC+="[$n:v]format=rgba,fade=in:st=0:d=0.3:alpha=1,fade=out:st=$(echo "$dur-0.3"|bc):d=0.3:alpha=1,setpts=PTS-STARTPTS+$st/TB[c$n];[$cur][c$n]overlay=x=$X:y=0:eof_action=pass[v$n];"
  cur=v$n; n=$((n+1))
done < <(python3 -c "import json;[print(f\"{c['id']}|{c['kind']}|{c['st']}|{c['en']}\") for c in json.load(open('$S/caps.json'))]")

# sfx at interview cuts (same times as v1)
MIX="[base][vo]"; k=2
for t in 65.8 78.3 86.4 93.1 108.9 117.6; do
  IN+=(-i sfx.wav); ms=$(echo "($t-0.32)*1000/1"|bc)
  FC+="[$n:a]adelay=$ms|$ms[s$n];"; MIX+="[s$n]"; n=$((n+1)); k=$((k+1))
done
FC+="[2:a]adelay=800|800,volume=1.25,aresample=48000[vo];[0:a]aresample=48000[base];${MIX}amix=inputs=$k:normalize=0:duration=first,alimiter=limit=0.95[a]"

ffmpeg -v error -y "${IN[@]}" -filter_complex "$FC" -map "[$cur]" -map "[a]" \
  -c:v libx264 -preset medium -crf 19 -pix_fmt yuv420p -c:a aac -b:a 192k -movflags +faststart -t 125.43 "$S/คลิปเชิญเที่ยว_หนองบัวลำภู_v2.mp4"
ffprobe -v error -show_entries format=duration -of csv=p=0 "$S/คลิปเชิญเที่ยว_หนองบัวลำภู_v2.mp4"
