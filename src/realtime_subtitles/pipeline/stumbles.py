"""Repeated-word cleanup: stumble repeats and filler sounds leave a line.

The rules and word lists are docs/repeated-word-cleanup.md's PRD (confirmed
by Josh, 2026-12-10). Anything unsure stays: a missed stumble costs a little
readability, a cut real word changes the meaning. Tokens are the PC test's
units -- a Chinese character, or an English word -- and the punctuation and
spaces between two copies never hide a repeat.
"""

import re

TOKEN = re.compile(r"[㐀-䶿一-鿿豈-﫿]|[A-Za-z0-9]+(?:['’][A-Za-z0-9]+)*")
CHINESE = re.compile(r"[㐀-䶿一-鿿豈-﫿]")

FILLERS = {"呃", "um", "umm", "uh", "uhh", "uhm", "er", "erm"}
# S: words nobody doubles on purpose; a doubled one loses its later copy
SMALL_WORDS = set("的了很我你他她它就在和也都这那把被给跟还但要会有让从到而") | {
    "the", "a", "an", "i", "to", "of", "and", "in", "on", "at", "for", "with", "it", "we",
    "you", "he", "she", "they", "our", "your", "their", "his", "but", "or", "if", "this",
}
# P and L: a chunk of Chinese characters only is cut only after one of these
STUMBLE_STARTERS = set("我你他她它这那就")
LINKING_WORDS = {"然后", "所以", "因为", "但是", "可是", "不过", "其实", "如果"}
# D: chunks repeated on purpose
DELIBERATE = {"好的", "对的", "是的", "没事", "没关系", "可以", "谢谢", "不用", "不是", "不行", "哈哈",
              "好吧", "来吧", "走吧", "thank you", "excuse me", "come on", "oh no"}
LONGEST_CHUNK = 4


def _key(words: list[str]) -> str:
    """A chunk as one comparable string: 好的, "thank you"."""
    return "".join(words) if all(CHINESE.fullmatch(w) for w in words) else " ".join(words)


def _is_filler(token: str) -> bool:
    return token.lower() in FILLERS and not (len(token) > 1 and token.isupper())  # "ER" is a word


def _may_cut_chunk(words: list[str]) -> bool:
    key = _key(words)
    if key in DELIBERATE:
        return False
    if all(CHINESE.fullmatch(w) for w in words):  # 讨论讨论 is deliberate; 我们我们 is not
        return words[0] in STUMBLE_STARTERS or key in LINKING_WORDS
    return True


def _starts_aabb(words: list[str], kept: list[int], i: int) -> bool:
    """的的确确: the doubled pair is followed by another doubled pair."""
    if i + 3 >= len(kept):
        return False
    a, b, c = words[kept[i]], words[kept[i + 2]], words[kept[i + 3]]
    return b == c and b != a


def _cuts(words: list[str], fillers: set[int]) -> set[int]:
    """Indices of the tokens to cut: fillers, then later copies of repeats."""
    cut = set(fillers)
    kept = [k for k in range(len(words)) if k not in cut]
    i = 0
    while i < len(kept):
        for n in range(LONGEST_CHUNK, 1, -1):
            first, later = kept[i : i + n], kept[i + n : i + 2 * n]
            chunk = [words[k] for k in first]
            if len(later) == n and chunk == [words[k] for k in later] and _may_cut_chunk(chunk):
                cut.update(later)
                del kept[i + n : i + 2 * n]
                break
        else:
            if i + 1 < len(kept) and words[kept[i]] in SMALL_WORDS and words[kept[i + 1]] == words[kept[i]] and not _starts_aabb(words, kept, i):
                cut.add(kept.pop(i + 1))
            else:
                i += 1
    return cut


def remove_stumbles(text: str) -> str:
    """The line without stumble repeats and filler sounds; "" if nothing is left.

    A cut repeat takes the punctuation before it with it (我们，我们的 ->
    我们的); a cut filler takes the punctuation after it (呃，我觉得 ->
    我觉得), or before it when it ends the line.
    """
    tokens = list(TOKEN.finditer(text))
    if not tokens:
        return text
    words = [t.group(0).lower() for t in tokens]
    fillers = {k for k, t in enumerate(tokens) if _is_filler(t.group(0))}
    cut = _cuts(words, fillers)
    if not cut:
        return text
    if len(cut) == len(tokens):
        return ""
    gone = [False] * len(text)  # character by character: what leaves the line
    last_kept = max(k for k in range(len(tokens)) if k not in cut)
    for k in cut:
        start, end = tokens[k].span()
        if k in fillers and k < last_kept:  # the gap after it goes
            end = tokens[k + 1].start()
        else:  # the gap before it goes
            start = tokens[k - 1].end() if k > 0 else start
        for c in range(start, end):
            gone[c] = True
    return "".join(ch for ch, g in zip(text, gone) if not g).strip()
