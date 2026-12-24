"""Что выгружаем: корпус -> сайт/парсер. ID проекта и SubID из свода Q3 2026."""
T = []
RESEARCH_TARGETS = []


def add(site, pid, sub, project, corpus, url, *, research_only=False, **kw):
    targets = RESEARCH_TARGETS if research_only else T
    targets.append(dict(site=site, project_id=pid, sub_id=sub, project=project, corpus=corpus, url=url, **kw))


add('avium', 115, '02', 'Avium', 'Корпус 2', 'https://avium.ru/parametric-choose/?type=office', avium_building=2)

add('hydra', 165, '01', 'Opus', 'Opus', 'https://opus-bc.ru/api/hydra/data', page='https://opus-bc.ru/plans',
    terrace_plans={'8a760564-7bd4-ed11-bbae-005056bfae62': (
        '/hydra/commerce/vector/lots/b1-s1-f13-p2.svg',
        '86770b14d673f394d27dd5547d77856710ec593ecf1f2ef2025a314c83cfa384',
    )})
add('hydra', 136, '01', 'K-city', 'Корпус 1', 'https://kobzon.city/api/hydra/data', page='https://kobzon.city/search')

add('euler', 250, '01', 'Эйлер', 'Эйлер', 'https://euler.moscow/', developer='Сумма Элементов')

add('coldy', 158, '01', 'Солид', 'Солид', 'https://coldy.city/offices', coldy_project='Солид')
add('coldy', 201, '01', 'Taller', 'Корпус Восток', 'https://coldy.city/offices', coldy_project='Таллер', coldy_corpus='Корпус Восток')
add('coldy', 201, '02', 'Taller', 'Корпус Запад', 'https://coldy.city/offices', coldy_project='Таллер', coldy_corpus='Корпус Запад')

add('ahead', 109, '01', 'Ahead', 'Ahead', 'https://aheadmoscow.ru/shop/apartments/?type=office')
add('rodina_peredelkino', 297, '01', 'Родина Переделкино', 'Корпус 6 (офисы)', 'https://rodina-peredelkino.ru/offices/')
add('air', 112, '01', 'Air', 'Корпус 1', 'https://air.pro/offices', air_corpus='Корпус 1')
add('air', 112, '02', 'Air', 'Корпус 2', 'https://air.pro/offices', air_corpus='Корпус 2')
add('geolog', 128, '01', 'Geolog 2', 'GEOLOG 2', 'https://geolog2.moscow/')
add('fili_centre', 122, '01', 'Fili Centre', 'Fili Centre', 'https://fili-centr.ru/')
add('krekshino', 296, '01', 'МФК Крёкшино', 'МФК Крёкшино', 'https://xn----jtbjfbbwikdr3f.xn--p1ai/')

add('donstroy', 252, '01', 'Бизнес-парк Раменки', 'Корпус 1', 'https://donstroy.moscow/offices/?projects%5B%5D=2820&view_type=offices', donstroy_project=2820)

for _sub, _b in (('02', 7), ('03', 12), ('04', 14)):
    add('riverpark', 279, _sub, 'River Park Коломенское', f'Корпус {_b}', 'https://river-park.ru/lots/table/', river_building=_b)

add('chalet', 272, '01', 'CHALET Пятницкая 40', 'Корпус «Пятницкая»', 'https://chalet40.moscow/office/pyatnitskaya', chalet_section='pyatnitskaya')
add('chalet', 272, '02', 'CHALET Пятницкая 40', 'Корпус «Голиковский»', 'https://chalet40.moscow/office/golikovsky', chalet_section='golikovsky')

_P = 'https://a101.ru/commercial/pomeshheniya-i-uchastki/?deal=sell&project='
add('a101', 216, '04', 'А101 Прокшино', 'Корпус 3.1', _P + 'bk-prokshino', a101_project='bk-prokshino', a101_building='3.1', a101_types=['Офис'])
add('a101', 216, '02', 'А101 Прокшино', 'Корпус 2.1', _P + 'bk-prokshino', a101_project='bk-prokshino', a101_building='2.1', a101_types=['Офис'])
add('a101', 278, '01', 'Бизнес-хаб Потапово', 'Корпус В (1.1)', _P + 'biznes-hab-potapovo', a101_project='biznes-hab-potapovo', a101_building='В')
add('a101', 278, '02', 'Бизнес-хаб Потапово', 'Корпус С (1.2)', _P + 'biznes-hab-potapovo', a101_project='biznes-hab-potapovo', a101_building='С')
add('a101', 278, '03', 'Бизнес-хаб Потапово', 'Корпус Д (1.3)', _P + 'biznes-hab-potapovo', a101_project='biznes-hab-potapovo', a101_building='Д')
add('a101', 226, '01', 'БЦ на ул. Эдварда Грига', 'Корп. 1.1', 'https://a101.ru/commercial/projects/ofisnyj-centr/?deal=sell', a101_project='ofisnyj-centr', a101_building='1.1', a101_types=['Офис'])

add('tsetlin', 249, '01', 'Цетлин', 'Цетлин', 'https://tsetlin.moscow/')

add('granelle', 97, '01', 'Звенигородская от Гранель', 'БЦ «Звенигородская от Гранель»', 'https://granelle.ru/offices/?project=zvenigorodskaya', granelle_name='Звенигородская от Гранель')
# Существующий проект №290. Мини-офисы — часть проекта, дата старта не установлена.
add('granelle', 290, '01', 'БЦ Павелецкая от Гранель', 'Мини-офисы (название на сайте)',
    'https://granelle.ru/offices/?project=mini-bc-paveleckaya-ot-granelle',
    granelle_name='Павелецкая от Гранель мини-офисы', developer='Гранель')

# --- STONE: JSON-API stone.ru/api/lots; корпус = поле housing (адреса страниц взяты из реестра Q3)
def _stone(pid, sub, project, corpus, page, projects, housing, **kw):
    add('stone', pid, sub, project, corpus, 'https://stone.ru/' + page, stone_projects=projects, stone_housing=housing, **kw)


_stone(177, '01', 'STONE Дмитровская', 'Офисная башня', 'catalog/offices/dmitrovskaya', '4', 'Офисная башня')
_stone(180, '01', 'STONE Калужская', 'Башня К1', 'catalog/offices/kaluzhskaya', '9,581', 'Башня К1')
_stone(180, '02', 'STONE Калужская', 'Башня К2', 'catalog/offices/kaluzhskaya', '9,581', 'Башня К2')
_stone(180, '03', 'STONE Калужская', 'Башня K3', 'commercial/kaluzhskaya3', '9,581', 'K3')
_stone(181, '01', 'STONE Курская', 'К11', 'catalog/offices/kurskaya/stone-kurskaia', '27', 'К11',
       stone_whole='STONE_Курская')
_stone(185, '01', 'STONE Мневники I', 'Башня M1', 'catalog/offices/mnyovniki-1-2', '617', 'Башня M1')
_stone(188, '01', 'STONE Мневники II', 'Башня M2.1', 'catalog/offices/mnyovniki-1-2', '617', 'Башня M2.1')
_stone(188, '02', 'STONE Мневники II', 'Башня M2.2', 'catalog/offices/mnyovniki-1-2', '617', 'M2.2')
_stone(189, '01', 'STONE Мневники III', 'Башня M3.1', 'catalog/offices/mnyovniki-3', '616', 'Башня M3.1')
_stone(189, '02', 'STONE Мневники III', 'Башня M3.2', 'catalog/offices/mnyovniki-3', '616', 'Башня M3.2')
_stone(192, '01', 'STONE Римская', 'Башня R1', 'catalog/offices/rimskaya', '13', 'Башня R1')
_stone(192, '02', 'STONE Римская', 'Башня R2', 'catalog/offices/rimskaya', '13', 'Башня R2')
_stone(197, '01', 'STONE Ходынка II', 'Башня G1', 'catalog/offices/khodyinka-2', '7,583', 'Башня G1')
_stone(197, '02', 'STONE Ходынка II', 'Башня G2', 'catalog/offices/khodyinka-2', '7,583', 'G2')
_stone(197, '03', 'STONE Ходынка II', 'Башня G3', 'catalog/offices/khodyinka-2', '7,583', 'Башня G3')
_stone(258, '01', 'STONE SKY Ходынка IV', 'Небоскреб F1', 'catalog/offices/sky-khodyinka', '7210', 'Небоскреб F1')
_stone(258, '02', 'STONE SKY Ходынка IV', 'Камерная башня F2', 'catalog/offices/sky-khodyinka', '7210', 'Камерная башня F2')
_stone(562, '01', 'STONE Towers', 'Tower D', 'commercial/tower-d', '36,7106,7066', 'Tower D',
       stone_direction='1,4,3', stone_offices_only=True)
_stone(562, '02', 'STONE Towers', 'Башня C', 'catalog/offices', '2', 'Башня C')
_stone(283, '01', 'STONE Tower E', 'Tower E', 'commercial/tower-e', '7139', 'Tower E', stone_direction='1,4,3')
_stone(289, '01', 'STONE Савеловская 2', 'Башня C1', 'catalog/offices/savelovskaya2', '7177,7216', 'Башня C1')
_stone(289, '02', 'STONE Савеловская 2', 'Башня C2', 'commercial/savelovskaya2c2', '7216', 'C2')
_stone(194, '01', 'STONE Савеловская', 'Башня 1', 'catalog/offices/savelovskaya', '1,7065', 'Башня 1')
_stone(200, '01', 'STONE Ходынка 3', 'Офисное здание J (целиком)', 'catalog/offices/hodinka3/j',
       '7211', 'J', stone_whole='J', stone_offices_only=True)
_stone(877, '01', 'STONE Белорусская 2', 'Здание целиком', 'commercial/belorusskaya2', '7215', '',
       stone_whole='Белорусская 2', developer='STONE')

# --- Upside Останкино: Hydra commerce
_UO = 'https://upside-ostankino.ru'
add('upside_offices', 253, '02', 'Upside Останкино', 'Корпус 2', 'https://upside.ru/ofisy/',
    upside_code='ostankino', upside_building='korpus-2', developer='Upside Development')
add('hydra_commerce', 253, '01', 'Upside Останкино', 'Корпус 1', _UO + '/plans', page=_UO + '/plans', hc_whole='1')

# --- Level (business.level.ru), Мираполис (API gk-osnova), Twist
add('level', 144, '01', 'Level Воронцовская', 'Корпус 1', 'https://business.level.ru/filter/?project=wv', level_project='wv')
add('level', 267, '01', 'Level Нижегородская', 'Корпус 1', 'https://business.level.ru/filter/?project=wn&category=office', level_project='wn')
add('level', 146, '01', 'Level Южнопортовая', 'Стилобат', 'https://business.level.ru/southport/office/13-N9', level_project='southport')
add('mirapolis', 284, '01', 'Мираполис', 'Мираполис', 'https://mirapolis.city/offices', mir_project=12)
add('twist', 205, '01', 'Twist', 'Корпус 1', 'https://twist-office.ru/vybor-pomeshcheniya/')

# --- Forma (workplace.forma.ru): Next.js, лоты в __NEXT_DATA__
_FM = 'https://workplace.forma.ru/list?projects='
add('forma', 132, '01', 'Jenga', 'Jenga', _FM + '2194', forma_project=2194)
add('forma', 139, '01', 'Lakes 2', 'Корпус 1', _FM + '2227', forma_project=2227)
add('forma', 141, '01', 'Lavin', 'Корпус 1', _FM + '2125', forma_project=2125)
add('forma', 153, '01', 'Mount', 'Маунт', _FM + '2178', forma_project=2178)
add('forma', 214, '01', 'Минто (бывший — Workplace Волоколамское)', 'Корпус 1', _FM + '2079', forma_project=2079)
add('forma', 247, '01', 'Технопарк Густав', 'Корпус 1', _FM + '2120', forma_project=2120)
add('forma', 861, '01', 'Сплит', 'Корпус 1', _FM + '2144', forma_project=2144)
# Источники Q4 2026 (локальные ID с 863). Реставрация «Изофабрики» оставлена для сверки.
add('forma', 863, '01', 'Изофабрика (Forma Workplace)', 'Корпус 2', _FM + '2526',
    forma_project=2526, developer='Forma', research_only=True)
add('manual_csv', 864, '01', 'Риплейс (Страна.Офисы, Рижская)', 'Башня А', 'https://strana.com/msk/offices/premium/', manual_file='strana/riplace.csv', manual_expected=29, developer='Страна Девелопмент',
    manual_note='внесено вручную со снимка каталога 10.11.2026 (strana.com закрыт для скриптов): сверить')
add('afi_vorontsovsky', 106, '01', 'AFI Парк Воронцовский', 'Офисный корпус', 'https://afi-development.com/project/bc-afi-park')

add('sminex_luzhnetskiy', 865, '01', 'Лужнецкий (Sminex)', 'Лужнецкий', 'https://www.sminex.com/podbor-nedvizhimosti?type=commercial&profiles=office', sminex_project='Лужнецкий', developer='Sminex')
add('sminex_cards', 270, '01', 'Мануфактура XIX', 'Мануфактура XIX', 'https://www.sminex.com/manufaktura/office', sminex_project='Мануфактура XIX')

# --- Krost (krost.ru)
add('krost', 155, '01', 'Nevsky Plaza', 'Башня Север', 'https://krost.ru/commercial/objects/988', krost_building=52)

# --- Profitbase-виджеты: Рублёво Бизнес-Парк (pb1988), WW Group (pb15020)
add('profitbase', 244, '01', 'Рублево Бизнес-Парк', 'Башня А', 'https://rb-park.ru/', pb_domain='pb1988.profitbase.ru', pb_referer='https://rb-park.ru', pb_house=105658)
add('profitbase', 244, '02', 'Рублево Бизнес-Парк', 'Башня B', 'https://rb-park.ru/', pb_domain='pb1988.profitbase.ru', pb_referer='https://rb-park.ru', pb_house=133690)
add('profitbase', 230, '01', 'ВАРСТ', 'ВАРСТ', 'https://wwgroup.ru/varst', pb_domain='pb15020.profitbase.ru', pb_referer='https://wwgroup.ru', pb_house=145922)
add('sezar_city4', 245, '01', 'Сити-4', 'Блок Б', 'https://sezar-group.ru/commercial?project=city4', city4_block='Б', developer='Sezar Group')
add('omni_tower', 161, '01', 'Omni Tower', 'Omni Tower', 'https://omnitower.moscow/offices/', developer='Sense')
add('profitbase', 862, '01', 'Каминский', 'Каминский', 'https://wwgroup.ru/kaminskiy', pb_domain='pb15020.profitbase.ru', pb_referer='https://wwgroup.ru', pb_house=156593)

# --- Upside Кунцево (Bitrix API)
add('upside_business', 138, '01', 'Upside Кунцево', 'Корпус 1', 'https://www.upside-business.ru/list/', ub_building='korpus-1')
add('upside_business', 138, '02', 'Upside Кунцево', 'Корпус 2', 'https://www.upside-business.ru/list/', ub_building='korpus-2')

# --- STONE: корпуса, по которым в снимке не было вызова /api/lots (ID проектов из /api/projects; названия корпусов сверить по первому запуску)
_stone(196, '01', 'STONE Ходынка I', 'Башня H1', 'catalog/offices/khodyinka-1', '7172,1171', 'Башня H1')
_stone(196, '02', 'STONE Ходынка I', 'Башня H2', 'catalog/offices/khodyinka-1', '7172,1171', 'Башня H2')
_stone(196, '03', 'STONE Ходынка I', 'Башня H3', 'catalog/offices/khodyinka-1', '7172,1171', 'Башня H3')
_stone(194, '02', 'STONE Савеловская', 'Башня 2', 'catalog/offices/savelovskaya', '1,7065', 'Башня 2')

# --- Upside Ямская
add('upside_offices', 208, '01', 'Upside Ямская', 'Корпус 1', 'https://upside.ru/ofisy/',
    upside_code='yamskaya', upside_building='yamskaya-9', developer='Upside Development')

for sub, house in (('01', 'Альфа'), ('02', 'Бета')):
    add('upside_tech', 254, sub, 'Upside Tech Сколково', f'Корпус {house}',
        'https://upside.ru/podbor-nedvizhimosti/tekhnoparki/?projects=upside-tech',
        upside_tech_building=f'Корпус {house}', developer='Upside Development')

# --- платформа Monique/Ida: KORP, РЕ:ПОРТ (карточки отрисовывает скрипт; догрузка кнопкой «Показать ещё»)
add('monique_korp', 251, '01', 'KORP. Молодежная', 'Корпус 1', 'https://korp-akvilon.ru/commercial')
add('korp_nagatinskaya', 878, '01', 'КОРП.Нагатинская', 'П1, 1-я очередь',
    'https://korp-akvilon.ru/commercial/nagatinskaya', developer='Аквилон')
add('monique', 288, '01', 'БЦ «РЕ:ПОРТ»', 'РЕ:ПОРТ', 'https://plus.dev/commercial',
    monique_project='Бизнес-центр РЕ:ПОРТ')
add('monique', 269, '01', 'DIUS', 'Корпус 0', 'https://dius-mfk.ru/commercial')
add('monique', 280, '01', 'Поле', 'Поле', 'https://pole-office.moscow/commercial',
    monique_office_gallery='https://pole-office.moscow/')

# --- Корпуса без лотов в продаже (ручная отметка с датой проверки, см. sites/sold_out.py)
add('sold_out', 170, '01', 'Plaza Botanica', 'Корпус 1', 'https://pioneer.ru/commercial-offices?projectsType=offices&project=botanica',
    sold_out_note='распродан: на pioneer.ru 0 предложений, проекта нет в списке (проверено 11.11.2026, подтверждено пользователем)')

# --- Пионер (pioneer.ru/commercial-offices): виртуализированный список, прокрутка и сбор по data-id (sites/pioneer.py).
# ОПУС собирается отдельно (hydra, opus-bc.ru); Норд Гейта на карте Q3 нет, номер 866 присвоен здесь
_PI = 'https://pioneer.ru/commercial-offices?projectsType=offices'
add('pioneer', 274, '05', 'Останкино (К6)', 'К6', _PI, pioneer_project='Ostankino business park', pioneer_corpus=6)
add('pioneer', 866, '01', 'Норд Гейт', 'Корпус 1', _PI, pioneer_project='НОРД ГЕЙТ', pioneer_corpus=1, developer='Пионер')

add('sold_out', 293, '01', 'Мнёвники от Гранель', 'Офисное здание', 'https://granelle.ru/offices/',
    sold_out_note='нет в продаже: страница проекта на granelle.ru отдаёт 404, в списке офисов Гранели только Звенигородская и Павелецкая (проверено 11.11.2026, пользователем не подтверждено)')

# --- Roomfi: агрегатор, берём только объявления «от собственника» там, где сайт застройщика не читается (sites/roomfi.py)
add('qoob', 171, '01', 'QOOB', 'Корпус Q', 'https://d-a.ru/projects/offices/qoob/choose/', qoob_building='Q', developer='Dominanta')
add('qoob', 171, '02', 'QOOB', 'Корпус B', 'https://d-a.ru/projects/offices/qoob/choose/', qoob_building='B', developer='Dominanta')

# --- MR Group: сайт за проверкой на бота, список лотов человек выгружает из браузера (manual/mr-group/*.json), см. sites/mr_api.py
# (старый разбор сохранённых html-страниц остался в sites/mr_manual.py)
_MR = 'https://www.mr-group.ru/offices/pomeshcheniya/'
add('mr_api', 117, '01', 'Bell', 'Bell', _MR, mr_project='BELL')
add('mr_api', 129, '02', 'iCITY (Space)', 'Space Tower', _MR, mr_project='iCITY')
add('mr_api', 134, '02', 'Jois', 'MAST', _MR, mr_project='JOIS')
add('mr_api', 152, '01', 'Mind', 'Корпус 1', _MR, mr_project='MIND')
add('mr_api', 164, '01', 'One Tower', 'Башня One', _MR, mr_project='ONE')
add('mr_api', 204, '01', 'Top Tower', 'CITY 2', _MR, mr_project='TOP TOWER')
add('mr_api', 261, '01', 'Set', 'К1', _MR, mr_project='СЕТ', mr_building='Башня К1')
add('mr_api', 261, '02', 'Set', 'К2', _MR, mr_project='СЕТ', mr_building='Башня К2')
add('mr_api', 263, '02', 'Cityzen', 'Башня Б', _MR, mr_project='CITYZEN', mr_building='Cityzen корпус Б')   # Башни А в каталоге MR пока нет

# --- Light City (список в HTML)
add('lightcity', 147, '01', 'Light City', 'Корпус 1', 'https://lightcity.moscow/catalog')

# --- Solo (Glincom): SVG-планы этажей + ajax-фрагмент лота
add('glincom', 175, '01', 'Solo', 'Корпус 1', 'https://glincom.com/solo-office/plans/')

# --- AFI2B Сиреневый парк (ajax-фрагмент по этажам)
add('afi2b', 108, '01', 'AFI2B Tagilskaya', 'Бизнес-центр «Сиреневый парк» (АФИ2B Тагильская)', 'https://bc-sirenevyj-park.ru/')
# Руновский 14: сайт ziggurat.group недоступен без VPN, лоты внесены вручную по скриншоту (13.11.2026). Вернуть на парсер, когда будет VPN.
add('runovsky_catalog', 265, '01', 'Руновский 14', 'Руновский 14', 'https://runovsky14.ru/')

# Проверено 02.12.2026 по официальным каталогам и сообщениям о старте продаж.
# 867–869 — локальные ID парсера до включения проектов в общий кодификатор.
_stone(867, '01', 'STONE Парк Победы', 'Башня N1', 'commercial/park-pobedy', '7213', 'Башня N1', developer='STONE')
_stone(867, '02', 'STONE Парк Победы', 'Башня N2', 'commercial/park-pobedy', '7213', 'Башня N2', developer='STONE')
_stone(868, '01', 'STONE Кунцевская', 'Башня MD1', 'commercial/kuntsevskaya', '7217', 'Башня MD1', developer='STONE')
_stone(868, '02', 'STONE Кунцевская', 'Башня MD2', 'commercial/kuntsevskaya', '7217', 'Башня MD2', developer='STONE')
add('eon', 765, '01', 'Прайм Лайф Варшавская (ЭОН)', 'Корпус 1', 'https://eon-bc.ru/catalog/', eon_building='1', developer='Прайм Лайф')
add('eon', 765, '02', 'Прайм Лайф Варшавская (ЭОН)', 'Корпус 2', 'https://eon-bc.ru/catalog/', eon_building='2', developer='Прайм Лайф')
add('mr_price_pdf', 869, '01', 'Башня Слава', 'Башня Слава', 'https://t.me/mrgroupoffice/1878',
    mr_public_folder='https://disk.yandex.ru/d/0G_R7KBIBRT47w', developer='MR Group')

add('ssk', 236, '01', 'Сити Строгино', 'МФК Сити Строгино',
    'https://sskuban.ru/msk/lots?projects=%D0%A1%D0%B8%D1%82%D0%B8%20%D0%A1%D1%82%D1%80%D0%BE%D0%B3%D0%B8%D0%BD%D0%BE',
    developer='ССК', ssk_city=22, ssk_project='Сити Строгино', ssk_project_id=128)
add('forma_building', 141, '02', 'Lavin', 'Лавин² — вторая очередь',
    'https://workplace.forma.ru/projects/lavin%C2%B2', developer='Forma', forma_slug='lavin²')
add('forma_building', 273, '01', 'Плэйн', 'Здание целиком',
    'https://workplace.forma.ru/projects/plane', developer='Forma', forma_slug='plane')

# Проекты редевелопмента TPI вне исходного свода. 870–872 — локальные ID для сверки.
add('tpi', 870, '01', 'МФК ГАЛО', 'Алтуфьевское шоссе, 35к1', 'https://mfc-halo.ru/',
    developer='TPI Company', tpi_project=173, research_only=True)
# БЦ «Смола», Смольная, 2 — вторичная продажа здания 1987 года.
# Исключён из выборки первичного предложения.
add('tpi', 872, '01', 'МФК СОЮЗ', 'Переведеновский переулок, 13с18', 'https://mfc-souz.ru/',
    developer='TPI Company', tpi_project=134, research_only=True)

# Один проект, две башни и общий стилобат. SubID 02 и 03 — локальные.
for sub, section, tower in (('01', 'Башня А', 'А'), ('02', 'Башня Б', 'Б'), ('03', 'Общий стилобат', 'СТ')):
    add('enthusiast', 264, sub, 'Энтузиаст', section, 'https://bc-enthusiast.ru/',
        enthusiast_tower=tower, shared_section=tower == 'СТ', developer='СЗ «Объект Гарант»')

# Новый офисный корпус в составе проекта «Тишинский бульвар»; ID локальный, корпус не отдельный проект.
add('sminex_tishinskiy', 873, '01', 'Тишинский бульвар', 'Офисный особняк К5С2',
    'https://sminex.com/tishinskiy-b/office-mansion/podbor-nedvizhimosti-visual',
    sminex_project='Тишинский бульвар', developer='Sminex')

# Бронирование подтверждено публикацией. До появления карточек проверяем каталог отдельно.
add('upside_grande', 154, '01', 'Upside Гранде', 'Проект на Ленинградском',
    'https://upside.ru/podbor-nedvizhimosti/ofisy/', developer='Upside Development', research_only=True)

add('valtri', 209, '01', 'Валтри', 'Валтри', 'https://valtri.moscow/offices', developer='ESVE GROUP')
add('noon', 159, '01', 'NOON', 'НУН', 'https://d-a.ru/projects/offices/noon/choose/#/list/offices',
    developer='Dominanta')
add('raila', 173, '01', 'Rail.A', 'Корпус 1', 'https://raila.ru/params')
add('emotion', 262, '01', 'Emotion', 'Корпус 1, секция 3', 'https://gk-osnova.ru/emotion/office-premises')
add('ryabov', 220, '01', 'Башня Рябов', 'Башня Рябов', 'https://sales.tovarishestvo.com/')
for sub in ('01', '02', '03'):
    add('peredelkino_park', 221, sub, 'Бизнес-парк Переделкино', 'Корпус ' + str(int(sub)),
        'https://peredelkino-park.ru/vizualnyj-vybor/building-' + str(int(sub)))
