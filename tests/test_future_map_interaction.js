const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const html = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');
const extract = (start, end) => html.slice(html.indexOf(start), html.indexOf(end, html.indexOf(start)));
const code = extract('function validFutureCoords(', '// project_status/') +
  extract('function renderFuture()', 'function renderFutureLegend()');

function setup(projects) {
  const group = {
    layers: [], options: null, target: null,
    addLayer(m) { this.layers.push(m); },
    addTo() {},
    zoomToShowLayer(m, callback) { this.target = m; callback(); }
  };
  const context = {
    projectsMode: true, futureData: {}, futureLayer: null, map: { removeLayer() {} },
    getFilteredFuture: () => projects, fpRadius: () => 6, fpStatusColor: () => '#123456',
    fpPopupHtml: () => '', escapeHtml: String,
    document: { getElementById: () => ({}) },
    L: {
      markerClusterGroup(options) { group.options = options; return group; },
      divIcon(options) { return options; },
      marker(position) {
        return {
          position, handlers: {}, opened: false,
          bindPopup() {}, bindTooltip() {},
          on(name, fn) { this.handlers[name] = fn; },
          openPopup() { this.opened = true; }
        };
      }
    }
  };
  vm.createContext(context);
  vm.runInContext(code + '\nrenderFuture();', context);
  return group;
}

test('coincident buildings remain distinct and selectable', () => {
  const group = setup([{name: 'Проект', corpora: [
    {subid: '01', lat: 55.75, lng: 37.6},
    {subid: '02', lat: 55.75, lng: 37.6},
    {subid: '03', lat: null, lng: null}
  ]}]);
  assert.equal(group.options.spiderfyOnMaxZoom, true);
  assert.equal(group.options.disableClusteringAtZoom, undefined);
  assert.equal(group.layers.length, 2);
  const buttons = [0, 1, 2].map(i => ({dataset: {fpCorpus: String(i)}}));
  const panel = {};
  const element = {querySelectorAll: () => buttons, querySelector: () => panel};
  group.layers[0].handlers.popupopen({popup: {getElement: () => element}});
  buttons[1].onclick();
  assert.equal(group.target, group.layers[1]);
  assert.equal(group.layers[1].opened, true);
  buttons[2].onclick();
  assert.match(panel.textContent, /Нет координат корпуса/);
});

test('project point is retained when no building has coordinates', () => {
  const group = setup([{name: 'Проект', lat: 55.75, lng: 37.6, corpora: [{subid: '01'}]}]);
  assert.equal(group.layers.length, 1);
});
