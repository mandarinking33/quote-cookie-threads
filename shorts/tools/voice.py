#!/usr/bin/env python3
"""3단계 · 소리 입히기 (목소리 · 효과음)

확정된 자막(plan.json의 lines)을 그대로 읽어 목소리를 만들고,
컷이 바뀔 때마다 '휙' 효과음을 넣어 step2.mp4에 합칩니다. → final.mp4

목소리 엔진 (plan.json의 "voice.engine")
  google : Google Cloud TTS (자연스러운 한국어). 키는 환경의 비밀값으로 넣어 둠.
  espeak : 오프라인 기계음. 키가 없을 때 시험용.

사용: python3 shorts/tools/voice.py shorts/work/<이름>/plan.json
"""
import base64, json, os, re, subprocess, sys, urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from render import load, timeline  # noqa: E402

MAX_SPEED = 1.45  # 자리가 모자랄 때 최대 이만큼 빠르게


def clean(text):
    return re.sub(r"[*\n]", " ", text).strip()


def tts_google(text, out, v):
    body = json.dumps({
        "input": {"text": text},
        "voice": {"languageCode": "ko-KR", "name": v.get("name", "ko-KR-Neural2-C")},
        "audioConfig": {"audioEncoding": "LINEAR16", "sampleRateHertz": 44100,
                        "speakingRate": float(v.get("rate", 1.1)), "pitch": float(v.get("pitch", 0))},
    }).encode()
    req = urllib.request.Request(
        "https://texttospeech.googleapis.com/v1/text:synthesize", data=body,
        headers={"Content-Type": "application/json",
                 # 실제 키는 환경의 네트워크 비밀값으로 채워짐. 로컬에서 직접 돌릴 땐 GOOGLE_TTS_KEY.
                 "X-Goog-Api-Key": os.environ.get("GOOGLE_TTS_KEY", "injected-by-proxy")})
    with urllib.request.urlopen(req, timeout=60) as r:
        out.write_bytes(base64.b64decode(json.load(r)["audioContent"]))


def tts_espeak(text, out, v):
    subprocess.run(["espeak-ng", "-v", "ko", "-s", str(int(175 * float(v.get("rate", 1.1)))),
                    "-w", str(out), text], check=True)


def duration(p):
    return float(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)]))


def atempo(x):
    parts = []
    while x > 2.0:
        parts.append("atempo=2.0"); x /= 2.0
    parts.append(f"atempo={x:.4f}")
    return ",".join(parts)


def main():
    plan, work, _ = load(sys.argv[1])
    cuts, lines, total = timeline(plan)
    v = plan.get("voice", {})
    engine = v.get("engine", "google")
    tts = {"google": tts_google, "espeak": tts_espeak}[engine]
    video = work / "step2.mp4"
    if not video.exists():
        sys.exit("step2.mp4가 없습니다. render.py를 먼저 돌리세요.")

    vdir = work / "voice"; vdir.mkdir(exist_ok=True)
    inputs, filters, mix, warn = ["-i", str(video)], [], [], []
    k = 1
    for n, ln in enumerate(lines, 1):
        say = clean(ln.get("say") or ln.get("text") or "")
        if not say:
            continue
        wav = vdir / f"{n:02d}.wav"
        tts(say, wav, v)
        slot = ln["t1"] - ln["t0"] - 0.05
        d = duration(wav)
        speed = max(1.0, d / slot)
        if speed > MAX_SPEED:
            warn.append(f"{n}번 줄이 {d:.1f}초인데 자리는 {slot:.1f}초 → 자막을 줄이거나 컷을 늘려 주세요: {say}")
            speed = MAX_SPEED
        inputs += ["-i", str(wav)]
        filters.append(f"[{k}:a]aresample=44100,{atempo(speed)},adelay={int(ln['t0'] * 1000)}:all=1[a{k}]")
        mix.append(f"[a{k}]"); k += 1

    # 효과음: 컷 전환마다 짧은 '휙'
    sfx_vol = float(v.get("sfx", 0.35))
    if sfx_vol > 0:
        for i, c in enumerate(cuts[1:], 1):
            at = max(0, int((c["t0"] - 0.12) * 1000))
            filters.append(
                f"anoisesrc=d=0.26:c=pink:r=44100:a=1,highpass=f=600,lowpass=f=5000,"
                f"afade=t=in:d=0.12,afade=t=out:st=0.12:d=0.14,volume={sfx_vol},adelay={at}:all=1[s{i}]")
            mix.append(f"[s{i}]")

    bgm = v.get("bgm")
    if bgm:
        bp = Path(bgm) if Path(bgm).is_absolute() else work / bgm
        inputs += ["-stream_loop", "-1", "-i", str(bp)]
        filters.append(f"[{k}:a]aresample=44100,volume={float(v.get('bgm_volume', 0.12))}[bg]")
        mix.append("[bg]")

    filters.append(f"{''.join(mix)}amix=inputs={len(mix)}:normalize=0:duration=longest,"
                   f"apad,atrim=0:{total:.3f},loudnorm=I=-14:TP=-1.5:LRA=11[aout]")
    out = work / "final.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";\n".join(filters),
                    "-map", "0:v", "-map", "[aout]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                    "-ar", "44100", "-movflags", "+faststart", str(out)], check=True)
    for w in warn:
        print("주의:", w)
    print(f"완료: {out}  (목소리 {k - 1}줄, 엔진 {engine})")


if __name__ == "__main__":
    main()
