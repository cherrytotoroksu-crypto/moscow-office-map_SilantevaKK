const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.join(__dirname, '..');
const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
const helpers = html.slice(html.indexOf('function floorValue('), html.indexOf('function fpPopupHtml('));
const ctx = vm.createContext({ escapeHtml: s => String(s) });
vm.runInContext(helpers, ctx);

test('variable floors retain section order and missing corps are explicit', () => {
  assert.equal(ctx.floorValue({ sections: [15, 13, 10] }), '15–13–10');
  assert.equal(ctx.floorSummary([
    { subid: '03', floor_info: { floors: 10 } },
    { subid: '01', floor_info: { floors: 15 } },
    { subid: '02', floor_info: { floors: 13 } }
  ]), '15–13–10');
  assert.equal(ctx.floorSummary([{ floor_info: { floors: 15 } }, {}]), '15–нет данных (1/2 корп.)');
  assert.equal(ctx.floorValue({ floors: 0 }), null);
});

test('published lookup has sources and reviewed towers', () => {
  const data = JSON.parse(fs.readFileSync(path.join(root, 'data', 'building_floors.json'), 'utf8'));
  assert.equal(data['258:01'].floors, 52);
  assert.equal(data['258:02'].floors, 16);
  for (const item of Object.values(data)) {
    assert.ok(item.source.startsWith('https://'));
    assert.ok(ctx.floorValue(item));
  }
});
