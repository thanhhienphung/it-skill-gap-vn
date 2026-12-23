"""Dictionary matching with checks for names that are easy to confuse with ordinary words.

icain_utils.gazetteer_match is kept unchanged so that the ICAIN results can be reproduced. It has two weaknesses on
the 2026 postings: its word boundary only knows ASCII letters (the "c" of the Vietnamese word "các" counts as the
language C), and it accepts skill names that are also ordinary words ("assembly line", "gross/net salary").
match() returns the same kind of entities, with these rules:

  1. Word boundaries understand Vietnamese letters.
  2. C, R and Go need the exact upper or lower case and a programming cue or another programming language nearby.
     "C" is not read from "C#" or "C++". "C#" is always accepted because the sign makes it unambiguous.
  3. Fixed phrases that are not the skill are skipped: "khoa học máy tính" (computer science), net salary, and so on.
  4. Names that are ordinary English words need another skill nearby: within 40 characters when written with a capital
     letter, or next to it in a list when written in lower case. Assembly needs a programming language nearby.
"""
import functools
import re

import icain_utils

ORDINARY_WORDS = {
    "adjust", "bedrock", "cadence", "clarity", "crowd", "devise", "exchange", "express", "functions", "glue",
    "landscape", "less", "meta", "notion", "pixel", "pod", "provider", "rails", "realm", "room", "satellite",
    "segment", "sketch", "transformers"}
ASSEMBLY = {"assembly", "asm"}
ASSEMBLY_PHRASE = re.compile(r"\s*(language|programming|code)\b", re.I)
LIST_GAP = re.compile(r"[\s,;/&|()*+\-:•·]*(?:(?:and|or|và|hoặc|hay)[\s*]*)?", re.I)


@functools.lru_cache(maxsize=None)
def _pattern(surface):
    # Names ending in a long word may be typed without a space before a Vietnamese word ("WordPressđược"), so they keep the ASCII boundary
    letter = r"\w" if len(surface.split()[-1]) < 5 else "[A-Za-z0-9_]"
    return re.compile(rf"(?<!{letter})" + re.escape(surface) + rf"(?!{letter})", re.I)


def _fixed_phrase(text, s, e, canonical, surface):
    """True when the words around the match show that it is not the skill."""
    after, before = text[e:e + 12].lower(), text[max(0, s - 12):s].lower()
    if surface == "học máy":
        return bool(re.match(r"\s*tính", after))
    if surface == "net" and canonical == ".NET":  # salary "gross/net"; ".NET" itself is another surface
        return not (before.endswith((".", "dot ", "dot-")) or (text[s:e] == "NET" and re.match(r"\s*(core|framework)", after)))
    if surface == "recommendation":
        return not re.match(r"\s*(system|engine|model|algorithm)", after)
    if surface == "rest" and re.match(r"\s+assured", after):
        return True
    if surface == "rest assured":  # the idiom "you can rest assured that"
        return not text[s:e].startswith("REST")
    if canonical == "C" and (re.match(r"\s*(#|\+)", after) or re.match(r"-?\s?(shell|level|suite)", after)
                             or re.search(r"objective[\s-]$", before)):
        return True
    return False


def match(text, gaz):
    """Return non-overlapping entities from the dictionary over `text` (same format as gazetteer_match)."""
    if not text:
        return []
    lower = text.lower()
    occupied, ents, waiting = [False] * len(text), [], []

    def take(e, s, t):
        ents.append({"start": s, "end": t, "text": text[s:t], "canonical": e["canonical"], "category": e["category"]})
        occupied[s:t] = [True] * (t - s)

    for e in gaz:
        surface = e["surface"].lower()
        if surface not in lower:
            continue
        for m in _pattern(e["surface"]).finditer(text):
            s, t = m.start(), m.end()
            if any(occupied[s:t]) or _fixed_phrase(text, s, t, e["canonical"], surface):
                continue
            if surface in ORDINARY_WORDS or surface in ASSEMBLY or surface in ("c", "r", "go"):
                waiting.append((e, surface, s, t))
            elif e["is_short"] and surface != "c#" and not icain_utils._context_ok(text, s, t):
                continue
            else:
                take(e, s, t)

    # Second pass: decide the ambiguous names with the help of the skills found in the first pass
    sure = sorted((x["start"], x["end"], x["category"]) for x in ents)
    for e, surface, s, t in waiting:
        if any(occupied[s:t]):
            continue
        written = text[s:t]
        near = [(a, b, c) for a, b, c in sure if b >= s - 40 and a <= t + 40]
        in_list = any(LIST_GAP.fullmatch(text[b:s] if b <= s else text[t:a]) for a, b, _ in near)
        language_near = any(c == "programming_language" and b >= s - 25 and a <= t + 25 for a, b, c in near)
        if surface in ("c", "r", "go"):
            ok = written in ("C", "R", "Go", "GO") and (language_near or icain_utils._context_ok(text, s, t))
        elif surface in ASSEMBLY:
            ok = language_near or bool(ASSEMBLY_PHRASE.match(text[t:t + 14]))
        else:
            ok = in_list if written.islower() else bool(near) or surface == "rails"
        if ok:
            take(e, s, t)
    ents.sort(key=lambda x: x["start"])
    return ents
