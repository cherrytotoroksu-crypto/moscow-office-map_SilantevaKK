const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const html = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');
const start = html.indexOf('function validBuildingCoords(');
const end = html.indexOf('function renderBuildings()', start);
assert.ok(start >= 0 && end > start);
const context = {};
vm.runInNewContext(html.slice(start, end), context);
const { validBuildingCoords, buildingMarkerGroupKey } = context;

test('missing and invalid coordinates are never rendered at zero', () => {
  for (const row of [{lat:null,lng:null}, {lat:'',lng:37}, {lat:91,lng:37}, {lat:55,lng:Infinity}])
    assert.equal(validBuildingCoords(row), false);
  assert.equal(validBuildingCoords({lat:55.75,lng:37.6}), true);
});

test('one project at distinct coordinates keeps distinct markers', () => {
  const b = {canonical_project_id:'12',lat:55.75,lng:37.6};
  assert.equal(buildingMarkerGroupKey(b, 0), buildingMarkerGroupKey({...b,subid:'02'}, 1));
  assert.notEqual(buildingMarkerGroupKey(b, 0), buildingMarkerGroupKey({...b,lat:55.76}, 1));
  assert.notEqual(buildingMarkerGroupKey(b, 0), buildingMarkerGroupKey({...b,canonical_project_id:'13'}, 1));
});
