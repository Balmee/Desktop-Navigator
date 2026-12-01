from aura.knowledge.strategy_corpus import export, records, validate
from collections import Counter
if __name__ == '__main__':
    rows=records()
    print('Validated records:',validate(rows))
    print('Categories:',dict(Counter(r['category'] for r in rows)))
    print('Saved:',export('data/knowledge/strategy/seed.json'))
