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
    projects = {str(r["canonical_project_id"]) for r in selected}
    def populated(field):
        return [r for r in selected if isinstance(r.get(field), (int, float)) and r[field] > 0]
    project_gla = {str(r["canonical_project_id"]) for r in populated("project_gla")}
    lines = [
        "# Проверка источников Q4 2026", "",
        "Проверка ссылок и отдельных полей не подтверждает все характеристики корпуса. "
        "Пустые значения оставлены там, где площадь или класс не удалось установить. "
        "Площади проекта не суммируются по корпусам. Источники брокеров и отраслевых изданий "
        "отмечены в примечаниях. Класс Prime требует отдельного согласования.", "",
        f"В выборке {len(projects)} проектов, {len(selected)} корпусов. GLA корпуса заполнена у {len(populated('gla'))}, "
        f"площадь офисов корпуса у {len(populated('office_area'))}. GLA проекта указана для {len(project_gla)} проектов. "
        "GLA может включать торговые площади. Показатели проекта нельзя суммировать по строкам корпусов.", "",
        "| ID корпуса | Объект | Класс | Статус класса | GBA, м² | GLA корпуса, м² | Офисы корпуса, м² | Всего проект, м² | Офисы проекта, м² | GLA проекта, м² | Примечание и источники |",
        "|---|---|---|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for r in selected:
        links = " ".join(f"[{i + 1}]({url})" for i, url in enumerate(r.get("review_sources") or []))
        note = " ".join(filter(None, [r.get("review_reason"), links]))
        values = [r.get("canonical_building_id"), r.get("name"), r.get("cls"),
                  r.get("class_review_status"), r.get("gba"), r.get("gla"), r.get("office_area"),
                  r.get("project_total_area"), r.get("project_office_area"), r.get("project_gla"), note]
        lines.append("| " + " | ".join(map(escape, values)) + " |")
    out = ROOT / "outputs" / "site_source_review_Q4.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Q4 records: {len(selected)}; report: {out}")


if __name__ == "__main__":
    main()
