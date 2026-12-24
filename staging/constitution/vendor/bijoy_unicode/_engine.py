"""Bijoy (SutonnyMJ ANSI) <-> Unicode Bangla: a pure Python port of the
KovaPDF website engine (frontend/lib/bangla/bijoy.ts).

The data tables live in _tables.py, which is GENERATED from the TypeScript
engine. This file is the logic, ported rule for rule; the shared test vectors
(test/vectors.json, made by running the website engine) check that both give
the same output. Read the SPEC comment at the top of src/engine/bijoy.ts for
the rules.

The TypeScript engine works on UTF-16 code units. To give exactly the same
results for text outside the Basic Multilingual Plane (emoji), this port
converts the input to a string of UTF-16 code units first (surrogates as
separate characters) and joins them back at the end.
"""

from __future__ import annotations

import base64
import math
import re
from typing import Dict, List, Optional, Set

from . import _tables as T

# --------------------------------------------------------------------------
# UTF-16 helpers
# --------------------------------------------------------------------------

_ASTRAL = re.compile("[\U00010000-\U0010FFFF]")
_SURR = re.compile("[\ud800-\udfff]")


def _units(s: str) -> str:
    """str -> str of UTF-16 code units (an astral character becomes two surrogates)."""
    if not _ASTRAL.search(s):
        return s
    out = []
    for ch in s:
        o = ord(ch)
        if o >= 0x10000:
            o -= 0x10000
            out.append(chr(0xD800 + (o >> 10)))
            out.append(chr(0xDC00 + (o & 0x3FF)))
        else:
            out.append(ch)
    return "".join(out)


def _text(u: str) -> str:
    """str of UTF-16 code units -> normal str (surrogate pairs joined, lone ones kept)."""
    if not _SURR.search(u):
        return u
    return u.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "surrogatepass")


# JavaScript's \s, for the regular expressions that use it
_JS_WS = "\t\n\u000b\u000c\r    -     　﻿"

# --------------------------------------------------------------------------
# Character classes
# --------------------------------------------------------------------------


def _is_bangla_char(c: int) -> bool:
    return 0x0980 <= c <= 0x09FF


def _is_space_code(c: int) -> bool:
    return (
        c == 32 or c == 9 or c == 10 or c == 13 or c == 11 or c == 12 or c == 0xA0
        or c == 0x2028 or c == 0x2029 or c == 0x3000 or 0x2000 <= c <= 0x200A
    )


def _is_digit_code(c: int) -> bool:
    return 48 <= c <= 57


C_HAS = 0x09CD
C_NUKTA = 0x09BC
C_ZWJ = 0x200D
C_ZWNJ = 0x200C
C_RA = 0x09B0
C_E = 0x09C7
C_AA = 0x09BE
C_AU = 0x09D7
C_CHANDRA = 0x0981
C_U = 0x09C1
C_UU = 0x09C2
C_RI = 0x09C3
C_REF = 0xE000


def _cons_code(c: int) -> bool:
    if 0x0995 <= c <= 0x09B9:
        return c != 0x09A9 and c != 0x09B1 and (c < 0x09B3 or c > 0x09B5)
    return c == 0x09DC or c == 0x09DD or c == 0x09DF


def _pre_kar_code(c: int) -> bool:
    return c == 0x09BF or c == C_E or c == 0x09C8


def _post_kar_code(c: int) -> bool:
    return c == C_AA or 0x09C0 <= c <= 0x09C4 or c == C_AU or c == 0x09CB or c == 0x09CC


def _vowel_letter_code(c: int) -> bool:
    return 0x0985 <= c <= 0x0994 and c not in (0x098D, 0x098E, 0x0991, 0x0992)


def _bangla_letterish(c: int) -> bool:
    return 0x0980 <= c <= 0x09FF and (c < 0x09E6 or c > 0x09EF)


# --------------------------------------------------------------------------
# Bijoy -> Unicode tables
# --------------------------------------------------------------------------

TAB_SIZE = 0x2300
_B2U_TAB: Dict[int, List[int]] = {}
_FLAGS = [0] * TAB_SIZE
F_SECOND = 1
F_FIRST = 2
F_DIGITSYM = 4
F_STANDALONE = 8
F_LETTERSTART = 16
F_CONSSTART = 32
F_CTX = 64

for _k, _v in T.BIJOY_TO_UNICODE.items():
    _c = ord(_k[0]) if _k else 0
    if len(_k) != 1 or _c >= TAB_SIZE:
        continue
    _vals = [ord(ch) for ch in _v]
    _B2U_TAB[_c] = _vals
    if _cons_code(_vals[0]):
        _FLAGS[_c] |= F_LETTERSTART | F_CONSSTART
    elif _vals[0] == C_HAS:
        _FLAGS[_c] |= F_LETTERSTART


def _set_flag(chars: str, f: int) -> None:
    for ch in chars:
        _FLAGS[ord(ch)] |= f


_set_flag("ÍæøÐ", F_LETTERSTART | F_CONSSTART)  # Í æ ø Ð
_set_flag("—@−", F_LETTERSTART)  # — @ −
_set_flag("¨ªÖ«^Ÿ¡¦¢£¥§¬­œèú‹Œ¿−", F_SECOND)
_set_flag("¤®¯š›˜™•”", F_FIRST)
_set_flag("×±°µ¹²³¼½¾", F_DIGITSYM)
_set_flag("·°±×÷¹²³¼½¾»§", F_STANDALONE)
_set_flag("©Í@æøÐ“–‚ƒ~„…‘’—”&÷¶t", F_CTX)


def _fold_input_char(c: int) -> Optional[str]:
    if 0x80 <= c <= 0x9F:
        m = T.CP1252_C1[c - 0x80]
        return m if m else None
    if 0xF020 <= c <= 0xF0FF:
        b = c - 0xF000
        if 0x80 <= b <= 0x9F:
            m = T.CP1252_C1[b - 0x80]
            return m if m else None
        return chr(b)
    if c == 0x03BC:
        return "µ"
    return None


def _fold_input(src: str) -> str:
    out: Optional[List[str]] = None
    for i, ch in enumerate(src):
        c = ord(ch)
        if c < 0x80 or (0x9F < c < 0x3BC):
            continue
        f = _fold_input_char(c)
        if f is not None:
            if out is None:
                out = list(src)
            out[i] = f
    return src if out is None else "".join(out)


CU_TA = 0x09A4
CU_THA = 0x09A5
CU_MA = 0x09AE
CU_NA = 0x09A8
CU_LA = 0x09B2
CU_SA = 0x09B8
CU_NNA = 0x09A3
CU_DDA = 0x09A1
CU_CA = 0x099A
CU_YA = 0x09AF


def _map_bijoy(s: str, keep: Optional[bytearray], unknown: Optional[Dict[str, None]], visarga_colon: bool):
    """Stage 2: codes -> atoms (visual order). Returns (atoms, opaque flags)."""
    n = len(s)
    A: List[int] = []
    O: List[int] = []
    last = 0

    def push(c: int) -> None:
        nonlocal last
        if c == C_HAS and last == C_HAS:
            return
        A.append(c)
        O.append(0)
        last = c

    def push_arr(arr: List[int]) -> None:
        for x in arr:
            push(x)

    def opaque(c: int) -> None:
        nonlocal last
        A.append(c)
        O.append(1)
        last = 0

    def last_is_cons() -> bool:
        return _cons_code(last) or last == C_NUKTA

    def last_is_cons_or_has() -> bool:
        return last_is_cons() or last == C_HAS

    def last_is_bangla() -> bool:
        return _bangla_letterish(last)

    def kept(i: int) -> bool:
        return keep is not None and i < n and keep[i] == 1

    def space_at(i: int) -> bool:
        return i < 0 or i >= n or _is_space_code(ord(s[i]))

    i = 0
    while i < n:
        if keep is not None and keep[i] == 1:
            opaque(ord(s[i]))
            i += 1
            continue
        c = ord(s[i])
        nx = ord(s[i + 1]) if i + 1 < n and not kept(i + 1) else -1

        # sequences
        if c == 0x41 and nx == 0x76:  # Av
            push(0x0986)
            i += 2
            continue
        if c == 0x69 and nx == 0xA8:  # i¨ = র‍্য
            push(C_RA)
            A.append(C_ZWJ)
            O.append(0)
            last = C_ZWJ
            push(C_HAS)
            push(CU_YA)
            i += 2
            continue

        fl = _FLAGS[c] if c < TAB_SIZE else 0
        if fl == 0 or fl == F_LETTERSTART or fl == (F_LETTERSTART | F_CONSSTART):
            v0 = _B2U_TAB.get(c) if c < TAB_SIZE else None
            if v0 is not None:
                if len(v0) == 1:
                    cc = v0[0]
                    if not (cc == C_HAS and last == C_HAS):
                        A.append(cc)
                        O.append(0)
                        last = cc
                else:
                    push_arr(v0)
                i += 1
                continue
        if fl & F_STANDALONE:
            after = space_at(i + 1) or kept(i + 1) or (nx >= 0 and chr(nx) in ",.;:!?)]")
            if (space_at(i - 1) or kept(i - 1)) and after:
                opaque(c)
                i += 1
                continue

        # contextual codes
        if fl & F_CTX:
            handled = True
            if c == 0xA9:  # © ref
                if last_is_cons() or _post_kar_code(last):
                    A.append(C_REF)
                    O.append(0)
                else:
                    opaque(c)
            elif c == 0xCD:  # Í
                if last == C_HAS:
                    push(CU_TA)
                elif last_is_bangla():
                    push_arr([CU_TA, C_HAS, CU_MA])
                else:
                    opaque(c)
            elif c == 0x40:  # @
                if last == C_HAS:
                    push(CU_TA)
                else:
                    opaque(c)
            elif c == 0xE6:  # æ
                if last == C_RA:
                    push(C_U)
                elif last_is_bangla():
                    push_arr([CU_MA, C_HAS, CU_NA])
                else:
                    opaque(c)
            elif c == 0xF8:  # ø
                if last_is_cons_or_has():
                    push_arr([C_HAS, CU_LA])
                else:
                    push_arr([CU_SA, C_HAS, CU_NA])
            elif c == 0xD0:  # Ð
                if last_is_bangla():
                    push_arr([CU_NNA, C_HAS, CU_DDA])
                else:
                    opaque(0x2013)
            elif c == 0x201C or c == 0x2013:  # “ –
                if last_is_cons():
                    push(C_U)
                else:
                    opaque(c)
            elif c == 0x201A or c == 0x192 or c == 0x7E:  # ‚ ƒ ~
                if last_is_cons():
                    push(C_UU)
                else:
                    opaque(c)
            elif c == 0x201E or c == 0x2026:  # „ …
                if last_is_cons():
                    push(C_RI)
                else:
                    opaque(c)
            elif c == 0x2018:  # ‘ ্তু
                if last == C_HAS:
                    push(CU_TA)
                    push(C_U)
                else:
                    opaque(c)
            elif c == 0x2019:  # ’ ্থ
                if last == C_HAS:
                    push(CU_THA)
                else:
                    opaque(c)
            elif c == 0x2014:  # — ্ত
                if last == C_HAS:
                    push(CU_TA)
                else:
                    opaque(c)
            elif c == 0x201D:  # ” চ্
                if nx in (0x50, 0x51, 0x54):
                    push(CU_CA)
                    push(C_HAS)
                else:
                    opaque(c)
            elif c == 0x26:  # & hasanta
                if last_is_cons():
                    push(C_HAS)
                    if 0 <= nx < TAB_SIZE and _FLAGS[nx] & F_CONSSTART:
                        A.append(C_ZWNJ)
                        O.append(0)
                        last = C_ZWNJ
                else:
                    opaque(c)
            elif c == 0xF7:  # ÷
                a = i - 1
                while a >= 0 and ord(s[a]) == 32:
                    a -= 1
                b = i + 1
                while b < n and ord(s[b]) == 32:
                    b += 1
                if a >= 0 and b < n and _is_digit_code(ord(s[a])) and _is_digit_code(ord(s[b])):
                    opaque(c)
                else:
                    push_arr(_B2U_TAB[c])
            elif c == 0xB6:  # ¶
                if space_at(i - 1) and space_at(i + 1):
                    opaque(c)
                else:
                    push_arr(_B2U_TAB[c])
            elif c == 0x74:  # t
                if visarga_colon and space_at(i - 1) and space_at(i + 1):
                    opaque(0x3A)
                else:
                    handled = False
            else:
                handled = False
            if handled:
                i += 1
                continue

        if fl & F_DIGITSYM:
            a = i - 1
            if c == 0xD7:
                while a >= 0 and ord(s[a]) == 32:
                    a -= 1
            if a >= 0 and _is_digit_code(ord(s[a])) and not kept(a):
                opaque(c)
                i += 1
                continue
            if c == 0xD7 and not last_is_bangla():
                opaque(c)
                i += 1
                continue
        if fl & F_SECOND:
            ok = (
                last_is_cons_or_has()
                or last == C_ZWJ
                or (c == 0xA8 and (_vowel_letter_code(last) or last == C_U or last == C_UU or last == C_RI))
            )
            if not ok:
                opaque(c)
                i += 1
                continue
            if c == 0x2212:
                push_arr([C_HAS, CU_LA])
                i += 1
                continue
        elif fl & F_FIRST:
            nf = _FLAGS[nx] if 0 <= nx < TAB_SIZE else 0
            ok = (nf & F_CONSSTART) != 0 if c == 0x2022 else (nf & F_LETTERSTART) != 0
            if not ok:
                opaque(c)
                i += 1
                continue

        v = _B2U_TAB.get(c) if c < TAB_SIZE else None
        if v is not None:
            push_arr(v)
            i += 1
            continue

        # not a Bijoy code: copy verbatim
        if 0xD800 <= c <= 0xDBFF and i + 1 < n:
            lo = ord(s[i + 1])
            if 0xDC00 <= lo <= 0xDFFF:
                opaque(c)
                opaque(lo)
                if unknown is not None:
                    unknown[s[i : i + 2]] = None
                i += 2
                continue
        opaque(c)
        if unknown is not None and c > 0x7E and not _is_space_code(c) and not _is_bangla_char(c) and c != C_ZWJ and c != C_ZWNJ:
            unknown[s[i]] = None
        i += 1
    return A, O


def _reorder(A: List[int], F: List[int], nfc: bool) -> str:
    """Stage 3: visual order -> logical order."""
    n = len(A)
    O: List[int] = []
    last_cluster_start = -1

    def put(c: int) -> None:
        if nfc and c in (0x09DC, 0x09DD, 0x09DF):
            O.append(0x09A1 if c == 0x09DC else 0x09A2 if c == 0x09DD else 0x09AF)
            O.append(C_NUKTA)
        else:
            O.append(c)

    def insert_ref(pos: int) -> None:
        O[pos:pos] = [C_RA, C_HAS]

    def live(j: int) -> bool:
        return j < n and F[j] == 0

    def is_cons_at(j: int) -> bool:
        return live(j) and _cons_code(A[j])

    def emit_cluster(j: int) -> int:
        put(A[j])
        j += 1
        while True:
            if not live(j):
                break
            a = A[j]
            if a == C_NUKTA:
                put(a)
                j += 1
                continue
            if a == C_HAS:
                if is_cons_at(j + 1):
                    put(a)
                    put(A[j + 1])
                    j += 2
                    continue
                if live(j + 1) and A[j + 1] == C_ZWNJ and is_cons_at(j + 2):
                    put(a)
                    put(C_ZWNJ)
                    put(A[j + 2])
                    j += 3
                    continue
                break
            if a == C_ZWJ and live(j + 1) and A[j + 1] == C_HAS and is_cons_at(j + 2):
                put(a)
                put(C_HAS)
                put(A[j + 2])
                j += 3
                continue
            break
        return j

    i = 0
    while i < n:
        a = A[i]
        if F[i] == 1:
            put(a)
            last_cluster_start = -1
            i += 1
            continue
        if a == C_REF:
            if last_cluster_start >= 0:
                insert_ref(last_cluster_start)
                last_cluster_start = -1
            else:
                put(C_RA)
                put(C_HAS)
            i += 1
            continue
        if _pre_kar_code(a):
            j = i + 1
            chandra = False
            while live(j) and A[j] == C_CHANDRA:
                chandra = True
                j += 1
            if not is_cons_at(j):
                put(a)
                if chandra:
                    put(C_CHANDRA)
                last_cluster_start = -1
                i = j
                continue
            start = len(O)
            j = emit_cluster(j)
            has_ref = False
            while live(j) and (A[j] == C_REF or A[j] == C_CHANDRA):
                if A[j] == C_REF:
                    has_ref = True
                else:
                    chandra = True
                j += 1
            kar = a
            if has_ref:
                while live(j) and A[j] == C_HAS and is_cons_at(j + 1):
                    put(C_HAS)
                    put(A[j + 1])
                    j += 2
            if a == C_E and live(j) and A[j] == C_AA:
                kar = 0x09CB
                j += 1
            elif a == C_E and live(j) and A[j] == C_AU:
                kar = 0x09CC
                j += 1
            put(kar)
            if live(j) and A[j] == C_CHANDRA:
                chandra = True
                j += 1
            if chandra:
                put(C_CHANDRA)
            if has_ref:
                insert_ref(start)
            last_cluster_start = -1 if has_ref else start
            i = j
            continue
        if _cons_code(a):
            start = len(O)
            i = emit_cluster(i)
            last_cluster_start = start
            continue
        if a == C_CHANDRA and live(i + 1) and _post_kar_code(A[i + 1]):
            put(A[i + 1])
            put(C_CHANDRA)
            i += 2
            continue
        if (a == C_U or a == C_UU or a == C_RI) and last_cluster_start >= 0 and live(i + 1) and A[i + 1] == C_HAS and is_cons_at(i + 2):
            j = i + 1
            while live(j) and A[j] == C_HAS and is_cons_at(j + 1):
                put(C_HAS)
                put(A[j + 1])
                j += 2
            put(a)
            i = j
            continue
        put(a)
        if not (_post_kar_code(a) or a == 0x0982 or a == 0x0983 or a == C_CHANDRA or a == C_HAS or a == C_ZWNJ):
            last_cluster_start = -1
        i += 1
    return "".join(map(chr, O))


def _decode_bijoy(src: str, keep: Optional[bytearray], unknown: Optional[Dict[str, None]], nukta: str, visarga_colon: bool) -> str:
    if not src:
        return ""
    s = _fold_input(src)
    A, F = _map_bijoy(s, keep, unknown, visarga_colon)
    return _reorder(A, F, nukta != "precomposed")


# --------------------------------------------------------------------------
# English word data (englishWords.ts)
# --------------------------------------------------------------------------

_EN_SET: Set[str] = set(w for w in T.EN_WORDS.split(" ") if w)
_ACRONYM_SET: Set[str] = set(T.ACRONYMS_LIST.split(" "))
_BANGLA_FIRST: Set[str] = set(T.BANGLA_FIRST_LIST.split(" "))
_POSS_RE = re.compile("['’]s\\Z")


def _is_bangla_first(token: str) -> bool:
    return token in _BANGLA_FIRST


def _is_known_acronym(s: str) -> bool:
    return s in _ACRONYM_SET or s.upper() in _ACRONYM_SET


def _is_english_word_form(lower: str) -> bool:
    st = _EN_SET
    w = _POSS_RE.sub("", lower, count=1).replace("'", "").replace("’", "")
    if len(w) < 2:
        return w == "a" or w == "i"
    if w in st:
        return True
    if w.find("-") > 0:
        return all(len(p) > 0 and (p in st or _is_english_word_form(p)) for p in w.split("-"))

    def try_base(b: str) -> bool:
        return len(b) >= 2 and (b in st or (b + "e") in st)

    def undouble(b: str) -> str:
        return b[:-1] if len(b) >= 3 and b[-1] == b[-2] else b

    if w.endswith("ies") and try_base(w[:-3] + "y"):
        return True
    if w.endswith("ied") and try_base(w[:-3] + "y"):
        return True
    if w.endswith("es") and try_base(w[:-2]):
        return True
    if w.endswith("s") and not w.endswith("ss") and w[:-1] in st:
        return True
    if w.endswith("ed"):
        b = w[:-2]
        if try_base(b) or undouble(b) in st:
            return True
    if w.endswith("ing"):
        b = w[:-3]
        if try_base(b) or undouble(b) in st:
            return True
    if w.endswith("ers") or w.endswith("er"):
        b = w[:-3] if w.endswith("ers") else w[:-2]
        if try_base(b) or undouble(b) in st:
            return True
    if w.endswith("est"):
        b = w[:-3]
        if try_base(b) or undouble(b) in st:
            return True
    if w.endswith("ily") and (w[:-3] + "y") in st:
        return True
    if w.endswith("ly") and try_base(w[:-2]):
        return True
    if w.endswith("ment") and try_base(w[:-4]):
        return True
    if w.endswith("ness") and try_base(w[:-4]):
        return True
    return False


_PAIRS = base64.b64decode(T.BN_PAIRS_B64)
_ALPHA_INDEX: Dict[str, int] = {}
for _i, _ch in enumerate(T.BN_ALPHABET):
    _ALPHA_INDEX[_ch] = _i


def _bangla_word_plausible(uni: str) -> bool:
    N = len(T.BN_ALPHABET)
    idx = _ALPHA_INDEX
    pairs = _PAIRS

    def has(bit: int) -> bool:
        return (pairs[bit >> 3] & (1 << (bit & 7))) != 0

    prev = 0
    any_ = False
    for ch in uni:
        k = idx.get(ch)
        if k is None or k < 2:
            if any_ and not has(prev * N + 1):
                return False
            prev = 0
            any_ = False
            continue
        if not has(prev * N + k):
            return False
        prev = k
        any_ = True
    if any_ and not has(prev * N + 1):
        return False
    return True


# --------------------------------------------------------------------------
# keepEnglish
# --------------------------------------------------------------------------

LEAD_PUNCT = "([{<\"'ÒÔ“‘«"
TRAIL_PUNCT = ")]}>\"'.,;:!?ÓÕ”’|»"
_RX = re.IGNORECASE | re.ASCII
URL_RE = re.compile("(?:https?://|ftp://|www\\.)[^" + _JS_WS + "]+", _RX)
EMAIL_RE = re.compile("[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\\.[A-Za-z0-9-]+)*\\.[A-Za-z]{2,}")
FILE_RE = re.compile(
    "[A-Za-z0-9][A-Za-z0-9_\\-.]*\\.(?:pdf|docx?|xlsx?|pptx?|txt|csv|rtf|odt|ods|odp|jpe?g|png|gif|bmp|webp|tiff?|svg|heic|zip|rar|7z|html?|css|js|ts|json|xml|md|mp[34]|wav|avi|mkv|mov|exe|apk|msi|epub|psd|ai|eps)",
    _RX,
)
NUMBER_RE = re.compile("[0-9]+(?:[.,:/-][0-9]+)*%?")
ORDINAL_RE = re.compile("[0-9]+(?:st|nd|rd|th)", _RX)
ALNUM_CODE_RE = re.compile("[A-Z]{1,6}-?[0-9]{1,6}")
WORD_RE = re.compile("[A-Za-z](?:[A-Za-z'’-]*[A-Za-z])?")
WHOLE_TRAIL = "|.,;:!?)]}\"'ÓÕ”’"
BIJOY_ASCII_SPECIALS = "`_|&^~$\\"
_ADDR_CHARS = re.compile("[.@:/]")
_SIZE_UNIT = re.compile("GB|KB|MB|gb|kb|mb")


def _has_non_ascii(s: str) -> bool:
    return any(ord(ch) > 0x7E for ch in s)


def _bijoy_token_plausible(core: str) -> bool:
    uni = _decode_bijoy(core, None, None, "precomposed", False)
    return _bangla_word_plausible(uni)


def _classify_token(core: str, whole: str) -> str:
    if len(whole) <= 512 and _ADDR_CHARS.search(whole):
        if URL_RE.fullmatch(whole) or EMAIL_RE.fullmatch(whole) or FILE_RE.fullmatch(whole):
            return "E"
        if URL_RE.fullmatch(core) or EMAIL_RE.fullmatch(core) or FILE_RE.fullmatch(core):
            return "E"
    if len(core) > 64 or _has_non_ascii(core):
        return "B"
    c0 = ord(core[0])
    if 48 <= c0 <= 57:
        if NUMBER_RE.fullmatch(core):
            return "N"
        if ORDINAL_RE.fullmatch(core):
            return "E"
    for ch in core:
        if ch in BIJOY_ASCII_SPECIALS:
            return "B"
    if ALNUM_CODE_RE.fullmatch(core):
        return "E" if _is_known_acronym(re.sub("[-0-9]", "", core)) or not _bijoy_token_plausible(core) else "e"
    if not WORD_RE.fullmatch(core):
        return "B"
    letters = re.sub("['’-]", "", core)
    if len(letters) == 1:
        if letters == "a" or letters == "A":
            return "a"
        if letters == "I":
            return "I"
        return "B"
    if _is_bangla_first(letters):
        return "f"
    lower = letters.lower()
    all_caps = letters == letters.upper()
    capitalised = (not all_caps) and letters[0] == letters[0].upper() and letters[1:] == letters[1:].lower()
    all_lower = letters == lower
    in_list = _is_english_word_form(lower)
    if all_caps:
        if in_list or _is_known_acronym(letters):
            return "e" if _bijoy_token_plausible(letters) else "E"
        if len(letters) >= 3 and not _bijoy_token_plausible(letters):
            return "E"
        return "B"
    if in_list:
        return "e" if _bijoy_token_plausible(letters) else "E"
    if (all_lower or capitalised) and len(letters) >= 3:
        return "U"
    return "B"


class _Tok:
    __slots__ = ("start", "end", "line", "cls", "english", "lower_first", "bare")

    def __init__(self, start, end, line, cls, english, lower_first, bare):
        self.start = start
        self.end = end
        self.line = line
        self.cls = cls
        self.english = english
        self.lower_first = lower_first
        self.bare = bare


def _find_english(s: str, kept: List[str]) -> Optional[bytearray]:
    toks: List[_Tok] = []
    cls_cache: Dict[str, str] = {}
    n = len(s)
    line = 0
    i = 0
    while i < n:
        c = ord(s[i])
        if _is_space_code(c):
            if c == 10:
                line += 1
            i += 1
            continue
        j = i
        while j < n and not _is_space_code(ord(s[j])):
            j += 1
        a = i
        b = j
        while a < b and s[a] in LEAD_PUNCT:
            a += 1
        while b > a and s[b - 1] in TRAIL_PUNCT:
            b -= 1
        if b > a:
            core = s[a:b]
            we = j
            while we > i and s[we - 1] in WHOLE_TRAIL:
                we -= 1
            whole = s[i:we]
            if whole == core:
                cls = cls_cache.get(core)
                if cls is None:
                    cls = _classify_token(core, whole)
                    cls_cache[core] = cls
            else:
                cls = _classify_token(core, whole)
            if cls == "E" and (URL_RE.fullmatch(whole) or EMAIL_RE.fullmatch(whole)):
                b = i + len(whole)
                a = i
            if len(core) > 64 and cls != "E":
                cls = "B"
            toks.append(_Tok(a, b, line, cls, cls == "E", "a" <= core[0] <= "z", a == i and b == j))
        else:
            toks.append(_Tok(i, i, line, "P", False, False, False))
        i = j
    if not toks:
        return None

    def candidate(t: Optional[_Tok], line0: int) -> bool:
        return t is not None and t.line == line0 and t.cls not in ("B", "U", "P")

    plausible_cache: Dict[str, bool] = {}
    for k, t in enumerate(toks):
        if t.cls != "U":
            continue
        p = k - 1
        while p >= 0 and toks[p].cls == "P":
            p -= 1
        q = k + 1
        while q < len(toks) and toks[q].cls == "P":
            q += 1
        prev = toks[p] if p >= 0 else None
        nxt = toks[q] if q < len(toks) else None
        if candidate(prev, t.line) or (prev is not None and prev.cls == "u" and prev.line == t.line) or candidate(nxt, t.line):
            w = re.sub("['’-]", "", s[t.start : t.end])
            pl = plausible_cache.get(w)
            if pl is None:
                pl = _bijoy_token_plausible(w)
                plausible_cache[w] = pl
            t.cls = "B" if pl else "u"
        else:
            t.cls = "B"
    for k in range(1, len(toks)):
        t = toks[k]
        pv = toks[k - 1]
        if t.cls == "f" and pv.cls == "N" and pv.bare and pv.line == t.line and _SIZE_UNIT.fullmatch(s[t.start : t.end]):
            t.cls = "E"

    k0 = 0
    while k0 < len(toks):
        t0 = toks[k0]
        if t0.cls == "B" or t0.cls == "P":
            k0 += 1
            continue
        run: List[_Tok] = []
        k = k0
        line0 = t0.line
        while k < len(toks) and toks[k].line == line0 and toks[k].cls != "B":
            if toks[k].cls != "P":
                run.append(toks[k])
            k += 1
        left_b = False
        m = k0 - 1
        while m >= 0 and toks[m].line == line0:
            if toks[m].cls == "P":
                m -= 1
                continue
            left_b = toks[m].cls == "B"
            break
        right_b = k < len(toks) and toks[k].line == line0 and toks[k].cls == "B"
        sure = sum(1 for t in run if t.cls == "E")
        if sure > 0:
            last = len(run) - 1
            for m, t in enumerate(run):
                left_ok = m > 0 or (not left_b and sure >= 2)
                right_ok = m < last or (not right_b and sure >= 2)
                if t.cls in ("E", "e"):
                    t.english = True
                elif t.cls == "N":
                    t.english = len(run) > 1
                elif t.cls in ("f", "u"):
                    t.english = left_ok and right_ok
                elif t.cls == "a":
                    t.english = m < last
                elif t.cls == "I":
                    t.english = left_ok and m < last and run[m + 1].lower_first
        k0 = k

    mask: Optional[bytearray] = None
    seen: Set[str] = set()
    for t in toks:
        if not t.english or t.end <= t.start:
            continue
        if mask is None:
            mask = bytearray(n)
        for x in range(t.start, t.end):
            mask[x] = 1
        w = s[t.start : t.end]
        if t.cls != "N" and w not in seen:
            seen.add(w)
            if len(kept) < 1000:
                kept.append(w)
    return mask


# --------------------------------------------------------------------------
# Unicode -> Bijoy
# --------------------------------------------------------------------------

_WIDE = set(T.U2B_WIDE_KAR_CONSONANTS)
_RA_GLYPHS = set(T.RA_GLYPHS)
HASANTA = T.HASANTA


class _Glyph:
    __slots__ = ("code", "kind", "cons")

    def __init__(self, code: str, kind: str, cons: str):
        self.code = code
        self.kind = kind
        self.cons = cons


def _conj(key: str, classic: bool) -> Optional[str]:
    v = T.U2B_CONJUNCTS.get(key)
    if v is None:
        return None
    if isinstance(v, str):
        return v
    return v["classic"] if classic else v["modern"]


def _second_half(key: str, prev: Optional[_Glyph], classic: bool) -> Optional[str]:
    base = T.U2B_SECOND_HALF.get(key)
    if base is None:
        return None
    pc = prev.code if prev is not None else ""
    half = prev is not None and prev.kind == "half"
    if key == "ব":  # ব
        if half:
            return "^"
        c = prev.cons if prev is not None else ""
        if prev is not None and prev.kind != "full":
            return "¡"
        if c != "" and c in "সষমনদণ":
            return "^"
        if c != "" and c in "ধবহ":
            return "Ÿ"
        if c != "" and c in "শগপল":
            return "¦"
        return "¡"
    if key == "ম":  # ম
        return "§" if half else "¥"
    if key == "র":  # র
        if prev is not None and prev.kind == "full":
            if pc == "c" or pc == "M":
                return "Ö"
            if pc == "d":
                return "«"
        return "ª"
    if key == "ত":  # ত
        if half:
            return "—" if classic else "Í"
        return "—"
    if key == "ল":  # ল
        return "¬" if classic else "ø"
    return base


def _first_half(c: str, nxt: str) -> Optional[str]:
    h = T.U2B_FIRST_HALF.get(c)
    if h is None:
        return None
    if c == "ন":  # ন
        return "š" if nxt in ("ত", "থ", "ব") else "›"
    if c == "দ":  # দ
        return "™" if nxt == "ভ" else "˜"
    return h


def _cluster_glyphs(cons: List[str], classic: bool) -> List[_Glyph]:
    g: List[_Glyph] = []
    n = len(cons)
    pos = 0
    fresh = True
    while pos < n:
        if fresh:
            matched = False
            for k in range(min(4, n - pos), 1, -1):
                key = HASANTA.join(cons[pos : pos + k])
                v = _conj(key, classic)
                if v is not None:
                    g.append(_Glyph(v, "lig", cons[pos + k - 1]))
                    pos += k
                    matched = True
                    break
            if matched:
                fresh = False
                continue
            c = cons[pos]
            full = T.U2B_CONSONANTS.get(c)
            if pos + 1 < n:
                nx = cons[pos + 1]
                has_second = nx in T.U2B_SECOND_HALF or (pos + 2 < n and (nx + HASANTA + cons[pos + 2]) in T.U2B_SECOND_HALF)
                if not has_second:
                    h = _first_half(c, nx)
                    if h is not None:
                        g.append(_Glyph(h, "half", c))
                        pos += 1
                        fresh = True
                        continue
            g.append(_Glyph(full if full is not None else "undefined", "full", c))
            pos += 1
            fresh = False
            continue
        prev = g[-1]
        if pos + 1 < n:
            two = cons[pos] + HASANTA + cons[pos + 1]
            v2 = _second_half(two, prev, classic)
            if v2 is not None:
                g.append(_Glyph(v2, "second", cons[pos + 1]))
                pos += 2
                continue
        v = _second_half(cons[pos], prev, classic)
        if v is not None:
            g.append(_Glyph(v, "second", cons[pos]))
            pos += 1
            continue
        g.append(_Glyph("&", "has", ""))
        fresh = True
    return g


def _syllable_string(cons: List[str], has_ref: bool, kar: Optional[str], mods: str, final_has: bool, classic: bool, word_start: bool) -> str:
    g = _cluster_glyphs(cons, classic)
    last = g[-1]
    ends_ya = len(g) > 1 and last.code == "¨"
    kar_glyph = g[-2] if ends_ya else last
    kar_cons = cons[-2] if ends_ya else cons[-1]
    pre = ""
    post = ""
    if kar is not None:
        if kar == "ি":  # ি
            pre = "w"
        elif kar in ("ে", "ো", "ৌ"):  # ে ো ৌ
            pre = "†" if word_start else "‡"
            post = "v" if kar == "ো" else "Š" if kar == "ৌ" else ""
        elif kar == "ৈ":  # ৈ
            pre = "ˆ" if word_start else "‰"
        elif kar == "া":  # া
            post = "v"
        elif kar == "ী":  # ী
            post = "x"
        elif kar == "ৗ":  # ৗ
            post = "Š"
        elif kar == "ু":  # ু
            if kar_glyph.kind == "full" and kar_glyph.code == "M":
                kar_glyph.code = "¸"
            elif kar_glyph.kind == "full" and kar_glyph.code == "k":
                kar_glyph.code = "ï"
            elif kar_glyph.kind == "full" and kar_glyph.code == "n":
                kar_glyph.code = "û"
            elif (
                not ends_ya
                and kar_cons == "ত"
                and kar_glyph.kind != "full"
                and (kar_glyph.code.endswith("Í") or kar_glyph.code.endswith("—"))
                and len(kar_glyph.code) <= 2
            ):
                kar_glyph.code = kar_glyph.code[:-1] + "‘"
            elif kar_cons == "র" and kar_glyph.code[-1] in _RA_GLYPHS:
                post = "“" if classic else "æ"
            elif kar_cons == "ড়" or kar_cons == "ঢ়":
                post = "z"
            elif not ends_ya and len(cons) >= 2 and cons[-2] == "ষ" and kar_cons == "ণ":
                post = "z"
            else:
                post = "y" if kar_cons in _WIDE else "z"
        elif kar == "ূ":  # ূ
            if kar_cons == "র" and kar_glyph.code[-1] in _RA_GLYPHS:
                post = "ƒ"
            else:
                post = "‚" if classic and kar_cons not in _WIDE else "~"
        elif kar == "ৃ":  # ৃ
            if kar_glyph.kind == "full" and kar_glyph.code == "n":
                kar_glyph.code = "ü"
            else:
                post = "„" if kar_cons in _WIDE else "…"
        else:
            post = kar
    body = ""
    below_kar = kar in ("ু", "ূ", "ৃ")
    for k, gl in enumerate(g):
        if ends_ya and k == len(g) - 1:
            if below_kar:
                body += post
                post = ""
            if has_ref:
                body += "©"
        body += gl.code
    return pre + body + post + ("©" if has_ref and not ends_ya else "") + mods + ("&" if final_has else "")


C_II = 0x09C0
C_I_KAR = 0x09BF
C_AI = 0x09C8
C_O_KAR = 0x09CB
C_AU_KAR = 0x09CC
C_KHANDA = 0x09CE
B_W = 0x77
B_E_START = 0x2020
B_E_MID = 0x2021
B_AI_START = 0x2C6
B_AI_MID = 0x2030

_U2B_CONS_CODE = {ord(k): ord(v) for k, v in T.U2B_CONSONANTS.items()}
_WIDE_CODE = set(ord(ch) for ch in T.U2B_WIDE_KAR_CONSONANTS)
_U2B_SIGN_CODE = {ord(k): v for k, v in T.U2B_SIGNS.items()}
_SYLLABLE_CACHE: Dict[tuple, str] = {}


def _kar_code(c: int) -> bool:
    return _pre_kar_code(c) or _post_kar_code(c)


def _mod_code(c: int) -> int:
    return 0x73 if c == 0x0982 else 0x74 if c == 0x0983 else 0x75


def _kar_alone(c: str, word_start: bool) -> str:
    return {
        "া": "v",
        "ি": "w",
        "ী": "x",
        "ু": "y",
        "ূ": "~",
        "ৃ": "…",
        "ে": "†" if word_start else "‡",
        "ৈ": "ˆ" if word_start else "‰",
        "ো": "‡v",
        "ৌ": "‡Š",
        "ৗ": "Š",
    }.get(c, c)


def _word_start(out: List[str]) -> bool:
    if not out:
        return True
    c = ord(out[-1])
    return _is_space_code(c) or c in (0x28, 0x5B, 0x7B, 0x22, 0x27, 0xD2, 0xD4, 0x2D, 0x2F)


def _encode_unicode(src: str, classic: bool, unknown: Optional[Dict[str, None]]) -> str:
    if not src:
        return ""
    m0 = len(src)
    u = [0] * (m0 + 4)
    m = 0
    i = 0
    while i < m0:
        c = ord(src[i])
        if c < 0x0980 or c > 0x09FF:
            u[m] = c
            m += 1
            i += 1
            continue
        nx = ord(src[i + 1]) if i + 1 < m0 else -1
        if nx == C_NUKTA and c in (0x09A1, 0x09A2, CU_YA):
            u[m] = 0x09DC if c == 0x09A1 else 0x09DD if c == 0x09A2 else 0x09DF
            i += 1
        elif c == C_E and nx == C_AA:
            u[m] = C_O_KAR
            i += 1
        elif c == C_E and nx == C_AU:
            u[m] = C_AU_KAR
            i += 1
        elif c == CU_TA and nx == C_HAS and i + 2 < m0 and ord(src[i + 2]) == C_ZWJ:
            u[m] = C_KHANDA
            i += 2
        else:
            u[m] = c
        m += 1
        i += 1

    out: List[str] = []
    i = 0
    while i < m:
        c = u[i]
        if _cons_code(c):
            has_ref = False
            if c == C_RA and u[i + 1] == C_HAS:
                if _cons_code(u[i + 2]):
                    has_ref = True
                    i += 2
                elif u[i + 2] == C_ZWJ and _cons_code(u[i + 3]):
                    has_ref = True
                    i += 3
            cons = [u[i]]
            i += 1
            final_has = False
            while True:
                a = u[i]
                if a == C_HAS:
                    b = u[i + 1]
                    if _cons_code(b):
                        cons.append(b)
                        i += 2
                        continue
                    final_has = True
                    i += 2 if b in (C_ZWNJ, C_ZWJ) else 1
                    break
                if a == C_ZWJ and u[i + 1] == C_HAS and _cons_code(u[i + 2]):
                    cons.append(u[i + 2])
                    i += 3
                    continue
                break
            kar = -1
            chandra_first = False
            if not final_has:
                if u[i] == C_CHANDRA and _kar_code(u[i + 1]):
                    kar = u[i + 1]
                    chandra_first = True
                    i += 2
                elif _kar_code(u[i]):
                    kar = u[i]
                    i += 1
            mods = "u" if chandra_first else ""
            while u[i] in (0x0982, 0x0983, C_CHANDRA):
                mods += chr(_mod_code(u[i]))
                i += 1

            if len(cons) == 1:
                c0 = cons[0]
                g = _U2B_CONS_CODE[c0]
                pre = -1
                post = -1
                post2 = ""
                if kar == -1:
                    pass
                elif kar == C_I_KAR:
                    pre = B_W
                elif kar in (C_E, C_O_KAR, C_AU_KAR):
                    pre = B_E_START if _word_start(out) else B_E_MID
                    if kar == C_O_KAR:
                        post = 0x76
                    elif kar == C_AU_KAR:
                        post = 0x160
                elif kar == C_AI:
                    pre = B_AI_START if _word_start(out) else B_AI_MID
                elif kar == C_AA:
                    post = 0x76
                elif kar == C_II:
                    post = 0x78
                elif kar == C_AU:
                    post = 0x160
                elif kar == C_U:
                    if c0 == 0x0997:
                        g = 0xB8
                    elif c0 == 0x09B6:
                        g = 0xEF
                    elif c0 == 0x09B9:
                        g = 0xFB
                    elif c0 == C_RA:
                        post = 0x201C if classic else 0xE6
                    elif c0 in (0x09DC, 0x09DD):
                        post = 0x7A
                    else:
                        post = 0x79 if c0 in _WIDE_CODE else 0x7A
                elif kar == C_UU:
                    if c0 == C_RA:
                        post = 0x192
                    else:
                        post = 0x201A if classic and c0 not in _WIDE_CODE else 0x7E
                elif kar == C_RI:
                    if c0 == 0x09B9:
                        g = 0xFC
                    else:
                        post = 0x201E if c0 in _WIDE_CODE else 0x2026
                else:
                    post2 = chr(kar)
                    if unknown is not None:
                        unknown[post2] = None
                if pre >= 0:
                    out.append(chr(pre))
                out.append(chr(g))
                if post >= 0:
                    out.append(chr(post))
                if post2:
                    out.extend(post2)
                if has_ref:
                    out.append("©")
                if mods:
                    out.extend(mods)
                if final_has:
                    out.append("&")
            else:
                ws = _word_start(out)
                key = (tuple(cons), kar, has_ref, final_has, ws, classic, mods)
                hit = _SYLLABLE_CACHE.get(key)
                if hit is None:
                    hit = _syllable_string([chr(x) for x in cons], has_ref, chr(kar) if kar >= 0 else None, mods, final_has, classic, ws)
                    if len(_SYLLABLE_CACHE) > 20000:
                        _SYLLABLE_CACHE.clear()
                    _SYLLABLE_CACHE[key] = hit
                if kar == 0x09C4 and unknown is not None:
                    unknown["ৄ"] = None
                out.extend(hit)
            continue
        if _vowel_letter_code(c):
            out.extend(T.U2B_VOWELS.get(chr(c), chr(c)))
            i += 1
            if u[i] == C_HAS and _cons_code(u[i + 1]):
                v = _second_half(chr(u[i + 1]), None, classic)
                if v is not None:
                    out.extend(v)
                    i += 2
                    if u[i] == C_AA:
                        out.append("v")
                        i += 1
            continue
        sign = _U2B_SIGN_CODE.get(c) if c < 0x2100 else None
        if sign is not None:
            out.extend(sign)
            i += 1
            continue
        if _kar_code(c):
            out.extend(_kar_alone(chr(c), _word_start(out)))
            i += 1
            continue
        if c == C_HAS:
            out.append("&")
            i += 1
            if u[i] in (C_ZWNJ, C_ZWJ):
                i += 1
            continue
        if c in (C_ZWJ, C_ZWNJ):
            p = u[i - 1] if i > 0 else -1
            q = u[i + 1]
            if not _is_bangla_char(p) and not _is_bangla_char(q):
                out.append(chr(c))
            i += 1
            continue
        if c == C_NUKTA:
            if unknown is not None:
                unknown["়"] = None
            i += 1
            continue
        if 0xD800 <= c <= 0xDBFF and i + 1 < m:
            out.append(chr(c))
            out.append(chr(u[i + 1]))
            if unknown is not None:
                unknown[chr(c) + chr(u[i + 1])] = None
            i += 2
            continue
        out.append(chr(c))
        if unknown is not None and c > 0x7E and not _is_space_code(c):
            unknown[chr(c)] = None
        i += 1
    return "".join(out)


# --------------------------------------------------------------------------
# Public API
# --------------------------------------------------------------------------

_ALNUM = re.compile("[A-Za-z0-9]")
_ALPHA = re.compile("[A-Za-z]")


def bijoy_to_unicode(text: str, *, keep_english: bool = False, nukta: str = "nfc", visarga_colon: bool = False) -> str:
    """Converts Bijoy (SutonnyMJ ANSI) text to Unicode Bangla."""
    if not text:
        return ""
    s = _units(text)
    keep = _find_english(_fold_input(s), []) if keep_english else None
    return _text(_decode_bijoy(s, keep, None, nukta, visarga_colon))


def unicode_to_bijoy(text: str, *, flavour: str = "modern") -> str:
    """Converts Unicode Bangla to Bijoy (SutonnyMJ ANSI). Non-Bangla text is left as it is."""
    if not text:
        return ""
    return _text(_encode_unicode(_units(text), flavour == "classic", None))


def _count_code_points(s: str) -> int:
    return sum(1 for ch in s if not (0xDC00 <= ord(ch) <= 0xDFFF))


def _count_bangla(s: str) -> int:
    return sum(1 for ch in s if _is_bangla_char(ord(ch)))


def _latin_words(s: str) -> List[str]:
    out: List[str] = []
    seen: Set[str] = set()
    n = len(s)
    i = 0
    while i < n:
        while i < n and _is_space_code(ord(s[i])):
            i += 1
        j = i
        while j < n and not _is_space_code(ord(s[j])):
            j += 1
        a = i
        b = j
        while a < b and not _ALNUM.match(s[a]):
            a += 1
        while b > a and not _ALNUM.match(s[b - 1]):
            b -= 1
        if b > a:
            w = s[a:b]
            if _ALPHA.search(w) and w not in seen:
                seen.add(w)
                if len(out) < 1000:
                    out.append(w)
        i = j
    return out


def convert_with_report(text: str, direction: str, *, keep_english: bool = False, nukta: str = "nfc", visarga_colon: bool = False, flavour: str = "modern") -> dict:
    """Converts and reports what could not be converted.

    direction: 'bijoy-to-unicode' or 'unicode-to-bijoy'. Returns a dict with
    the same keys as the JavaScript library: text, keptEnglish, unknown,
    stats {chars, bangla}.
    """
    src = _units(text or "")
    unknown: Dict[str, None] = {}
    kept_english: List[str] = []
    if direction == "bijoy-to-unicode":
        folded = _fold_input(src)
        keep = _find_english(folded, kept_english) if keep_english else None
        out = _decode_bijoy(src, keep, unknown, nukta, visarga_colon)
    else:
        out = _encode_unicode(src, flavour == "classic", unknown)
        kept_english.extend(_latin_words(src))
        for i, c in enumerate(src):
            if c in "$\\^~`&":
                p = src[i - 1] if i > 0 else None
                q = src[i + 1] if i + 1 < len(src) else None
                in_word = (p is not None and _ALNUM.match(p) is not None) or (q is not None and _ALNUM.match(q) is not None)
                if not in_word:
                    unknown[c] = None
    return {
        "text": _text(out),
        "keptEnglish": [_text(w) for w in kept_english],
        "unknown": [_text(x) for x in list(unknown)[:500]],
        "stats": {
            "chars": _count_code_points(src),
            "bangla": _count_bangla(out if direction == "bijoy-to-unicode" else src),
        },
    }


_BIJOY_MARKERS = set(T.BIJOY_MARKERS)
_BIJOY_HINT = re.compile("[`|]")
_LETTER_BAR = re.compile("[A-Za-z]\\|\\Z")


def _js_round(x: float) -> int:
    return int(math.floor(x + 0.5))


def _round2(x: float) -> float:
    return math.floor(x * 100 + 0.5) / 100


def detect_encoding(text: str) -> dict:
    """Guesses whether text is Bijoy, Unicode Bangla, English, or a mix.

    Returns {kind, confidence, detail {unicodeWords, bijoyWords, englishWords}};
    kind is 'bijoy', 'unicode', 'english', 'mixed' or 'empty'.
    """
    s0 = _units(text or "")
    s = s0[:200000] if len(s0) > 200000 else s0
    uni = 0
    bij = 0.0
    eng = 0.0
    other = 0
    n = len(s)
    i = 0
    while i < n:
        while i < n and _is_space_code(ord(s[i])):
            i += 1
        if i >= n:
            break
        j = i
        while j < n and not _is_space_code(ord(s[j])):
            j += 1
        tok = _fold_input(s[i:j])
        i = j
        bn = 0
        marker = 0
        letters = 0
        for ch in tok:
            c = ord(ch)
            if _is_bangla_char(c):
                bn += 1
            elif ch in _BIJOY_MARKERS:
                marker += 1
            if 65 <= c <= 90 or 97 <= c <= 122:
                letters += 1
        if bn > 0:
            uni += 1
            continue
        a = 0
        b = len(tok)
        while a < b and tok[a] in LEAD_PUNCT:
            a += 1
        while b > a and tok[b - 1] in TRAIL_PUNCT:
            b -= 1
        core = tok[a:b]
        if letters > 0 and (marker > 0 or _BIJOY_HINT.search(tok) or _LETTER_BAR.search(tok)):
            bij += 1
            continue
        if letters == 0:
            other += 1
            continue
        cls = _classify_token(core, core)
        if cls == "E":
            eng += 1
        elif cls in ("e", "a", "I"):
            eng += 0.6
            bij += 0.4
        elif cls in ("B", "U") and _bijoy_token_plausible(core):
            bij += 1
        elif cls == "U":
            eng += 1
        else:
            eng += 0.5
    total = uni + bij + eng
    if total == 0:
        if other == 0:
            return {"kind": "empty", "confidence": 1, "detail": {"unicodeWords": 0, "bijoyWords": 0, "englishWords": 0}}
        return {"kind": "english", "confidence": 0.3, "detail": {"unicodeWords": 0, "bijoyWords": 0, "englishWords": 0}}
    detail = {"unicodeWords": uni, "bijoyWords": _js_round(bij), "englishWords": _js_round(eng)}
    size = min(1, 0.5 + total / 20)
    pu = uni / total
    pb = bij / total
    pe = eng / total
    if pu >= 0.8:
        return {"kind": "unicode", "confidence": _round2(pu * size), "detail": detail}
    if pb >= 0.7:
        return {"kind": "bijoy", "confidence": _round2(pb * size), "detail": detail}
    if pe >= 0.8:
        return {"kind": "english", "confidence": _round2(pe * size), "detail": detail}
    if uni == 0 and pb >= 0.5:
        return {"kind": "bijoy", "confidence": _round2(pb * size * 0.8), "detail": detail}
    return {"kind": "mixed", "confidence": _round2(max(pu, pb, pe) * size), "detail": detail}


_FONT_SUBSET = re.compile("^[A-Z]{6}\\+")
_FONT_NUM = re.compile("-[0-9]{3,}\\Z")
_FONT_STYLE = re.compile(
    "[-_" + _JS_WS + "]+(bold|italic|oblique|regular|normal|light|medium|semibold|black|condensed|narrow|bolditalic|boldoblique)+\\Z", _RX
)
_FONT_STYLE2 = re.compile("(bold|italic|oblique|regular)+\\Z", _RX)
_FONT_SEP = re.compile("[-_" + _JS_WS + "]+")
_FONT_MJ = re.compile("[a-z]{2,}o?mj\\Z")
_JS_TRIM = "\t\n\u000b\u000c\r                  　﻿"


def is_bijoy_font(name: str) -> bool:
    """True when a font name belongs to the Bijoy (SutonnyMJ, "...MJ") family."""
    if not name:
        return False
    n = _FONT_SUBSET.sub("", name.strip(_JS_TRIM), count=1)
    n = n.split(",")[0]
    n = _FONT_NUM.sub("", n, count=1)
    n = _FONT_STYLE.sub("", n, count=1)
    n = _FONT_STYLE2.sub("", n, count=1)
    n = _FONT_SEP.sub("", n).lower()
    if not n:
        return False
    for f in T.BIJOY_FONT_NAMES:
        if f.lower() == n:
            return True
    return _FONT_MJ.search(n) is not None
