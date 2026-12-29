/** Keep the forward-compatible 0.4 family bounded and preserve known real CI versions. */
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
const read = path => readFileSync(new URL(path, import.meta.url), 'utf8');
const pkg = JSON.parse(read('../package.json'));
const exact = ['0.4.0-alpha.1', '0.4.0-alpha.2', '0.4.0-alpha.3', '0.4.0-rc.1', '0.4.0-rc.2', '0.4.1-alpha.1'];
const range = pkg.engines.dsh.split(' || ');
assert.deepEqual(range, ['^0.2.2-rc.5', '^0.3.0-rc.1', '>=0.4.0-alpha.1 <0.5.0-0']);
const ci = read('../.github/workflows/ci.yml');
for (const version of ['0.3.0-rc.4', '0.3.0-rc.5', ...exact]) {
	assert.ok(ci.includes("'" + version + "'"), 'missing pinned integration matrix version: ' + version);
}
console.log('DSH forward-compatible range is bounded; known 0.4 releases remain in real CI.');
