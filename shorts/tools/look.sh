#!/usr/bin/env bash
# 0단계 · 원본 살펴보기
# 원본 영상의 길이·크기를 알려 주고, N초마다 한 장씩 뽑은 미리보기 판(시간 표시 포함)을 만듭니다.
# 이 판을 보고 AI가 "제일 재밌는 장면"과 컷 위치를 고릅니다.
#
# 사용: shorts/tools/look.sh <원본영상> [작업폴더] [간격초=1]
set -euo pipefail
src="$1"
out="${2:-shorts/work/$(basename "${src%.*}")}"
step="${3:-1}"
here="$(cd "$(dirname "$0")/.." && pwd)"
font="$here/fonts/Pretendard-SemiBold.otf"
mkdir -p "$out/look"

ffprobe -v error -show_entries format=duration:stream=codec_type,width,height,r_frame_rate \
  -of default=nw=1 "$src" | tee "$out/look/info.txt"

dur=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$src")
# 한 판에 4x5=20장. 길면 판이 여러 장 생깁니다.
ffmpeg -v error -y -i "$src" -vf "fps=1/${step},scale=360:-2,drawtext=fontfile='${font}':text='%{pts\\:hms}':x=8:y=8:fontsize=26:fontcolor=white:box=1:boxcolor=black@0.6:boxborderw=6,tile=4x5:padding=4:margin=4" \
  -fps_mode vfr "$out/look/sheet_%02d.jpg"

# 장면이 크게 바뀌는 지점(컷 후보)
ffmpeg -v error -i "$src" -vf "scdet=threshold=12" -f null - 2>&1 \
  | grep -o "lavfi.scd.time: [0-9.]*" | awk '{print $2}' > "$out/look/scenes.txt" || true

echo "길이: ${dur}s · 미리보기 판: $(ls "$out"/look/sheet_*.jpg | wc -l)장 · 장면 전환 후보: $(wc -l < "$out/look/scenes.txt")곳"
echo "결과: $out/look/"
