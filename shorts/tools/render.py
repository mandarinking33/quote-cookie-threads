#!/usr/bin/env python3
"""2단계 · 영상 편집 (목소리 없이)

plan.json 대로 원본을 잘라 붙여 세로 1080x1920 무음 영상을 만들고 자막을 입힙니다.
결과: <작업폴더>/step2.mp4, subs.ass, 자막표.txt

사용: python3 shorts/tools/render.py shorts/work/<이름>/plan.json
"""
import json, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
FONTS = HERE / "fonts"
W, H, FPS = 1080, 1920, 30


def load(plan_path):
    plan_path = Path(plan_path).resolve()
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    work = plan_path.parent
    src = Path(plan["source"])
    if not src.is_absolute():
        src = (work / src).resolve()
    return plan, work, src


def timeline(plan):
    """컷마다 시작 시각, 자막 줄마다 [시작, 끝]을 계산."""
    cuts, t = [], 0.0
    for c in plan["cuts"]:
        d = float(c.get("dur", 1.5))
        cuts.append({**c, "t0": t, "t1": t + d, "dur": d})
        t += d
    lines, i = [], 0
    for ln in plan.get("lines", []):
        n = int(ln.get("cuts", 1))
        if i >= len(cuts):
            sys.exit(f"자막 줄이 컷보다 많습니다: {ln['text']!r}")
        j = min(i + n, len(cuts))
        lines.append({**ln, "t0": cuts[i]["t0"], "t1": cuts[j - 1]["t1"]})
        i = j
    return cuts, lines, t


def ts(s):
    cs = int(round(s * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def ass_text(s):
    # *강조* → 노란 글씨, 줄바꿈은 \n
    parts = s.replace("\n", "\\N").split("*")
    out = parts[0]
    for k, part in enumerate(parts[1:]):
        out += ("{\\c&H0000E5FF&}" if k % 2 == 0 else "{\\c&H00FFFFFF&}") + part
    return out


def write_ass(path, plan, lines, total):
    st = plan.get("style", {})
    size = int(st.get("size", 80))
    margin = int(st.get("bottom", 560))
    rows = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}",
        "WrapStyle: 0", "ScaledBorderAndShadow: yes", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Sub,Pretendard ExtraBold,{size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,"
        f"0,0,0,0,100,100,0,0,1,7,2,2,80,80,{margin},1",
        "Style: Title,Pretendard ExtraBold,66,&H00FFFFFF,&H00FFFFFF,&H00F68231,&H00F68231,"
        "0,0,0,0,100,100,0,0,3,18,0,8,90,90,170,1",
        "", "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    if plan.get("title"):
        rows.append(f"Dialogue: 1,{ts(0)},{ts(total)},Title,,0,0,0,,{ass_text(plan['title'])}")
    for ln in lines:
        if ln.get("text"):
            # 살짝 튀어나오는 효과(110% → 100%)
            pop = "{\\fscx112\\fscy112\\t(0,90,\\fscx100\\fscy100)}"
            rows.append(f"Dialogue: 0,{ts(ln['t0'])},{ts(ln['t1'])},Sub,,0,0,0,,{pop}{ass_text(ln['text'])}")
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")


def main():
    plan, work, src = load(sys.argv[1])
    cuts, lines, total = timeline(plan)

    args = ["ffmpeg", "-v", "error", "-y"]
    chains = []
    for i, c in enumerate(cuts):
        args += ["-ss", f"{float(c['at']):.3f}", "-t", f"{c['dur']:.3f}", "-i", str(src)]
        z = float(c.get("zoom", 1.0))
        fx = float(c.get("focus", 0.5))   # 0 = 왼쪽, 0.5 = 가운데, 1 = 오른쪽
        fy = float(c.get("focus_y", 0.5))
        chains.append(
            f"[{i}:v]setpts=PTS-STARTPTS,"
            f"scale={int(W * z)}:{int(H * z)}:force_original_aspect_ratio=increase,"
            f"crop={W}:{H}:(iw-{W})*{fx}:(ih-{H})*{fy},fps={FPS},setsar=1,"
            f"trim=duration={c['dur']:.3f}[v{i}]"
        )
    ass = work / "subs.ass"
    write_ass(ass, plan, lines, total)
    concat = "".join(f"[v{i}]" for i in range(len(cuts)))
    chains.append(f"{concat}concat=n={len(cuts)}:v=1:a=0,"
                  f"ass='{ass}':fontsdir='{FONTS}',format=yuv420p[out]")
    out = work / "step2.mp4"
    args += ["-filter_complex", ";\n".join(chains), "-map", "[out]", "-an",
             "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-movflags", "+faststart", str(out)]
    subprocess.run(args, check=True)

    table = [f"[제목] {plan['title']}", ""] if plan.get("title") else []
    for n, ln in enumerate(lines, 1):
        table.append(f"{n:>2}. {ln['t0']:5.1f}~{ln['t1']:5.1f}s  {ln.get('text', '').replace(chr(10), ' / ')}")
    (work / "자막표.txt").write_text("\n".join(table) + "\n", encoding="utf-8")
    print(f"완료: {out}  ({total:.1f}초, 컷 {len(cuts)}개, 자막 {len(lines)}줄)")


if __name__ == "__main__":
    main()
