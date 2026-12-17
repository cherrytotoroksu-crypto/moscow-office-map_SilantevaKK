const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const html = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');
const start = html.indexOf('function reviewedProjectClass(');
const end = html.indexOf('function mapAllProjectsLayerRecord(', start);
assert.ok(start >= 0 && end > start);
const context = {};
vm.runInNewContext(html.slice(start, end), context);
const reviewed = cls => ({ cls, reviewed_fields: ['cls'] });
test('only reviewed and consistent building classes determine project class', () => {
  assert.equal(context.reviewedProjectClass([reviewed('A'), reviewed('A')]), 'A');
  assert.equal(context.reviewedProjectClass([reviewed('A'), reviewed('B')]), null);
  assert.equal(context.reviewedProjectClass([reviewed(null)]), null);
  assert.equal(context.reviewedProjectClass([{ cls: 'Prime' }]), undefined);
  assert.equal(context.reviewedProjectClass([]), undefined);
});
