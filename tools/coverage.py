"""Coverage check for Life is Strange: every English string needs Hebrew with the same game markup.

    python tools/coverage.py [--list]

Checks per id: same number of `|` chunks, literal `\\n`, `<IMG`, `&nbsp;`, `&#91;`/`&#93;`, the same set of
`[CODE]` tags, no U+FFFD that the English did not have, and Hebrew letters, except ids in
translation/keep.json (names, passwords, legal text, technical GFxUI entries that stay as they are).
"""
import collections, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HEB = re.compile(r'[֐-׿]')
CODE = re.compile(r'\[[A-Za-z0-9_]+\]')


def marks(s):
    return (s.count('|'), s.count('\\n'), s.lower().count('<img'), s.count('&nbsp;'), s.count('&#91;'), s.count('&#93;'))


def main():
    en = json.load(open(os.path.join(ROOT, 'work', 'en', 'strings.json'), encoding='utf-8'))
    p = os.path.join(ROOT, 'translation', 'he', 'strings.json')
    he = json.load(open(p, encoding='utf-8')) if os.path.exists(p) else {}
    kp = os.path.join(ROOT, 'translation', 'keep.json')
    kj = json.load(open(kp, encoding='utf-8')) if os.path.exists(kp) else {}
    keep = set(kj.get('ids', []))
    blank = set(kj.get('blank', []))  # labels whose Hebrew is deliberately a space (see blank_note)
    done, missing, broken = 0, [], []
    seen = set()
    for r in en:
        if r['id'] in seen:
            continue
        seen.add(r['id'])
        src = r['en']
        h = he.get(r['id'])
        if h is None:
            if r['id'] in keep:
                done += 1
            else:
                missing.append(r['id'])
            continue
        why = None
        if r['id'] in blank:
            why = None if not h.strip() else 'blank id with text'
        elif marks(src) != marks(h):
            why = f'markup {marks(src)} != {marks(h)}'
        elif collections.Counter(CODE.findall(src)) != collections.Counter(CODE.findall(h)) and r['id'] not in keep:
            why = 'codes differ'
        elif '�' in h and '�' not in src:
            why = 'U+FFFD'
        elif not HEB.search(h) and r['id'] not in keep:
            why = 'no Hebrew'
        if why:
            broken.append((r['id'], why))
        else:
            done += 1
    total = len(seen)
    for i, w in broken[:60]:
        print('BROKEN', i, w)
    if '--list' in sys.argv:
        for i in missing:
            print('MISSING', i)
    print(f'coverage: {done}/{total} = {100 * done / total:.2f}%  missing {len(missing)}  broken {len(broken)}')
    sys.exit(0 if not missing and not broken else 1)


if __name__ == '__main__':
    main()
