"""
Собирает публичный артефакт сайта в _site/ — то, что нужно карте для работы
по прямой ссылке без авторизации, плюс (по прямой просьбе пользователя,
2026-07-30) classifier.html и все QA/аудит .md и .json файлы — их снова
можно открыть по ссылке. НЕ копирует: SECURITY_AUDIT.md (сам документ
перечисляет непочиненные риски — публиковать такой список не стоит),
scripts/, tests/, сырые .xlsx/.gpkg, .bat, .claude/, .github/.

Используется workflow'ом .github/workflows/deploy.yml вместо публикации
всего репозитория (path: '.'). Можно запускать и локально для проверки
перед пушем:

    python scripts/build_public_site.py

Тогда _site/ можно поднять локально (например `python -m http.server`
из _site/) и убедиться, что карта и classifier.html работают.
"""
import json
import os
import re
import shutil
import subprocess
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(REPO_ROOT, "_site")

# Поля building_dates.json, которые реально использует карта.
# "source"/"last_checked" — внутренние QA-заметки, в паблик не идут
# (это про одно поле одного файла данных, отдельно от вопроса про
# classifier.html/QA-документы ниже — пользователь про это не просил).
BUILDING_DATES_PUBLIC_FIELDS = {
    "construction_start_q", "start_q", "commission_q", "commission_year", "stage", "stage_as_of",
}

# Регексы имён файлов в data/, которые нужны карте (см. index.html: QUARTERS,
# LAYER_CFG, fetchJSON('data/building_dates.json'), <img src="data/nf_group_logo.png">)
# плюс data/all_projects_layer.json — читает codifier.html (см. ниже).
DATA_ALLOW_PATTERNS = [
    re.compile(r"^project_geo_anchors\.json$"),
    re.compile(r"^site_only_pairs\.json$"),
    re.compile(r"^building_floors\.json$"),
    re.compile(r"^site_unified_classifier\.json$"),
    re.compile(r"^project_review_202612\.json$"),
    re.compile(r"^parser_health\.json$"),
    re.compile(r"^buildings_\d{6}\.json$"),
    re.compile(r"^lots_\d{6}\.json$"),
    re.compile(r"^rent_lots_\d{6}\.json$"),
    re.compile(r"^coworking_\d{6}\.json$"),
    re.compile(r"^.+\.geojson$"),
    re.compile(r"^nf_group_logo\.png$"),
    re.compile(r"^all_projects_layer\.json$"),
    # Слой «Все офисные проекты — свод» (index.html). Публикуется наравне с
    # продажей/арендой/коворкингами по прямому решению пользователя 2026-08-05.
    # В отличие от all_projects_layer.json поля public_visibility здесь нет —
    # файл публикуется целиком, включая записи с «Низкий» уровнем доверия
    # (анонсы/СМИ). В UI они по умолчанию скрыты и помечены «требуют проверки».
    re.compile(r"^future_projects\.json$"),
    # unified-реестр классификатора (classifier.html), добавлен 2026-08-27 —
    # без этого паттерна classifier.html на публичном сайте грузится, но
    # fetch за данными получает 404 (файл не копировался в _site/data/).
    re.compile(r"^unified_classifier_audited.*\.json$"),
    # Вкладка "БЦ 2ГИС" в codifier.html (добавлена 2026-09-23) — без паттерна
    # файл не копируется в _site/data/, и вкладка на проде грузится с 0 строк.
    re.compile(r"^bc_2gis.*\.json$"),
    re.compile(r"^mosprimeoffice_bc.*\.json$"),
    re.compile(r"^bc_base_classes.*\.json$"),
    re.compile(r"^bc_crm.*\.json$"),
]

# Корневые файлы, которые тоже публикуются по прямой просьбе пользователя
# (classifier.html + все QA/аудит .md и .json). SECURITY_AUDIT.md намеренно
# не в списке — см. docstring выше. codifier.html добавлен 2026-07-31 (по
# просьбе пользователя — таблицы должны открываться по прямой ссылке, не
# только локально) — не содержит внутренних QA-заметок, безопасно публиковать
# как есть, без строк/трансформаций (в отличие от building_dates.json ниже).
ROOT_ALLOW_PATTERNS = [
    re.compile(r"^lot-history\.html$"),
    re.compile(r"^classifier\.html$"),
    re.compile(r"^classifier_legacy.*\.html$"),
    re.compile(r"^codifier\.html$"),
    re.compile(r"^analytics\.html$"),
    re.compile(r"^run-analytics\.js$"),
    re.compile(r"^market-quality\.html$"),
    re.compile(r"^.+\.md$"),
    re.compile(r"^qa_.+\.json$"),
    re.compile(r"^classifier_audit_baseline.*\.json$"),
    # favicon.svg — все 4 HTML-страницы ссылаются на него по относительному
    # пути (<link rel="icon" href="favicon.svg">); без этого паттерна файл
    # не копируется в _site/ и вкладка браузера отдаёт 404 на проде.
    re.compile(r"^favicon\.svg$"),
    re.compile(r"^yandex-logo-ru\.svg$"),
]
ROOT_DENY_NAMES = {"SECURITY_AUDIT.md"}


def clean_dir(path):
    # На Windows/OneDrive удаление сразу после предыдущего запуска иногда
    # падает с PermissionError из-за файлового индексатора/синхронизации —
    # не проблема самого скрипта (в CI на ubuntu-latest такого нет), просто
    # даём пару попыток с паузой для локальной разработки.
    import time
    if os.path.exists(path):
        for attempt in range(5):
            try:
                shutil.rmtree(path)
                break
            except PermissionError:
                if attempt == 4:
                    raise
                time.sleep(0.5)
    os.makedirs(path, exist_ok=True)


def build_index_html():
    # classifier.html теперь тоже публикуется (см. ROOT_ALLOW_PATTERNS), поэтому
    # ссылка на него в index.html больше не вырезается — иначе получилось бы,
    # что страница доступна по прямому URL, но кнопки на неё нигде нет.
    shutil.copy2(os.path.join(REPO_ROOT, "index.html"), os.path.join(OUT_DIR, "index.html"))


def build_map_config():
    # Tiles API keys used by browsers are visible to visitors. Restrict the
    # deployment key to the site's HTTP Referer in the Yandex console.
    config = {"yandexTilesKey": os.environ.get("YANDEX_TILES_API_KEY", "").strip()}
    payload = json.dumps(config, ensure_ascii=True).replace("<", "\\u003c")
    with open(os.path.join(OUT_DIR, "map-config.js"), "w", encoding="utf-8") as f:
        f.write("window.officeMapConfig = Object.freeze(" + payload + ");\n")


def build_root_files():
    copied = []
    for name in sorted(os.listdir(REPO_ROOT)):
        full = os.path.join(REPO_ROOT, name)
        if not os.path.isfile(full) or name in ROOT_DENY_NAMES:
            continue
        if any(p.match(name) for p in ROOT_ALLOW_PATTERNS):
            shutil.copy2(full, os.path.join(OUT_DIR, name))
            copied.append(name)
    print(f"  корень: скопировано {len(copied)} файлов (classifier.html + QA .md/.json): {', '.join(copied)}")


def build_data_dir():
    src_data = os.path.join(REPO_ROOT, "data")
    out_data = os.path.join(OUT_DIR, "data")
    os.makedirs(out_data, exist_ok=True)
    copied = 0
    for name in sorted(os.listdir(src_data)):
        if name == "all_projects_layer.json":
            continue  # копируется отдельно, с фильтром по public_visibility — см. ниже
        if any(p.match(name) for p in DATA_ALLOW_PATTERNS):
            shutil.copy2(os.path.join(src_data, name), os.path.join(out_data, name))
            copied += 1
    print(f"  data/: скопировано {copied} файлов (geojson + квартальные json + логотип)")
    # Only the sanitized exports are published. Raw SQLite and logs stay on the runner.
    history = os.path.join(src_data, "lot_history")
    if os.path.isdir(history):
        for folder, pattern in (("", r"^(index|state)\.json$"), ("events", r"^\d{4}-\d{2}\.json$"),
                                ("runs", r"^\d{4}-\d{2}\.json$"),
                                ("series", r"^(index|\d{4}-\d{2})\.json$")):
            src = os.path.join(history, folder)
            if not os.path.isdir(src):
                continue
            dest = os.path.join(out_data, "lot_history", folder)
            os.makedirs(dest, exist_ok=True)
            for name in os.listdir(src):
                if re.fullmatch(pattern, name) and os.path.isfile(os.path.join(src, name)):
                    shutil.copy2(os.path.join(src, name), os.path.join(dest, name))

    # data/qa/ — контрольные цифры (Golden File reference), которые читает
    # вкладка "Golden File" в codifier.html. Не внутренние QA-заметки про
    # процесс, а публикуемый контрольный отчёт — копируем как есть.
    src_qa = os.path.join(src_data, "qa")
    if os.path.isdir(src_qa):
        out_qa = os.path.join(out_data, "qa")
        os.makedirs(out_qa, exist_ok=True)
        qa_copied = 0
        for name in sorted(os.listdir(src_qa)):
            if name.endswith(".json"):
                shutil.copy2(os.path.join(src_qa, name), os.path.join(out_qa, name))
                qa_copied += 1
        print(f"  data/qa/: скопировано {qa_copied} файлов (Golden File reference)")

    # all_projects_layer.json — только public_visibility='public'. Сейчас (2026-07-31)
    # все 277 записей публичные, но фильтр защищает на будущее: если реестр
    # пополнится внешними/неподтверждёнными Remain-кандидатами с
    # public_visibility='internal_only', они не должны утечь в сыром JSON,
    # даже если UI codifier.html их не показывает.
    src_registry = os.path.join(src_data, "all_projects_layer.json")
    if os.path.exists(src_registry):
        with open(src_registry, encoding="utf-8") as f:
            records = json.load(f)
        public_records = [r for r in records if r.get("public_visibility") == "public"]
        with open(os.path.join(out_data, "all_projects_layer.json"), "w", encoding="utf-8") as f:
            json.dump(public_records, f, ensure_ascii=False)
        hidden = len(records) - len(public_records)
        print(f"  data/all_projects_layer.json: {len(public_records)} публичных записей"
              + (f" ({hidden} internal_only скрыто)" if hidden else ""))

    # building_dates.json — с транформацией, без source/last_checked
    src_bd = os.path.join(src_data, "building_dates.json")
    if os.path.exists(src_bd):
        with open(src_bd, encoding="utf-8") as f:
            raw = json.load(f)
        cleaned = {
            k: {fk: fv for fk, fv in v.items() if fk in BUILDING_DATES_PUBLIC_FIELDS}
            for k, v in raw.items()
        }
        with open(os.path.join(out_data, "building_dates.json"), "w", encoding="utf-8") as f:
            json.dump(cleaned, f, ensure_ascii=False)
        print(f"  data/building_dates.json: {len(cleaned)} записей, поля source/last_checked удалены")


def build_vendor_dir():
    # Leaflet/Chart.js/xlsx/Montserrat были локализованы (перестали грузиться
    # с unpkg/jsdelivr/fonts.googleapis.com) и лежат в vendor/, на который все
    # 4 HTML-страницы ссылаются относительными путями (vendor/leaflet/leaflet.js
    # и т.п.). До этой функции сборка его не копировала вообще — на проде
    # (GitHub Pages) все vendor/* отдавали 404, и вся карта не работала
    # ("L is not defined", т.к. Leaflet не успевал загрузиться). Обнаружено
    # 2026-08-31 при проверке живого сайта.
    src_vendor = os.path.join(REPO_ROOT, "vendor")
    if not os.path.isdir(src_vendor):
        print("  vendor/: директория не найдена, пропущено")
        return
    out_vendor = os.path.join(OUT_DIR, "vendor")
    shutil.copytree(src_vendor, out_vendor)
    file_count = sum(len(files) for _, _, files in os.walk(out_vendor))
    print(f"  vendor/: скопировано {file_count} файлов (Leaflet, Chart.js, xlsx, шрифты)")


def build_robots_txt():
    # По просьбе пользователя (2026-07-30): сайт должен быть сложно найти без
    # точной ссылки — поисковики не должны его индексировать вообще.
    # Основная защита — <meta name="robots" content="noindex, nofollow">
    # в index.html (работает даже если краулер проигнорирует robots.txt);
    # это — вторая линия, явный запрет на обход.
    with open(os.path.join(OUT_DIR, "robots.txt"), "w", encoding="utf-8") as f:
        f.write("User-agent: *\nDisallow: /\n")


def main():
    # Rebuild the shared identity data before copying the public site.
    for script in ("build_project_identity_crosswalk.py", "build_site_classifier.py"):
        subprocess.run([sys.executable, os.path.join(REPO_ROOT, "scripts", script)], check=True)
    clean_dir(OUT_DIR)
    build_index_html()
    build_map_config()
    build_data_dir()
    subprocess.run([sys.executable, os.path.join(REPO_ROOT, "scripts", "build_site_only_pairs.py"),
                    "--output", os.path.join(OUT_DIR, "data", "site_only_pairs.json")], check=True)
    subprocess.run([sys.executable, os.path.join(REPO_ROOT, "scripts", "build_market_quality.py"),
                    "--output", os.path.join(OUT_DIR, "data", "market_quality.json")], check=True)
    build_root_files()
    build_vendor_dir()
    build_robots_txt()

    # Явный список того, что НЕ попало в сборку, для наглядности при проверке.
    excluded = [
        "SECURITY_AUDIT.md (сам документ описывает непочиненные риски)",
        "scripts/ (кроме этого сборочного скрипта, он не копируется тоже)",
        "tests/", "*.xlsx", "*.gpkg", "*.bat", ".claude/", ".github/",
    ]
    print("\nНЕ включено в _site/ (осталось только в репозитории):")
    for e in excluded:
        print(f"  - {e}")
    print(f"\nГотово: {OUT_DIR}")


if __name__ == "__main__":
    main()
