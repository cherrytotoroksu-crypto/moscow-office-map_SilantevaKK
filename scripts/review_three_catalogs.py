"""Сверка трёх проектов. По умолчанию сохраняет исходный Q4 без изменений."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'lot_scraper'), str(ROOT / 'lot_scraper/sites')]
from targets import T
import omni_tower

OUT = ROOT / 'outputs/three_catalogs'


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    baseline = json.loads((ROOT / 'outputs/q4_2026.json').read_text(encoding='utf-8-sig'))
    target = next(t for t in T if t['site'] == 'omni_tower')
    result = omni_tower.run(target)
    if result.error:
        raise RuntimeError(result.error)
    live = result.lots
    (OUT / 'omni_live.json').write_text(json.dumps(live, ensure_ascii=False, indent=2), encoding='utf-8')
    q4 = baseline['q4']
    old = {(str(r[0]), str(r[1]).zfill(2), str(r[2]).strip()): r
           for r in q4 if str(r[0]) in ('161', '245', '230')}
    rows = [['ID проекта', 'SubID', 'Лот', 'Проект', 'Статус сверки', 'Площадь Q4',
               'Цена Q4 без НДС', 'Площадь источника', 'Цена источника', 'Отделка',
               'Терраса', 'Ссылка']]
    matched = set()
    for lot in live:
        key = ('161', '01', str(lot['lot_id']).strip())
        row = old.get(key)
        if row:
            matched.add(key)
        rows.append([*key, 'Omni Tower', 'Совпадение номера' if row else 'Новый относительно Q4',
                   row[18] if row else None, row[22] if row else None, lot['area'],
                   lot['price_total'], lot['finish'], lot['terrace'], lot['url']])
    for key, row in old.items():
        if key not in matched:
            rows.append([*key, row[4], 'Только Q4, не проверено', row[18], row[22],
                       None, None, None, None, None])
    info = [
        ['Источник', 'Результат'],
        ['Omni Tower', f'API сайта разработки, доступных офисов: {len(live)}. Актуальность на официальном домене и НДС не подтверждены.'],
        ['Сити-4', 'Каталог недоступен при проверке. Новый парсер требует проверки полноты.'],
        ['ВАРСТ 02', 'Вторая очередь подтверждена сайтом; ID дома Profitbase не подтверждён.'],
        ['ВАРСТ 01', 'Данные исходного Q4 сохранены без обновления.'],
        ['Сопоставление', 'По ID проекта, SubID и номеру лота. Совпадения номера требуют проверки площади и этажа.'],
        ['Исходный Q4', 'Не изменён. Цены источника не приведены к базе НДС Q4.'],
    ]
    (OUT / 'review.json').write_text(json.dumps({'Сверка': rows, 'Ограничения': info},
        ensure_ascii=False), encoding='utf-8')
    print('Omni:', len(live), 'Q4:', len(old), 'matched:', len(matched))


if __name__ == '__main__':
    main()
