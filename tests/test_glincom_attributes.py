import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
from sites.glincom import parse_detail
from lot_attributes import structured_fields


class GlincomAttributesTests(unittest.TestCase):
    def test_explicit_labels_in_room_fragment(self):
        html = ('<div>Помещение № 2.5</div><div>Статус</div><div>В продаже</div>'
                '<div>Этаж</div><div>2</div><div>Площадь</div><div>75,5 кв. м</div>'
                '<div>Отделка</div><div>White box</div><div>Площадь террасы</div><div>12 м²</div>'
                '<div>Цена</div><div>50 000 000 руб</div>')
        row = parse_detail(html)
        attrs = structured_fields(row['attributes'], 'https://glincom.com/solo-office/plans/')
        self.assertEqual(attrs['finish'], 'Предчистовая')
        self.assertEqual(attrs['terrace'], 12)
        self.assertEqual(row['status'], 'В продаже')

    def test_no_attributes_from_general_text(self):
        row = parse_detail('<div>Статус</div><div>Снят с продажи</div>'
                           '<p>На крыше общая терраса</p>')
        self.assertEqual(row['attributes'], {})
        self.assertEqual(row['status'], 'Снят с продажи')


if __name__ == '__main__':
    unittest.main()
