"""
ko_text.py - Korean text helpers shared by hookscore.py and beats.py.

Korean does not split into English-style words. Particles and verb endings stick
to the word ("계약서에도", "날렸습니다"), there are no capital letters to spot
names with, and the speaking rate is counted in syllables, not words. These
helpers give the two scripts what they need to read a Korean line:

  has_hangul(text)        is there any Korean in it
  tokens(text)            space-separated chunks (어절), punctuation stripped
  syllables(text)         spoken syllables: Hangul, plus numbers as said aloud
  spoken_seconds(...)     how long the line takes to say
  stem(token)             the chunk with common particles taken off

The syllable rate is an estimate, like the words-per-minute rate. Korean
creators on short video talk at about 6 syllables a second; set your own with
--sps once you have timed yourself.
"""

import re

HANGUL_RE = re.compile(r"[가-힣]")
LATIN_WORD_RE = re.compile(r"[A-Za-z][A-Za-z'’-]*")
DIGITS_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")
MINUS_RE = re.compile(r"(?:^|(?<=[\s(]))[-−]\d")
PUNCT = " \t\"'“”‘’`.,!?;:()[]{}<>「」『』《》〈〉…·~-—–/\\|*"

DEFAULT_SPS = 6.0        # Korean syllables per second, spoken on a Reel

# Particles and copula endings that ride on the end of a noun. Longest first,
# so "에서는" is taken off whole rather than leaving "에서".
PARTICLES = sorted([
    "이라면", "라면", "에서는", "에서도", "에게서", "한테서", "으로는", "으로도",
    "이에요", "예요", "입니다", "이었어요", "였어요", "이었다", "였다", "이다",
    "에서", "에게", "한테", "으로", "까지", "부터", "보다", "처럼", "만큼", "이나",
    "이랑", "에는", "에도", "로는", "로도", "와는", "과는", "께서", "마다",
    "은", "는", "이", "가", "을", "를", "에", "의", "도", "만", "로", "와", "과",
    "랑", "나", "께",
], key=len, reverse=True)


def has_hangul(text):
    return bool(HANGUL_RE.search(text))


def tokens(text):
    """Space-separated chunks with punctuation stripped. "$18,000" stays whole."""
    out = []
    for raw in text.split():
        t = raw.strip(PUNCT)
        if t:
            out.append(t)
    return out


def stem(token):
    """Take one particle off the end of a Korean chunk, if one is there."""
    for p in PARTICLES:
        if token.endswith(p) and len(token) - len(p) >= 1 and HANGUL_RE.match(token[-len(p)]):
            return token[: -len(p)]
    return token


def number_syllables(digits):
    """Roughly how many syllables a figure takes to say in Korean.
    1,800 -> 천팔백 (3), 18,000 -> 만팔천 (3), 30 -> 삼십 (2),
    65.6 -> 육십오 점 육 (5): each decimal digit is read out, plus "점"."""
    whole, _, frac = digits.replace(",", "").partition(".")
    nonzero = sum(1 for c in whole if c != "0")
    n = max(1, round(nonzero * 1.6))
    if frac:
        n += 1 + len(frac)
    return n


def syllables(text):
    """Spoken syllables in a Korean line. Latin words are not counted here."""
    n = len(HANGUL_RE.findall(text))
    for m in DIGITS_RE.findall(text):
        n += number_syllables(m)
    n += 4 * len(MINUS_RE.findall(text))          # "-65%" is read 마이너스
    n += 3 * len(re.findall(r"\d\s?%", text))     # "%" is read 퍼센트
    return n


def latin_words(text):
    return LATIN_WORD_RE.findall(text)


def spoken_seconds(text, wps, sps=DEFAULT_SPS):
    """Seconds to say a Korean (or mixed) line: syllables at sps, any English
    words in it at the English words-per-second rate."""
    return syllables(text) / sps + len(latin_words(text)) / wps
