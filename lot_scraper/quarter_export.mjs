import fs from "node:fs/promises";
import { createRequire } from "node:module";
import path from "node:path";
import { pathToFileURL } from "node:url";

const runtimeModules = process.env.Q4_BUNDLED_NODE_MODULES;
const importLocation = runtimeModules
  ? pathToFileURL(createRequire(path.join(runtimeModules, "..", "quarter-export.cjs")).resolve("@oai/artifact-tool")).href
  : "@oai/artifact-tool";
const { SpreadsheetFile, Workbook } = await import(importLocation);

const [input, output, preview] = process.argv.slice(2);
const data = JSON.parse(await fs.readFile(input, "utf8"));
const asOf = data.as_of.split("-").reverse().join(".");
const workbook = Workbook.create();
const buildings = data.buildings ? workbook.worksheets.add("ЗДАНИЯ Q4") : null;
let summary = buildings ? null : workbook.worksheets.add("Срез Q4");
const sale = workbook.worksheets.add("Продажа Q4");
const built = buildings ? workbook.worksheets.add("Предложение в построенных") : null;
const unpriced = buildings ? workbook.worksheets.add("Лоты без цен") : null;
const comparison = workbook.worksheets.add("Сопоставление с Q3");
const corpora = workbook.worksheets.add(buildings ? "Сравнение по корпусам" : "Корпуса");
const markets = buildings ? workbook.worksheets.add("Рынок по территориям") : null;
const developers = buildings && data.developers ? workbook.worksheets.add("Рынок по девелоперам") : null;
const terraces = buildings ? workbook.worksheets.add("Террасы") : null;
summary ??= workbook.worksheets.add("Срез Q4");

const headerColor = "#203950";
const light = "#E6EEF4";
const number = "#,##0";
const area = "#,##0.0";
const date = "dd.mm.yyyy";
const percent = "0.0%";

function table(sheet, headers, rows, widths, formats, name) {
  sheet.showGridLines = false;
  const span = sheet.getRangeByIndexes(0, 0, rows.length + 1, headers.length);
  span.values = [headers, ...rows];
  const excelTable = sheet.tables.add(span.address.split("!").at(-1), true, name);
  excelTable.style = "TableStyleMedium2";
  excelTable.showFilterButton = true;
  const head = sheet.getRangeByIndexes(0, 0, 1, headers.length);
  head.format.fill = headerColor;
  head.format.font = { name: "Calibri", bold: true, color: "#FFFFFF" };
  head.format.wrapText = true;
  head.format.rowHeight = 37;
  head.format.verticalAlignment = "center";
  sheet.freezePanes.freezeRows(1);
  widths.forEach((width, col) => {
    sheet.getCell(0, col).format.columnWidth = width;
  });
  Object.entries(formats).forEach(([col, code]) => {
    if (rows.length) sheet.getRangeByIndexes(1, Number(col), rows.length, 1).setNumberFormat(code);
  });
}

const lotWidths = [10, 10, 20, 25, 32, 25, 13, 9, 40, 13, 11, 17, 19, 17, 17, 17, 17, 29, 15, 10,
  19, 17, 22, 23, 9, 23, 10, 16, 22, 15, 20, 12, 12, 14, 10, 10, 10, 10, 52, 16, 33, 54, 14, 18, 54];
const lotFormats = { 1: "@", 13: area, 14: area, 15: area, 16: area, 18: area, 22: number, 23: number,
  25: number, 26: "0%", 33: date };
if (buildings) lotFormats[43] = area;
table(sale, data.q4_headers, data.q4, lotWidths.slice(0, data.q4_headers.length), lotFormats, "OfficeLotsQ4");

if (buildings) {
  const widths = [10, 11, 24, 31, 24, 9, 31, 16, 14, 39, 18, 17, 17, 23, 16, 19, 16, 15, 17, 20,
    19, 19, 16, 18, 23, 23, 23, 16, 16, 13, 15, 21, 48, 65, 53];
  const formats = { 1: "@", 7: date, 11: area, 12: area, 18: area, 19: number, 20: area, 21: number, 23: area };
  table(buildings, data.building_headers, data.buildings, widths, { ...formats, 27: area, 28: area }, "AllBuildingsQ4");
  buildings.getRange("A1:AI1").format.rowHeight = 46;
  buildings.getRange(`D2:E${data.buildings.length + 1}`).format.wrapText = true;
  const checkColumn = buildings.getRange(`G2:G${data.buildings.length + 1}`);
  checkColumn.format.wrapText = true;
  checkColumn.format.rowHeight = 28;
  for (const [i, row] of data.buildings.entries()) {
    const palette = row[6] === "Нет выгрузки Q4" ? ["#FBE6DB", "#8B3920"]
      : row[6] === "Подтверждённый ноль офисов" ? ["#E7EDF2", "#314B61"]
      : row[6] === "Частичная проверка" || row[6] === "Только сохранённые данные Q4" ? ["#FFF0D0", "#744708"]
      : ["#E6F3E9", "#1F5A39"];
    const status = buildings.getCell(i + 1, 6);
    status.format.fill = palette[0];
    status.format.font = { name: "Calibri", bold: true, color: palette[1] };
  }
  table(built, data.building_headers.slice(0, 24), data.built, widths.slice(0, 24), formats, "ExistingOfficeQ4");
  table(unpriced, data.q4_headers, data.q4.filter((row) => row[39] === "Без цены"), lotWidths, lotFormats, "NoPriceQ4");
  const marketHeaders = ["Проектов", "Корпусов", "Лотов", "Площадь, м²", "Лотов с ценой", "Площадь лотов с ценой, м²",
    "Средневзв. опубликованная цена, ₽/м²", "Лотов без цены"];
  const marketWidths = [38, 13, 13, 13, 18, 15, 22, 25, 17];
  const marketFormats = { 4: area, 6: area, 7: number };
  table(markets, ["Субрынок", ...marketHeaders], data.market, marketWidths, marketFormats, "OfficeMarketQ4");
  if (developers) table(developers, ["Девелопер", ...marketHeaders], data.developers,
    marketWidths, marketFormats, "OfficeDevelopersQ4");
  table(terraces,
    ["ID проекта", "SubID корпуса", "Проект", "Корпус", "ID лота", "Этаж", "Площадь офиса, м²", "Площадь террасы, м²",
      "Цена, ₽", "Дата источника", "Основание", "Ссылка на подтверждение", "Статус"], data.terraces,
    [10, 11, 27, 24, 18, 10, 15, 16, 18, 15, 57, 55, 40], { 1: "@", 6: area, 7: area, 8: number, 9: date },
    "OfficeTerracesQ4");
}
table(comparison, data.comparison_headers, data.comparison, data.comparison_widths,
  { 1: "@", 4: "@", 5: "@", 8: area, 9: area, 12: number, 13: number, 14: percent, 15: date }, "QuarterComparison");
if (data.comparison.length) {
  const labels = comparison.getRangeByIndexes(1, 6, data.comparison.length, 2);
  labels.format.wrapText = true;
  labels.format.rowHeight = 30;
}
table(corpora,
  ["ID проекта", "SubID корпуса", "Проект", "Корпус", "Проверка источника", "Лотов Q3", "Строк Q4",
    "Карточек в дату среза", "Последняя дата", "Пар по ID", "Строк для сверки", "Только в Q4",
    "Не найдено", "Не проверено в Q4", "Исключено при проверке", "Файл", "Замечание источника"], data.corpora,
  [10, 11, 34, 25, 40, 13, 13, 17, 17, 11, 16, 13, 13, 15, 18, 47, 70],
  { 8: date }, "OfficeCorpora");

summary.showGridLines = false;
summary.getRange("A1").format.columnWidth = 45;
summary.getRange("B1").format.columnWidth = 17;
summary.getRange("C1").format.columnWidth = 61;
summary.getRange("D1").format.columnWidth = 36;
summary.getRange("A1:D1").merge();
summary.getRange("A1").values = [[`Рабочий срез продаж офисов · Q4 2026 · ${asOf}`]];
summary.getRange("A1:D1").format.fill = headerColor;
summary.getRange("A1:D1").format.font = { name: "Calibri", size: 17, bold: true, color: "#FFFFFF" };
summary.getRange("A1:D1").format.rowHeight = 32;
const fresh = data.corpora.reduce((sum, row) => sum + row[7], 0);
const counts = data.comparison_counts;
const mini = [
  ["Показатель", "Количество", "Как читать"],
  ...(buildings ? [
    ["Записей в реестре зданий и корпусов", data.buildings.length, `Основа — ${data.q3_buildings} записей Q3. Добавлены ключи из текущего реестра.`],
    ["Уникальных проектов в реестре", data.project_count, "Подсчёт по ID проекта."],
    ["Уникальных проектов с лотами Q4", data.sale_project_count, "Включены офисные лоты в стилобатах."],
    ["Корпусов и секций с лотами Q4", data.covered_buildings, "В первом листе можно отфильтровать по числу лотов."],
    ["Записей реестра без выгрузки Q4", data.no_data, "Остаются на первом листе. Подтверждённый ноль имеет свой статус."],
  ] : []),
  ["Уникальные строки Q4", data.q4.length, "Все карточки, включая без цены. Лист «Лоты без цен» показывает подмножество."],
  ["Карточки, проверенные в дату среза", fresh, "Наличие и условия относятся к опубликованным данным."],
  ["Строки с данными до даты среза", data.q4.length - fresh, "Даты и степень проверки указаны по каждому корпусу и лоту."],
  ["Строки в основном листе Q3", data.q3_count, data.q3_file],
  ["Строки без цены из дополнительного листа Q3", data.q3_supplement, "Включены только заполненные записи с типом «Без цены»."],
  ["Строки сверки Q3 и Q4", data.comparison.length, "Подтверждённая пара занимает одну строку."],
  ["Сопоставлены по ID", counts["Сопоставлен"] || 0, "ID проекта, ID корпуса и уникальный ID лота совпадают. Площадь, этаж и тип используются для проверки."],
  ["Строки для ручной сверки", counts["Требует сверки"] || 0, "Пропущенные или повторные ID и расхождения по тому же ID. Каждая сторона показана отдельно."],
  ["Есть только в данных Q4", counts["Есть только в данных Q4"] || 0, "ID лота отсутствует в Q3. Сюда могут попасть предложения, у которых сменился ID."],
  ["Не найдены при актуальной проверке", counts["Не найден в проверенной выгрузке"] || 0, "Отсутствие карточки в каталоге не подтверждает продажу."],
  ["Q3 без актуальной проверки в Q4", counts["Не проверен в Q4"] || 0, "Включает недоступные источники и снимки без подтверждения на дату среза."],
  ["Исключены при очистке", Object.values(data.removed).reduce((sum, value) => sum + value, 0), Object.entries(data.removed).map(([reason, value]) => `${reason} — ${value}`).join(", ")],
];
summary.getRangeByIndexes(2, 0, mini.length, 3).values = mini;
summary.getRange("A3:C3").format.fill = light;
summary.getRange("A3:C3").format.font = { name: "Calibri", bold: true, color: headerColor };
summary.getRange(`A3:C${mini.length + 2}`).format.wrapText = true;
summary.getRange(`A4:C${mini.length + 2}`).format.rowHeight = 34;
summary.getRange(`B4:B${mini.length + 2}`).setNumberFormat(number);
const footerRow = mini.length + 4;
const footer = summary.getRange(`A${footerRow}:D${footerRow}`);
footer.merge();
summary.getCell(footerRow - 1, 0).values = [[`Цены перенесены как опубликованы. Расчёт НДС зависит от подтверждённой схемы сделки. Даты и неполное покрытие указаны в данных. Срез на ${asOf}.`]];
footer.format.wrapText = true;
footer.format.fill = light;
footer.format.rowHeight = 31;

const xlsx = await SpreadsheetFile.exportXlsx(workbook);
await xlsx.save(output);
if (preview) {
  const png = await workbook.render({ sheetName: buildings ? "ЗДАНИЯ Q4" : "Срез Q4",
    range: buildings ? "A1:I14" : "A1:D18", scale: 0.78, format: "png" });
  await fs.writeFile(preview, new Uint8Array(await png.arrayBuffer()));
}
