const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const root = path.resolve(__dirname, '..');
const read = f => fs.readFileSync(path.join(root, f), 'utf8');
const html = read('index.html');
const markup = html.replace(/<!--[\s\S]*?-->/g, '');
for (const match of markup.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script>/gi)) {
  if (!/\bsrc\s*=|type=["']application\/json/i.test(match[1])) new vm.Script(match[2]);
}
const section = (start, end) => {
  const a = html.indexOf(start), b = html.indexOf(end, a);
  assert.ok(a >= 0 && b > a, start);
  return html.slice(a, b);
};
const cache = Object.fromEntries([
  ['zones', 'zones'], ['submarkets', 'submarkets'],
  ['bizFormed', 'biz_formed'], ['bizForming', 'biz_forming']
].map(([key, file]) => [key, JSON.parse(read('data/' + file + '.geojson'))]));
const ctx = vm.createContext({ geojsonCache: cache });
const anchors = JSON.parse(read('data/project_geo_anchors.json'));
ctx.projectGeoAnchors = anchors;
vm.runInContext(section('function applyProjectGeoAnchor(', '// ============================================================'), ctx);
ctx.project = {lat: 0, lng: 0, corpora: [{lat: 55, lng: 37, geoSource: 'source'}, {lat: 57, lng: 39}]};
vm.runInContext('refreshAnchoredProjectPosition(project)', ctx);
assert.equal(ctx.project.lat, 56);
assert.equal(ctx.project.lng, 38);
assert.equal(ctx.project.geoSource, 'source');
for (const [pid, anchor] of Object.entries(anchors)) {
  const [lat, lng] = anchor.previous[0] || [null, null];
  const row = {canonical_project_id: pid, subid: anchor.subids[0], lat, lng};
  ctx.row = row;
  vm.runInContext('applyProjectGeoAnchor(row)', ctx);
  assert.equal(row.lat, anchor.lat);
  assert.equal(row.lng, anchor.lng);
  assert.equal(row.geoApproximate, true);
  assert.equal(row.geoSource, anchor.source);
  const precise = {canonical_project_id: pid, subid: anchor.subids[0], lat: 55.7, lng: 37.5};
  ctx.row = precise;
  vm.runInContext('applyProjectGeoAnchor(row)', ctx);
  assert.equal(precise.lat, 55.7);
}
vm.runInContext(
  section('function pipRing(', '// Точка внутри одного') +
  section('function assignGeoToRows(', '// Заполнить выпадающий'), ctx
);
const buildings = JSON.parse(read('data/buildings_202612.json'));
ctx.rows = buildings;
vm.runInContext('rows.forEach(applyProjectGeoAnchor)', ctx);
vm.runInContext('assignGeoToRows(rows)', ctx);
const upside = buildings.filter(b => /Upside.*Останкино/i.test(b.name));
assert.ok(upside.length >= 2, 'Expected both Upside buildings');
for (const b of upside) {
  assert.ok(b.geoZone && b.geoSubmarket, 'Missing territory: ' + b.name);
}
const inside = buildings.filter(b => b.lat != null && b.lng != null);
assert.ok(inside.filter(b => b.geoZone).length > 0);
assert.ok(inside.filter(b => b.geoSubmarket).length > 0);
const outside = [{lat: 0, lng: 0, zone: 'stale'}];
ctx.rows = outside;
vm.runInContext('assignGeoToRows(rows)', ctx);
assert.equal(outside[0].geoZone, '');
const preload = section('async function preloadAll()', '// ============================================================',);
for (const key of ['zones', 'submarkets', 'bizFormed', 'bizForming']) assert.ok(preload.includes("'" + key + "'"));
console.log(JSON.stringify({ buildings: buildings.length, located: inside.length,
  zones: inside.filter(b => b.geoZone).length, submarkets: inside.filter(b => b.geoSubmarket).length,
  outsideZones: inside.filter(b => !b.geoZone).map(b => ({name: b.name, lat: b.lat, lng: b.lng})),
  formed: inside.filter(b => b.geoBizFormed).length, forming: inside.filter(b => b.geoBizForming).length,
  upside: upside.map(b => ({name: b.name, zone: b.geoZone, submarket: b.geoSubmarket,
    formed: b.geoBizFormed, forming: b.geoBizForming})) }, null, 2));
