"""Extract Life is Strange's English text (LifeIsStrangeGame/Localization/INT/*.INT, UTF-16 ini files).

    python tools/extract.py [--game "<install>"]   -> work/en/strings.json [{id, en}] in file order

id = "<FILE>|<section>|<key>"; values keep their inner text (outer quotes removed). Only values with letters.
"""
import argparse, glob, json, os, re

DEFAULT_GAME = r'D:\SteamLibrary\steamapps\common\Life Is Strange'
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LINE = re.compile(r'^([^=;\[][^=]*)=(.*)$')


def parse(path):
    """Yields (section, key, value, quoted) for every key=value line."""
    sec = ''
    for line in open(path, encoding='utf-16').read().splitlines():
        if line.startswith('['):
            sec = line.strip()[1:-1]
            continue
        m = LINE.match(line)
        if m:
            v = m.group(2)
            q = len(v) >= 2 and v.startswith('"') and v.endswith('"')
            yield sec, m.group(1), v[1:-1] if q else v, q


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--game', default=DEFAULT_GAME)
    a = ap.parse_args()
    rows = []
    for f in sorted(glob.glob(os.path.join(a.game, 'LifeIsStrangeGame', 'Localization', 'INT', '*.*'))):
        name = os.path.basename(f)
        for sec, key, val, _ in parse(f):
            if re.search(r'[A-Za-z]', val):
                rows.append({'id': f'{name}|{sec}|{key}', 'en': val})
    os.makedirs(os.path.join(ROOT, 'work', 'en'), exist_ok=True)
    json.dump(rows, open(os.path.join(ROOT, 'work', 'en', 'strings.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    print(len(rows), 'strings', sum(len(r['en'].split()) for r in rows), 'words')


if __name__ == '__main__':
    main()
