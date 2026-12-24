import fs from 'node:fs/promises';
import path from 'node:path';
import os from 'node:os';
import { createRequire } from 'node:module';
import { fileURLToPath, pathToFileURL } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const deps = path.join(os.homedir(), '.cache/codex-runtimes/codex-primary-runtime/dependencies/node');
const require = createRequire(path.join(deps, 'package.json'));
const { Workbook, SpreadsheetFile } = await import(pathToFileURL(require.resolve('@oai/artifact-tool')).href);
const out = path.join(root, 'outputs/three_catalogs');
const data = JSON.parse(await fs.readFile(path.join(out, 'review.json'), 'utf8'));
const workbook = Workbook.create();
for (const [name, rows] of Object.entries(data)) {
  const sheet = workbook.worksheets.add(name);
  const range = sheet.getRangeByIndexes(0, 0, rows.length, rows[0].length);
  range.values = rows;
  sheet.getRangeByIndexes(0, 0, 1, rows[0].length).format.font.bold = true;
  sheet.freezePanes.freezeRows(1);
  const widths = name === 'Сверка' ? [16, 12, 16, 24, 32, 18, 24, 20, 24, 20, 14, 65] : [24, 95];
  widths.forEach((width, i) => {
    sheet.getRangeByIndexes(0, i, rows.length, 1).format.columnWidth = width;
  });
  if (name === 'Сверка') {
    sheet.getRangeByIndexes(1, 0, rows.length - 1, 3).format.numberFormat = '@';
    sheet.getRangeByIndexes(1, 1, rows.length - 1, 1).format.numberFormat = '00';
    sheet.getRangeByIndexes(1, 8, rows.length - 1, 1).format.numberFormat = '#,##0';
  } else {
    sheet.getRangeByIndexes(1, 1, rows.length - 1, 1).format.wrapText = true;
    sheet.getRangeByIndexes(1, 1, rows.length - 1, 1).format.rowHeight = 32;
  }
}
workbook.recalculate();
const preview = await workbook.render({ sheetName: 'Сверка', range: 'A1:L8', scale: 1, format: 'png' });
await fs.writeFile(path.join(out, 'review_preview.png'), new Uint8Array(await preview.arrayBuffer()));
const file = await SpreadsheetFile.exportXlsx(workbook);
await file.save(path.join(out, 'Сверка_Q4_трёх_проектов.xlsx'));
