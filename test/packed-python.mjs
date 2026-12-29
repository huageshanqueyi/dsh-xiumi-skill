/** Test the actual npm tarball with Python from an isolated installation. */
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { existsSync, mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('..', import.meta.url));
const manifest = JSON.parse(readFileSync(join(root, 'package.json'), 'utf8'));
const temp = mkdtempSync(join(tmpdir(), 'xiumi-packed-python-'));
const archive = join(temp, `${manifest.name}-${manifest.version}.tgz`);
const installed = join(temp, 'node_modules', manifest.name);
const npm = process.env.npm_execpath;
assert.ok(npm, 'Run via npm run test:packed');

function run(command, args, options = {}) {
  const result = spawnSync(command, args, { stdio: 'inherit', timeout: 180_000, ...options });
  if (result.error) throw result.error;
  assert.equal(result.status, 0, `${command} failed`);
}

try {
  run(process.execPath, [npm, 'pack', '--pack-destination', temp], { cwd: root });
  run(process.execPath, [npm, 'install', '--offline', '--no-audit', '--no-fund', '--ignore-scripts', '--prefix', temp, archive], { cwd: temp });
  assert.ok(existsSync(join(installed, 'skills/xiumi-wechat-article/scripts/xiumi_io.py')));
  assert.equal(JSON.parse(readFileSync(join(installed, 'package.json'), 'utf8')).version, manifest.version);
  // Execute source test harnesses against only packaged resources.
  for (const file of ['skill-smoke.py', 'test_xiumi_auth.py', 'test_xiumi_browser.py', 'test_xiumi_list.py']) {
    run('python', ['-B', join(root, 'test', file)], { cwd: temp, env: {
      ...process.env, XIUMI_SKILL_TEST_ROOT: installed, PYTHONUTF8: '1', PYTHONIOENCODING: 'utf-8',
    } });
  }
} finally {
  rmSync(temp, { recursive: true, force: true });
}
console.log('Installed npm tarball Python regression passed.');
