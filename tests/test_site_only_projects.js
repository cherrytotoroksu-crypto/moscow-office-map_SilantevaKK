const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const html = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');
const groupStart = html.indexOf('function groupClassifierProjects(');
const helperStart = html.indexOf('function siteOnlyProjectRows(');
const end = html.indexOf('// Сопоставление кандидата', helperStart);
assert.ok(groupStart >= 0 && helperStart > groupStart && end > helperStart);
const ctx = {APL_STATUS_MAP: {}, validFutureCoords: p => p && Number.isFinite(p.lat) && Number.isFinite(p.lng)};
vm.runInNewContext(html.slice(groupStart, end), ctx);

test('only exact audited pairs are added and existing projects are not duplicated', () => {
  const rows = [
    {canonical_project_id:'1',subid:'01',name:'A'},
    {canonical_project_id:'2',subid:'01',name:'B1',latitude:55.7,longitude:37.6},
    {canonical_project_id:'2',subid:'02',name:'B2'}
  ];
  const pairs = [
    {canonical_project_id:'1',subid:'01'},
    {canonical_project_id:'2',subid:'1'},
    {canonical_project_id:'2',subid:'01'},
    {canonical_project_id:'2',subid:'02'},
    {canonical_project_id:'3',subid:'01'}
  ];
  const result = ctx.siteOnlyProjectRows(rows, pairs, [{project_no:'1'}]);
  assert.equal(result.length, 1);
  assert.equal(result[0].corpora.length, 2);
  assert.equal(result[0].corpora[1].lat, null);
  assert.equal(result[0].lat, 55.7);
});

test('unlocated projects remain unlocated', () => {
  const result = ctx.siteOnlyProjectRows([{canonical_project_id:'4',subid:'01',name:'C'}],
    [{canonical_project_id:'4',subid:'01'}], []);
  assert.equal(result[0].lat, null);
  assert.equal(result[0].lng, null);
});
