"""One form for recurring terms that the translation batches spelled differently (see glossary.md).

    python tools/unify.py      -> rewrites translation/he/strings.json, prints counts
"""
import json, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RULES = [
    ('גיבורים יומיומיים', 'גיבורי היומיום'),
    ('גיבורה יומיומית', 'גיבורת היומיום'),
    ('גיבורת יומיום', 'גיבורת היומיום'),
    ('בלק-גיהינום', 'בלקגיהנום'),
    ('בלקהל', 'בלקגיהנום'),
    ('חדר החושך', 'חדר האפל'),
    ('ביגפוטס', 'ביגפוטים'),
    ('גברת גרנט', "גב' גרנט"),
    ('אחוזות פאן', 'פאן אסטייטס'),
    ('איוון', 'אוון'),
    ('דיינה', 'דנה'),
    ('זאקרי', 'זקרי'),
    ('זאכרי', 'זקרי'),
    ('דניאל דקוסטה', 'דניאל דה קוסטה'),
    ('דניאל דה-קוסטה', 'דניאל דה קוסטה'),
    ('פרק 2: אין זמן', 'פרק 2: מחוץ לזמן'),
    ('מיס קולפילד', 'העלמה קולפילד'),
    ('מיס צ\'ייס', 'העלמה צ\'ייס'),
]


def main():
    p = os.path.join(ROOT, 'translation', 'he', 'strings.json')
    he = json.load(open(p, encoding='utf-8'))
    for a, b in RULES:
        n = 0
        for k, v in he.items():
            if a in v:
                n += v.count(a)
                he[k] = v.replace(a, b)
        print(f'{n:4} {a} -> {b}')
    json.dump(he, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)


if __name__ == '__main__':
    main()
