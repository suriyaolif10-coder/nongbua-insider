#!/bin/bash
set -e
U=$(realpath "${1:-./media}")   # โฟลเดอร์ที่มีคลิป โลโก้ และเสียงบรรยาย
S=$(realpath -m "${2:-./out}"); mkdir -p "$S"   # โฟลเดอร์ผลลัพธ์
W=$S/work; mkdir -p $W; cd $W
F=/usr/share/fonts/opentype/tlwg/Loma-Bold.otf
LOGO=${LOGO:-$U/logo.png}   # โลโก้ PNG พื้นใส
VO=${VO:-$U/voiceover.mp3}   # ไฟล์เสียงบรรยาย
f() { ls "$U"/*"$1"*.mp4 | head -1; }   # หาไฟล์คลิปจากส่วนหนึ่งของชื่อ

ENC="-c:v libx264 -preset veryfast -crf 20 -pix_fmt yuv420p -r 30 -c:a aac -b:a 192k -ar 48000 -ac 2"
BASE="scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,fps=30,setsar=1"

# --- B-roll segment: file start dur outname [extra video filter] (slow Ken Burns zoom, quiet ambient)
broll() {
  local src=$(f $1) st=$2 d=$3 out=$4 extra=$5
  ffmpeg -v error -y -ss $st -t $d -i "$src" -filter_complex \
   "[0:v]$BASE,scale=w='trunc(1920*(1+0.06*t/$d)/2)*2':h=-2:eval=frame,crop=1920:1080,eq=saturation=1.15:contrast=1.04,fade=in:st=0:d=0.25,fade=out:st=$(echo "$d-0.25"|bc):d=0.25${extra}[v];[0:a]volume=0.12,aresample=48000[a]" \
   -map "[v]" -map "[a]" -t $d $ENC $out
}

# --- Interview segment: punch-in zoom, white flash, vignette, lower third, blinking tag, boosted voice
interview() {
  local src=$(f $1) st=$2 d=$3 out=$4
  ffmpeg -v error -y -ss $st -t $d -i "$src" -filter_complex \
   "[0:v]$BASE,scale=w='trunc(1920*(1+0.15*max(0\,1-t/0.4)+0.05*t/$d)/2)*2':h=-2:eval=frame,crop=1920:1080,eq=saturation=1.2:contrast=1.06:brightness=0.02,vignette=PI/5,\
fade=in:st=0:d=0.35:color=white,fade=out:st=$(echo "$d-0.2"|bc):d=0.2,\
drawbox=x=0:y=ih-215:w=iw:h=6:color=0xFFD400@0.0:t=fill,\
drawtext=fontfile=$F:text='เสียงจากชุมชน':fontsize=58:fontcolor=white:box=1:boxcolor=0xC8102E@0.92:boxborderw=18:x='if(lt(t\,0.6)\,-700+t/0.6*770\,70)':y=h-230,\
drawtext=fontfile=$F:text='งานสายแนนเกี่ยวใจ สายใยแพรพรรณลุ่มภู':fontsize=40:fontcolor=0x1B2A6B:box=1:boxcolor=0xFFFFFF@0.92:boxborderw=14:x='if(lt(t\,0.8)\,-1100+t/0.8*1170\,70)':y=h-135,\
drawtext=fontfile=$F:text='REC  สัมภาษณ์':fontsize=42:fontcolor=0xFF3B3B:box=1:boxcolor=0x000000@0.5:boxborderw=12:x=50:y=50:alpha='if(lt(mod(t\,1)\,0.6)\,1\,0.35)'[v];\
[0:a]highpass=f=90,acompressor=threshold=0.08:ratio=4:attack=5:release=120:makeup=2,loudnorm=I=-16:TP=-1.5,aresample=48000,afade=in:st=0:d=0.15,afade=out:st=$(echo "$d-0.2"|bc):d=0.2[a]" \
   -map "[v]" -map "[a]" -t $d $ENC $out
}

# ===== Part 1: voiceover montage (~66 s)
broll 90f147e7 0 6 a01.mp4 ",drawtext=fontfile=$F:text='เชิญเที่ยว หนองบัวลำภู':fontsize=120:fontcolor=white:borderw=8:bordercolor=0x1B2A6B:x=(w-tw)/2:y=h-260:alpha='if(lt(t\,0.6)\,0\,if(lt(t\,1.2)\,(t-0.6)/0.6\,if(lt(t\,5.2)\,1\,max(0\,(5.8-t)/0.6))))'"
broll ac780f50 0 4 a02.mp4
broll d426eb3c 0 8 a03.mp4
broll 90f147e7 6 6 a04.mp4
broll 12db353e 0 4.5 a05.mp4
broll 425fbcd3 0 5 a06.mp4
broll 4274c2a8 0 6.5 a07.mp4
broll c78b9aae 0 5 a08.mp4
broll 93699de4 0 3.9 a09.mp4
broll 90f147e7 12 4 a10.mp4
broll 90f147e7 16 4 a11.mp4
broll 970e9fae 0 4.9 a12.mp4
broll 90f147e7 20 4 a13.mp4

# ===== Part 2: interviews
interview 00d46a49 0 12.5 b01.mp4
interview 1912ee0c 0 8.1 b02.mp4
interview 4f472686 0 6.7 b03.mp4
interview 7925760f 0 15.8 b04.mp4
interview 3f544007 0 8.7 b05.mp4

# ===== Part 3: outro on stage with live music
src=$(f e47c0631)
ffmpeg -v error -y -t 7.8 -i "$src" -loop 1 -t 7.8 -i $LOGO -filter_complex \
 "[0:v]$BASE,fade=in:st=0:d=0.35:color=white,eq=saturation=1.15:brightness='-0.22*min(1\,max(0\,(t-3)/0.6))':eval=frame,fade=out:st=6.8:d=1[bg];\
[1:v]scale=360:360,format=rgba,fade=in:st=3:d=0.6:alpha=1[lg];[bg][lg]overlay=(W-w)/2:200[v1];\
[v1]drawtext=fontfile=$F:text='แล้วพบกันที่ หนองบัวลำภู':fontsize=96:fontcolor=white:borderw=7:bordercolor=0xC8102E:x=(w-tw)/2:y=620:alpha='if(lt(t\,3.4)\,0\,min(1\,(t-3.4)/0.6))',\
drawtext=fontfile=$F:text='สำนักงานพัฒนาชุมชนจังหวัดหนองบัวลำภู':fontsize=54:fontcolor=0x1B2A6B:box=1:boxcolor=0xFFFFFF@0.9:boxborderw=14:x=(w-tw)/2:y=780:alpha='if(lt(t\,3.8)\,0\,min(1\,(t-3.8)/0.6))'[v];\
[0:a]volume=0.9,afade=in:st=0:d=0.3,afade=out:st=6.3:d=1.5,aresample=48000[a]" \
 -map "[v]" -map "[a]" -t 7.8 $ENC c01.mp4

ls a*.mp4 b*.mp4 c*.mp4 | sed "s/^/file '/;s/$/'/" > list.txt
ffmpeg -v error -y -f concat -safe 0 -i list.txt -c copy joined.mp4

# Part 1 length (where interviews start) and interview start times for SFX
P1=$(for x in a*.mp4; do ffprobe -v error -show_entries format=duration -of csv=p=0 $x; done | paste -sd+ | bc)
T=$P1; TIMES=""
for x in b*.mp4 c01.mp4; do TIMES="$TIMES $T"; T=$(echo "$T + $(ffprobe -v error -show_entries format=duration -of csv=p=0 $x)" | bc); done
echo "Part1=$P1 starts:$TIMES"

# whoosh + pop sfx
ffmpeg -v error -y -f lavfi -i "anoisesrc=d=0.6:c=pink:a=0.8" -f lavfi -i "sine=f=1400:d=0.25" -filter_complex \
 "[0:a]highpass=f=600,lowpass=f=5000,afade=in:d=0.35,afade=out:st=0.35:d=0.25,volume=0.7[n];[1:a]afade=out:st=0:d=0.25,volume=0.35,adelay=320[p];[n][p]amix=2:normalize=0,aresample=48000,pan=stereo|c0=c0|c1=c0[s]" -map "[s]" sfx.wav

# Final: logo throughout, VO ducking ambient in part 1, sfx at each interview cut
SFXIN=""; SFXF=""; i=3; MIX="[base][vo]"; n=2
for t in $TIMES; do
  ms=$(echo "($t-0.32)*1000/1" | bc); SFXIN="$SFXIN -i sfx.wav"
  SFXF="$SFXF[$i:a]adelay=$ms|$ms[s$i];"; MIX="$MIX[s$i]"; i=$((i+1)); n=$((n+1))
done
ffmpeg -v error -y -i joined.mp4 -i $LOGO -i "$VO" $SFXIN -filter_complex \
 "[1:v]scale=170:170,format=rgba,colorchannelmixer=aa=0.95[lg];[0:v][lg]overlay=W-w-40:36[v];\
[2:a]adelay=800|800,volume=1.25,aresample=48000[vo];[0:a]aresample=48000[base];$SFXF\
${MIX}amix=inputs=$n:normalize=0:duration=first,alimiter=limit=0.95[a]" \
 -map "[v]" -map "[a]" -c:v libx264 -preset medium -crf 19 -pix_fmt yuv420p -c:a aac -b:a 192k -movflags +faststart $S/final.mp4
ffprobe -v error -show_entries format=duration -of csv=p=0 $S/final.mp4
