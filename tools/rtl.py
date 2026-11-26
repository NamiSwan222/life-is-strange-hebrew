"""Logical Hebrew -> left-to-right visual order for Life is Strange's Scaleform UI (no bidi in the engine).

    visual(s, width=0, brk='\\n')

* `|` subtitle chunks and literal `\\n` lines are handled one by one (their order is kept).
* Lines longer than `width` characters (0 = never) are wrapped first, in logical order, and the
  breaks written as `brk`.
* Each line: Hebrew and neutral runs are reversed with mirrored brackets; Latin words, numbers and the
  game codes (`[X]`, `[action_interact]`, `<IMG ...>`, `&nbsp;`, `&#91;`/`&#93;`) stay left-to-right and
  atomic. Lines without Hebrew letters are returned unchanged.
* Runtime arguments `#1`, `#2`... (the game substitutes episode numbers, names, Hebrew titles that are
  already in visual order) are atomic and take part in the right-to-left order: they never join a
  left-to-right run, so "פרק #1:&nbsp;#2" becomes "#2&nbsp;:#1 קרפ" and reads "פרק 5: מקוטבים" on screen.
  Arguments joined only by Latin punctuation ("#1/#2") stay one left-to-right token.
"""
import re

HEB = re.compile(r'[֐-׿יִ-ﭏ]')
TOKEN = re.compile(r'<[^>]*>|&nbsp;|&#9[13];|\[[A-Za-z0-9_]+\]|[A-Za-z0-9À-ɏ@#$%]+(?:[.,:\'’/_\-+]+[A-Za-z0-9À-ɏ%#]+)*'
                   r'|[֐-׿יִ-ﭏ]+(?:["\'׳״][֐-׿]+)*[\'׳]?|\s+|.', re.S)
MIRROR = {'(': ')', ')': '(', '[': ']', ']': '[', '{': '}', '}': '{', '<': '>', '>': '<', '«': '»', '»': '«',
          '&#91;': '&#93;', '&#93;': '&#91;'}


PLACEHOLDER = re.compile(r'#\d+')


def kind(t):
    if HEB.search(t):
        return 'R'
    if PLACEHOLDER.fullmatch(t):
        return 'P'
    if t.isspace():
        return 'S'
    if t.startswith('<') and t.endswith('>') or t == '&nbsp;' or (t.startswith('[') and t.endswith(']') and len(t) > 2):
        return 'L'
    if re.match(r'[A-Za-z0-9À-ɏ@#$%]', t):
        return 'L'
    return 'N'


def visual_line(line):
    if not HEB.search(line):
        return line
    toks = [(t, kind(t)) for t in TOKEN.findall(line)]
    # neutrals/spaces between two L tokens join the L run ("Mr. Freeze", "1 - 2")
    runs = []  # [is_ltr, [tokens]]
    i = 0
    while i < len(toks):
        t, k = toks[i]
        if k == 'L':
            j = i + 1
            last_l = i
            while j < len(toks) and toks[j][1] not in 'RP':
                if toks[j][1] == 'L':
                    last_l = j
                j += 1
            runs.append([True, [x for x, _ in toks[i:last_l + 1]]])
            i = last_l + 1
        else:
            runs.append([False, [t]])
            i += 1
    out = []
    for ltr, ts in reversed(runs):
        if ltr:
            out.append(''.join(ts))
        else:
            t = ts[0]
            if PLACEHOLDER.fullmatch(t):
                out.append(t)
            elif t in MIRROR:
                out.append(MIRROR[t])
            elif len(t) > 1 and not t.isspace():
                out.append(t[::-1])
            else:
                out.append(t)
    return ''.join(out)


def wrap(line, width):
    if width <= 0 or len(re.sub(r'<[^>]*>', '', line)) <= width:
        return [line]
    words = line.split(' ')
    lines, cur = [], ''
    for w in words:
        cand = w if not cur else cur + ' ' + w
        if cur and len(re.sub(r'<[^>]*>', '', cand)) > width:
            lines.append(cur)
            cur = w
        else:
            cur = cand
    if cur:
        lines.append(cur)
    return lines


def visual(s, width=0, brk='\\n'):
    if not HEB.search(s):
        return s
    chunks = []
    for chunk in s.split('|'):
        lines = []
        for para in chunk.split('\\n'):
            parts = wrap(para, width) if HEB.search(para) else [para]
            lines.append(brk.join(visual_line(p) for p in parts))
        chunks.append('\\n'.join(lines))
    return '|'.join(chunks)


if __name__ == '__main__':
    tests = ['שלום עולם!', 'זה Mr. Freeze בעיר.', 'לחצי [action_interact] כדי (לפתוח) 3 דלתות.', '&#91;חזרה&#93;',
             'מקס: "בסדר, 100%".|קלואי: מה?', 'שורה א\\nשורה ב']
    for t in tests:
        print(t, ' => ', visual(t))
    print(visual('אחת שתיים שלוש ארבע חמש שש שבע שמונה', width=12))
