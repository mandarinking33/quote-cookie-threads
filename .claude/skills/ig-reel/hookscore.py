#!/usr/bin/env python3
"""
hookscore.py - score the first line of a Reel on the five things strong hooks
have in common, and rank a batch of them against each other.

What this is:  five local heuristics, computed on your machine from the text
alone. They measure properties that hooks which hold attention tend to share -
a length you can say in under three seconds, a concrete marker, something at stake,
the payload at the front rather than the back, and a viewer to aim it at.

What this is NOT:  a view predictor. It was tested against 74 real short-form
hooks, transcribed from the first three seconds of the top eight and bottom
eight performers on five channels. Separating a real hook from a deliberately
bad one it does well: AUC 0.83, and 9 of 10 written-to-be-bad hooks scored
below the real median. Separating a good creator's hits from that same
creator's misses it barely does at all: AUC 0.56, where 0.50 is a coin flip.

So use it for what it measured well. It catches greetings, preambles, hooks
with nothing concrete in them and hooks that take five seconds to say. It will
not tell you which of two decent hooks will travel, and nothing that reads text
can, because that is decided by your face, your edit, your audio and who
Instagram shows it to. Trust the retention graph over this script.

Each check returns 0 to 100. Higher is better.

Usage
  python3 hookscore.py hooks.txt              # one hook per line, ranked
  python3 hookscore.py --hook "I lost $18,000 on one missing contract."
  pbpaste | python3 hookscore.py -
  python3 hookscore.py hooks.txt --json
"""

import argparse
import json
import os
import re
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ko_text  # noqa: E402

WORD_RE = re.compile(r"[A-Za-z0-9$%'’-]+")
NUMBER_RE = re.compile(
    r"\$\s?\d[\d,]*(?:\.\d+)?"                       # money, whole
    r"|\b\d[\d,]*(?:\.\d+)?\s?"                      # a figure, with or
    r"(?:%|k\b|x\b|hrs?\b|hours?\b|mins?\b|minutes?\b"  # without a unit
    r"|days?\b|weeks?\b|months?\b|years?\b)?",
    re.IGNORECASE)
PROPER_RE = re.compile(r"(?<!^)\b[A-Z][a-z]{2,}\b")
HASHTAG_RE = re.compile(r"(?:^|\s)#\w+")
EMOJI_RE = re.compile(r"[\U0001F300-\U0001FAFF☀-➿]")

# Spoken hooks say their numbers out loud. "Zero dollars" and "twenty grand"
# are as concrete as "$0" and "$20,000", and counting only digits missed them.
# "one" and "first" are deliberately absent: they are filler far more often
# than they are a quantity.
SPOKEN_NUMBERS = {
    "zero", "two", "three", "four", "five", "six", "seven", "eight", "nine",
    "ten", "eleven", "twelve", "fifteen", "twenty", "thirty", "forty", "fifty",
    "sixty", "seventy", "eighty", "ninety", "hundred", "thousand", "million",
    "billion", "dozen", "half", "twice", "triple",
}
MONEY_WORDS = {
    "dollars", "dollar", "bucks", "grand", "percent", "cents",
    "millionaire", "billionaire", "revenue", "profit", "salary", "rent",
}

# Words that put something on the line. A hook with none of these is a
# statement; a hook with one is a reason to keep watching.
STAKES = {
    "stop", "never", "wrong", "mistake", "mistakes", "lost", "lose", "losing",
    "cost", "costs", "broke", "broken", "failed", "failure", "fail", "nobody",
    "no", "not", "don't", "dont", "doesn't", "didn't", "can't", "won't",
    "quit", "quitting", "fired", "deleted", "delete", "killed", "kills", "kill",
    "replaced", "replaces", "cut", "beat", "free", "paid", "charged", "hired",
    "saved", "first",
    "banned", "illegal", "worst", "hate", "hated", "wasted", "waste", "scam",
    "lie", "lied", "lying", "truth", "secret", "hidden", "stole", "stolen",
    "before", "until", "instead", "but", "except", "unless", "problem",
    "risk", "danger", "warning", "regret", "wish", "should", "shouldn't",
    "still", "already", "only", "without", "versus", "vs", "actually",
}

# Openers that spend the first second saying nothing.
WEAK_OPENERS = [
    "so", "ok", "okay", "hey", "hi", "hello", "guys", "yo", "alright",
    "welcome", "today", "basically", "honestly", "look", "listen", "um",
    "just", "let", "lets", "let's", "i wanted", "i want", "one of",
    "have you", "did you", "do you", "are you", "in this", "in today",
    "the thing", "a lot", "there is", "there are", "this is", "it is",
    "as a", "when it", "if you've", "you know",
]

# Imperatives that earn the front position.
IMPERATIVES = {
    "stop", "steal", "copy", "delete", "try", "watch", "read", "save",
    "use", "build", "make", "write", "send", "take", "start", "quit",
    "never", "always", "don't", "dont", "do", "put", "run", "check",
}

DEALBREAKERS = [
    (re.compile(r"(?i)^\s*(?:stop scrolling|don'?t scroll)"),
     "Opens with \"stop scrolling\". Asking for attention proves you have not earned it."),
    (re.compile(r"(?i)\b(?:in (?:this|today'?s) (?:video|reel)|i'?m going to show you|i'?ll show you how)\b"),
     "Video preamble. Delete it and open on the payoff."),
    (re.compile(r"(?i)^\s*(?:hey |hi |what'?s up |welcome )"),
     "Greeting. Nobody came to the feed to be greeted."),
    (HASHTAG_RE,
     "Hashtag in the hook. Hashtags belong at the bottom of the caption, if anywhere."),
    (EMOJI_RE,
     "Emoji in the hook. On-screen text at hook size has room for words or for an emoji, not both."),
]


def clamp(n):
    return max(0.0, min(100.0, n))


def words(text):
    # "$18,000" is one word when it is spoken, so it is one word here too.
    return WORD_RE.findall(re.sub(r"(?<=\d),(?=\d)", "", text))


def check_length(text):
    """A hook has to land before the thumb moves. Roughly two seconds."""
    w = words(text)
    n = len(w)
    secs = n / 2.75                      # ~165 words per minute, spoken
    chars = len(text.strip())
    if 5 <= n <= 12:
        score = 100.0
    elif n < 5:
        score = clamp(100 - (5 - n) * 20)
    else:
        score = clamp(100 - (n - 12) * 11)
    if chars > 60:                       # two lines of big on-screen text
        score -= 12
    return clamp(score), f"{n} words, {chars} chars, ~{secs:.1f}s spoken (want 5-12 words)"


def check_specificity(text):
    """One concrete thing beats three abstract ones."""
    nums = [n.strip() for n in NUMBER_RE.findall(text) if n.strip()]
    propers = set(PROPER_RE.findall(text))
    low = [w.lower().strip("'’") for w in words(text)]
    spoken = [w for w in low if w in SPOKEN_NUMBERS or w in MONEY_WORDS]
    hits = len(nums) + len(propers) + len(spoken)
    score = 15.0 if hits == 0 else clamp(45 + hits * 30)
    found = ", ".join(nums[:2] + sorted(propers)[:2] + spoken[:2])
    return score, (f"{hits} concrete marker(s)" + (f": {found}" if found else
                   " - no number, no name, nothing checkable"))


def check_stakes(text):
    """Tension, cost, negation. Something the viewer might lose."""
    w = [x.lower().strip("'’") for x in words(text)]
    hits = [x for x in w if x in STAKES]
    markers = sorted(set(hits))
    if re.search(r"\$\s?\d", text):
        markers.append("a price")
    n = len(markers)
    score = {0: 20.0, 1: 70.0}.get(n, 100.0)
    detail = f"{n} tension marker(s)" + (f": {', '.join(markers[:4])}" if markers else
                                         " - nothing is at stake in this line")
    return clamp(score), detail


def check_frontload(text):
    """The interesting word cannot be in position nine."""
    w = words(text)
    if not w:
        return 0.0, "empty"
    low = [x.lower().strip("'’") for x in w]
    opener = " ".join(low[:2])
    penalty = 0
    hit_opener = None
    for weak in WEAK_OPENERS:
        if opener.startswith(weak) or low[0] == weak:
            penalty, hit_opener = 30, weak
            break
    payload = None
    for i, token in enumerate(low):
        if (token in STAKES or token in SPOKEN_NUMBERS or token in MONEY_WORDS
                or NUMBER_RE.match(w[i]) or (i and PROPER_RE.match(w[i]))):
            payload = i
            break
    if payload is None:
        base = 30.0
        where = "no payload word anywhere in the line"
    elif payload <= 3:
        base = 100.0
        where = f"payload at word {payload + 1}"
    elif payload <= 6:
        base = 70.0
        where = f"payload at word {payload + 1}, could move forward"
    else:
        base = 40.0
        where = f"payload at word {payload + 1}, too late"
    detail = where + (f"; weak opener \"{hit_opener}\"" if hit_opener else "")
    return clamp(base - penalty), detail


def check_address(text):
    """Aimed at one viewer, or floating in the air."""
    low = text.lower()
    w = [x.lower().strip("'’") for x in words(text)]
    if re.search(r"\b(you|your|you're|youre|yourself)\b", low):
        return 100.0, "speaks to the viewer"
    if w and w[0] in IMPERATIVES:
        return 90.0, f"imperative opener (\"{w[0]}\")"
    if re.search(r"\b(i|my|me|we|our)\b", low):
        return 70.0, "first person, no viewer named"
    return 35.0, "third person, nobody in the room"


# --------------------------------------------------------------------------
# Korean hooks
#
# Same five properties, read the Korean way. Any Hangul in the line switches
# to these checks. Length is counted in spoken syllables, not words. Particles
# and verb endings stick to the word, so the word lists below are stems
# matched at the start of each chunk (어절), not whole words. Korean has no
# capital letters, so the names that count as specific are the Latin ones
# ("GPT", "Notion") plus numbers and money.
#
# The scorer was tuned on the English hooks the original author tested, not on
# a measured set of Korean hooks. Treat the Korean scores as the same rough
# filter: it catches greetings, preambles, lines with nothing concrete in
# them and lines too long to say in three seconds. It does not predict views.
# --------------------------------------------------------------------------

KO_SPS = ko_text.DEFAULT_SPS
KO_LEN_MIN, KO_LEN_MAX = 9, 22     # syllables: about 1.5 to 3.7 seconds
KO_SCREEN_CHARS = 32               # two lines of big Korean on-screen text

# Native-Korean numbers, said as their own chunk ("세 번", "두 배"). "한" is
# left out on purpose, like "one" in English: it is filler more often than
# it is a count.
KO_NUMBER_TOKENS = {
    "두", "세", "열", "스무", "두배", "세배", "열배",
}
KO_NUMBER_STEMS = (
    "다섯", "여섯", "일곱", "여덟", "아홉", "스물", "서른", "마흔", "쉰",
    "하루", "이틀", "사흘", "나흘", "일주일", "절반", "반값", "두 배",
)
# Sino-Korean figures written out: 천만 원, 삼백 명, 오십 퍼센트.
KO_FIGURE_RE = re.compile(
    r"[일이삼사오육칠팔구십]*[십백천만억조]\s?"
    r"(?:원|명|개|번|배|년|시간|분|초|일|달|개월|주|퍼센트|프로|평|건|살|권)")
KO_MONEY_STEMS = (
    "달러", "연봉", "월급", "시급", "매출", "수익", "순익", "월세", "전세",
    "보증금", "대출", "적자", "흑자", "퍼센트", "이자", "세금", "수수료", "통장",
)
KO_PRICE_RE = re.compile(r"(?:\d|[백천만억])\s?(?:원|달러|불)|\$\s?\d|\d\s?(?:%|퍼센트|프로)")
KO_PROPER_RE = re.compile(r"\b(?:[A-Z][A-Za-z0-9]+|[A-Z]{2,})\b")

# Things on the line. Matched at the start of a chunk: "날렸습니다" starts
# with "날렸", "실수를" starts with "실수".
KO_STAKES = (
    "잃", "날렸", "날린", "날려", "망했", "망한", "망하", "망쳤", "망치", "실수",
    "손해", "손실", "후회", "절대", "아무도", "그만", "멈추", "멈춰", "퇴사",
    "잘렸", "잘린", "해고", "빚", "적자", "사기", "거짓", "진실", "비밀",
    "숨겨", "숨긴", "몰랐", "몰라", "모르", "착각", "위험", "경고", "실패",
    "낭비", "버렸", "버린", "대신", "하지만", "그런데", "근데", "오직", "이미",
    "아직도", "무료", "공짜", "처음", "최악", "금지", "불법", "틀렸", "틀린",
    "잘못", "문제", "반대로", "결국", "없이", "없는", "없었", "없어", "없습",
    "없다", "포기", "탈락", "거절", "속았", "속지", "함정", "벌금", "소송",
    "놓치", "놓쳤", "줄였", "줄인", "아꼈", "아낀", "벌었", "번 돈", "이겼",
    "망가", "끝났", "끝장", "안했", "안해", "안돼", "안된", "안 돼", "못했",
    "못해", "못하", "못한", "그만둔", "그만뒀", "대부분", "아무리", "제발",
    "진짜 이유", "오히려", "망설", "늦었", "늦기",
)
KO_STAKES_NOT = ("이미지", "문제집", "처음처럼")
KO_STAKES_TOKENS = {"안", "못", "왜", "vs"}
KO_STAKES_PHRASES = ("지 마", "지마", "지 않", "지않", "지 못", "지못", "면 안")

# Openers that spend the first second saying nothing.
KO_WEAK_OPENERS = (
    "안녕", "여러분", "오늘", "그래서", "그러니까", "사실", "솔직히", "혹시",
    "일단", "우선", "다들", "이번", "그냥", "아무튼", "지금부터", "저번에",
    "음", "어", "자", "뭐", "요즘", "제가 오늘", "저는 오늘", "이 영상",
)

KO_VIEWER_STEMS = ("당신", "너는", "너도", "너의", "너를", "너한테", "너만",
                   "네가", "니가", "여러분", "님들", "분들")
KO_VIEWER_TOKENS = {"너", "분", "분은", "분이라면", "분께"}
KO_VIEWER_QUESTION = ("나요", "세요", "셨나요", "까요", "습니까", "니까", "죠")
KO_IMPERATIVE_ENDINGS = ("마세요", "하세요", "보세요", "주세요", "두세요", "세요",
                         "십시오", "하지마", "마라", "해라", "봐라", "해봐", "하자")
KO_SELF_TOKENS = {
    "저", "저는", "제가", "저도", "제", "저를", "저한테", "저의", "제게",
    "나", "나는", "내가", "나도", "내", "나를", "나한테", "내게",
    "우리", "우리는", "우리가", "우리도", "저희", "저희는", "저희가", "저희도",
}

KO_DEALBREAKERS = [
    (re.compile(r"^\s*(?:스크롤\s*(?:멈|내리지)|넘기지\s*마)"),
     "Opens with \"stop scrolling\" (스크롤 멈춰). Asking for attention proves you have not earned it."),
    (re.compile(r"(?:이번|오늘|이)\s*영상|영상에서|알려\s*드릴게|알려\s*드리겠|보여\s*드릴게|"
                r"보여\s*드리겠|소개해\s*드릴게|소개해\s*드리겠|준비했습니다|준비해\s*봤"),
     "Video preamble (\"이번 영상에서...\", \"알려드릴게요\"). Delete it and open on the payoff."),
    (re.compile(r"^\s*(?:안녕|반갑|여러분\s*안녕|하이\b|헬로)"),
     "Greeting (안녕하세요). Nobody came to the feed to be greeted."),
    (HASHTAG_RE,
     "Hashtag in the hook. Hashtags belong at the bottom of the caption, if anywhere."),
    (EMOJI_RE,
     "Emoji in the hook. On-screen text at hook size has room for words or for an emoji, not both."),
]


def _has_past_tense(token):
    """A verb in the past tense: a Hangul syllable ending in ㅆ (했, 렸, 았...).
    A Korean line with no subject and a past-tense verb is the speaker
    talking about themselves: "1,800만 원을 날렸습니다" is "I lost..."."""
    for ch in token:
        code = ord(ch) - 0xAC00
        if 0 <= code <= 11171 and code % 28 == 20:
            return True
    return False


def _ko_starts(token, stems, not_=()):
    return any(token.startswith(s) for s in stems) and not any(token.startswith(n) for n in not_)


def _ko_is_stake(token):
    return (token in KO_STAKES_TOKENS or token.lower() in STAKES
            or _ko_starts(token, KO_STAKES, KO_STAKES_NOT))


def _ko_concrete(token):
    return (bool(re.match(r"\$?\d", token)) or token in KO_NUMBER_TOKENS
            or _ko_starts(token, KO_NUMBER_STEMS + KO_MONEY_STEMS)
            or bool(KO_FIGURE_RE.match(token)) or bool(KO_PROPER_RE.fullmatch(token))
            or token.lower() in SPOKEN_NUMBERS or token.lower() in MONEY_WORDS)


def ko_check_length(text):
    syl = ko_text.syllables(text)
    lat = len(ko_text.latin_words(text))
    units = syl + lat * 2                 # an English word is about two syllables
    secs = ko_text.spoken_seconds(text, 2.75, KO_SPS)
    chars = len(text.strip())
    if KO_LEN_MIN <= units <= KO_LEN_MAX:
        score = 100.0
    elif units < KO_LEN_MIN:
        score = clamp(100 - (KO_LEN_MIN - units) * 10)
    else:
        score = clamp(100 - (units - KO_LEN_MAX) * 6)
    if chars > KO_SCREEN_CHARS:
        score -= 12
    return clamp(score), (f"{units} syllables, {chars} chars, ~{secs:.1f}s spoken "
                          f"(want {KO_LEN_MIN}-{KO_LEN_MAX} syllables)")


def ko_check_specificity(text):
    found = []
    for m in DIGITS_FIGURE_RE.finditer(text):
        found.append(m.group(0).strip())
    for t in ko_text.tokens(text):
        if re.match(r"\$?\d", t):
            continue                      # already counted as a figure above
        if _ko_concrete(t):
            found.append(t)
    for m in KO_FIGURE_RE.finditer(text):
        if not any(m.group(0).strip() in f for f in found):
            found.append(m.group(0).strip())
    for phrase in ("두 배", "세 배", "열 배", "한 달", "한 번도"):
        if phrase in text and phrase not in found:
            found.append(phrase)
    hits = len(found)
    score = 15.0 if hits == 0 else clamp(45 + hits * 30)
    return score, (f"{hits} concrete marker(s)" + (f": {', '.join(found[:4])}" if found else
                   " - no number, no name, nothing checkable"))


DIGITS_FIGURE_RE = re.compile(
    r"\$\s?\d[\d,]*(?:\.\d+)?|\d[\d,]*(?:\.\d+)?\s?(?:[천만억조]+)?\s?"
    r"(?:원|달러|명|개|번|배|년|시간|분|초|일|달|개월|주|퍼센트|프로|%|평|건|살|권|k|x)?")


def ko_check_stakes(text):
    markers = []
    for t in ko_text.tokens(text):
        if _ko_is_stake(t):
            markers.append(t)
    for p in KO_STAKES_PHRASES:
        if p in text:
            markers.append(p.strip())
    if KO_PRICE_RE.search(text):
        markers.append("a price")
    markers = list(dict.fromkeys(markers))
    n = len(markers)
    score = {0: 20.0, 1: 70.0}.get(n, 100.0)
    return clamp(score), (f"{n} tension marker(s)" + (f": {', '.join(markers[:4])}" if markers
                          else " - nothing is at stake in this line"))


def ko_check_frontload(text):
    toks = ko_text.tokens(text)
    if not toks:
        return 0.0, "empty"
    opener = " ".join(toks[:2])
    penalty, hit_opener = 0, None
    for weak in KO_WEAK_OPENERS:
        if (" " in weak and opener.startswith(weak)) or toks[0] == weak or (
                len(weak) >= 2 and toks[0].startswith(weak)):
            penalty, hit_opener = 30, weak
            break
    payload = None
    for i, t in enumerate(toks):
        if _ko_is_stake(t) or _ko_concrete(t):
            payload = i
            break
    # Korean chunks carry more than an English word, so the windows are
    # tighter: chunk 3 in Korean is about word 5 in English.
    if payload is None:
        base, where = 30.0, "no payload word anywhere in the line"
    elif payload <= 2:
        base, where = 100.0, f"payload at chunk {payload + 1}"
    elif payload <= 4:
        base, where = 70.0, f"payload at chunk {payload + 1}, could move forward"
    else:
        base, where = 40.0, f"payload at chunk {payload + 1}, too late"
    return clamp(base - penalty), where + (f"; weak opener \"{hit_opener}\"" if hit_opener else "")


def ko_check_address(text):
    toks = ko_text.tokens(text)
    stripped = text.strip().rstrip(".!… ")
    for t in toks:
        if t in KO_VIEWER_TOKENS or _ko_starts(t, KO_VIEWER_STEMS) or (
                len(t) > 2 and t.endswith("라면") and not t.startswith("라면")):
            return 100.0, f"speaks to the viewer (\"{t}\")"
    if stripped.endswith("?") and toks and toks[-1].endswith(KO_VIEWER_QUESTION):
        return 100.0, "asks the viewer a question"
    if toks and any(t.endswith(KO_IMPERATIVE_ENDINGS) for t in toks):
        return 90.0, "imperative (\"~하세요\", \"~하지 마세요\")"
    if toks and toks[0].lower() in IMPERATIVES:
        return 90.0, f"imperative opener (\"{toks[0]}\")"
    if any(t in KO_SELF_TOKENS for t in toks):
        return 70.0, "first person, no viewer named"
    if any(_has_past_tense(t) for t in toks):
        return 70.0, "first person implied (past tense, no subject), no viewer named"
    return 35.0, "third person, nobody in the room"


CHECKS = ["LENGTH", "SPECIFICITY", "STAKES", "FRONTLOAD", "ADDRESS"]


def run(text):
    if ko_text.has_hangul(text):
        results = {
            "LENGTH": ko_check_length(text),
            "SPECIFICITY": ko_check_specificity(text),
            "STAKES": ko_check_stakes(text),
            "FRONTLOAD": ko_check_frontload(text),
            "ADDRESS": ko_check_address(text),
        }
        flags = [msg for pattern, msg in KO_DEALBREAKERS if pattern.search(text)]
    else:
        results = {
            "LENGTH": check_length(text),
            "SPECIFICITY": check_specificity(text),
            "STAKES": check_stakes(text),
            "FRONTLOAD": check_frontload(text),
            "ADDRESS": check_address(text),
        }
        flags = [msg for pattern, msg in DEALBREAKERS if pattern.search(text)]
    scores = [results[c][0] for c in CHECKS]
    # The weakest property caps the hook, same logic as detect.py: one bad
    # property is enough for the thumb to keep moving.
    overall = statistics.mean(scores) * 0.6 + min(scores) * 0.4 - len(flags) * 15
    overall = clamp(overall)
    verdict = "STRONG" if overall >= 70 and min(scores) >= 55 and not flags else (
        "OK" if overall >= 50 else "WEAK")
    return results, overall, verdict, flags


def bar(score, width=24):
    filled = round(score / 100 * width)
    return "#" * filled + "." * (width - filled)


def render_one(text, results, overall, verdict, flags, out=sys.stdout):
    print("\nHOOK SCORE", file=out)
    print("=" * 62, file=out)
    print(f"  \"{text.strip()}\"\n", file=out)
    for name in CHECKS:
        score, detail = results[name]
        print(f"  {name:<13} {bar(score)} {score:5.1f}", file=out)
        print(f"  {'':<13} {detail}", file=out)
    print("-" * 62, file=out)
    print(f"  {'HOOK SCORE':<13} {bar(overall)} {overall:5.1f}   {verdict}", file=out)
    for f in flags:
        print(f"\n  DEALBREAKER  {f}", file=out)
    if verdict != "STRONG":
        weakest = min(CHECKS, key=lambda c: results[c][0])
        print(f"\n  Weakest property: {weakest}. Fix that one and re-run.", file=out)
    print("", file=out)


def render_table(rows, out=sys.stdout):
    print("\nHOOK RANKING\n" + "=" * 78, file=out)
    for i, r in enumerate(rows, 1):
        mark = "->" if i == 1 else "  "
        hook = r["hook"] if len(r["hook"]) <= 62 else r["hook"][:59] + "..."
        print(f"{mark} {r['score']:5.1f} {r['verdict']:<7} {hook}", file=out)
        print(f"        weakest: {r['weakest']} ({r['checks'][r['weakest']]['score']:.0f})", file=out)
        for f in r["flags"]:
            print(f"        dealbreaker: {f}", file=out)
    print("\nShoot the top one. If the top one is under 50, none of these are the hook.\n",
          file=out)


def main():
    ap = argparse.ArgumentParser(description="Score a Reel hook on five properties.")
    ap.add_argument("input", nargs="?", default="-", help="file with one hook per line, or -")
    ap.add_argument("--hook", help="score a single hook given on the command line")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    if args.hook:
        lines = [args.hook]
    else:
        raw = sys.stdin.read() if args.input == "-" else open(args.input, encoding="utf-8").read()
        lines = [l.strip() for l in raw.splitlines() if l.strip()]
    if not lines:
        print("nothing to score", file=sys.stderr)
        sys.exit(2)

    payload = []
    for line in lines:
        results, overall, verdict, flags = run(line)
        payload.append({
            "hook": line,
            "checks": {k: {"score": round(v[0], 1), "detail": v[1]} for k, v in results.items()},
            "weakest": min(CHECKS, key=lambda c: results[c][0]),
            "flags": flags,
            "score": round(overall, 1),
            "verdict": verdict,
        })

    if args.json:
        print(json.dumps(payload if len(payload) > 1 else payload[0], indent=2, ensure_ascii=False))
        return

    if len(payload) == 1:
        results, overall, verdict, flags = run(lines[0])
        render_one(lines[0], results, overall, verdict, flags)
    else:
        render_table(sorted(payload, key=lambda r: -r["score"]))

    sys.exit(0 if max(p["score"] for p in payload) >= 70 else 1)


if __name__ == "__main__":
    main()
