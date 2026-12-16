"""Export the Q4 source review without treating missing values as verified."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def read(name):
    return json.loads((DATA / name).read_text(encoding="utf-8-sig"))


def escape(value):
    return str(value if value is not None else "—").replace("|", "\\|").replace("\n", " ")


def main():
    rows = read("site_unified_classifier.json")["records"]
    q4 = read("buildings_202612.json")
    keys = {(str(r.get("canonical_project_id")), str(r.get("subid")))
            for r in q4 if not r.get("identity_review")}
    selected = [r for r in rows if (str(r.get("canonical_project_id")), str(r.get("subid"))) in keys]
    lines = [
        "# Проверка источников Q4 2026", "",
        "Проверка ссылок и отдельных полей не подтверждает все характеристики корпуса. "
        "Пустые значения оставлены там, где площадь или класс не удалось установить. "
        "Площади проекта не суммируются по корпусам. Источники брокеров и отраслевых изданий "
        "отмечены в примечаниях. Класс Prime требует отдельного согласования.", "",
        "| ID корпуса | Объект | Класс | Статус класса | GBA, м² | GLA, м² | Офисы корпуса, м² | Всего проект, м² | Офисы проекта, м² | Примечание и источники |",
        "|---|---|---|---|---:|---:|---:|---:|---:|---|",
    ]
    for r in selected:
        links = " ".join(f"[{i + 1}]({url})" for i, url in enumerate(r.get("review_sources") or []))
        note = " ".join(filter(None, [r.get("review_reason"), links]))
        values = [r.get("canonical_building_id"), r.get("name"), r.get("cls"),
                  r.get("class_review_status"), r.get("gba"), r.get("gla"), r.get("office_area"),
                  r.get("project_total_area"), r.get("project_office_area"), note]
        lines.append("| " + " | ".join(map(escape, values)) + " |")
    out = ROOT / "outputs" / "site_source_review_Q4.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Q4 records: {len(selected)}; report: {out}")


if __name__ == "__main__":
    main()
