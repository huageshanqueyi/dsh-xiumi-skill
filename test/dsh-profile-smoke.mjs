/** Install an actual npm tarball into an isolated DSH profile, boot and remove it.
 * Usage: node test/dsh-profile-smoke.mjs <DSH prefix> <tarball>
 * No API calls to Xiumi or model requests. pnpm must be on PATH.
 */
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { delimiter, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const [rawPrefix, rawTarball] = process.argv.slice(2);
assert.ok(rawPrefix && rawTarball, 'Usage: node test/dsh-profile-smoke.mjs <DSH prefix> <tarball>');
const prefix = resolve(rawPrefix);
const archive = resolve(rawTarball);
assert.ok(existsSync(archive));
const cli = join(prefix, 'node_modules', '@deepseek-ai', 'dsh', 'lib', 'bin.js');
const boot = fileURLToPath(new URL('./dsh-profile-smoke-child.mjs', import.meta.url));
const root = mkdtempSync(join(tmpdir(), 'xiumi-dsh-profile-'));
const dshHome = join(root, 'dsh');
const work = join(root, 'workspace');
const home = join(root, 'home');
for (const dir of [work, home, ...['runtime','config','data','state','cache','tmp','pnpm-store'].map(name => join(root, name))]) mkdirSync(dir, { recursive: true, mode: 0o700 });
const profile = 'xiumi-compat-smoke';
const env = {
  ...process.env, HOME: home, USERPROFILE: home, DSH_HOME: dshHome,
  XDG_CACHE_HOME: join(root, 'cache'), XDG_RUNTIME_DIR: join(root, 'runtime'),
  XDG_CONFIG_HOME: join(root, 'config'), XDG_DATA_HOME: join(root, 'data'), XDG_STATE_HOME: join(root, 'state'),
  TMPDIR: join(root, 'tmp'), TMP: join(root, 'tmp'), TEMP: join(root, 'tmp'), npm_config_store_dir: join(root, 'pnpm-store'),
};
if (process.env.PNPM_BIN) env.PATH = resolve(process.env.PNPM_BIN, '..') + delimiter + env.PATH;
function run(script, args) {
  const result = spawnSync(process.execPath, [script, ...args], { cwd: work, env, encoding: 'utf8', timeout: 180_000 });
  if (result.error) throw result.error;
  assert.equal(result.status, 0, [result.stdout, result.stderr].join('\n'));
  return result.stdout;
}
const expectedVersion = JSON.parse(readFileSync(new URL('../package.json', import.meta.url), 'utf8')).version;
const installed = join(dshHome, 'profiles', profile, 'node_modules', 'dsh-xiumi-skill');
const manifest = () => JSON.parse(readFileSync(join(dshHome, 'profiles', profile, 'package.json'), 'utf8'));
try {
  run(cli, ['plugin', '--profile', profile, 'add', archive]);
  assert.ok(manifest().dependencies?.['dsh-xiumi-skill']);
  assert.equal(JSON.parse(readFileSync(join(installed, 'package.json'), 'utf8')).version, expectedVersion);
  assert.ok(readFileSync(join(installed, 'skills', 'xiumi-wechat-article', 'SKILL.md'), 'utf8').includes('version: ' + expectedVersion));
  assert.ok(manifest().dsh?.profile?.bundles?.includes('dsh-xiumi-skill'));
  assert.match(run(cli, ['--profile', profile, '--dump-config']), /name: dsh-xiumi-skill/);
  assert.match(run(boot, [prefix, profile, 'present']), /XIUMI_PROFILE_OK=present/);
  run(cli, ['plugin', '--profile', profile, 'remove', 'dsh-xiumi-skill']);
  assert.equal(manifest().dependencies?.['dsh-xiumi-skill'], undefined);
  assert.equal(existsSync(installed), false);
  assert.equal(manifest().dsh?.profile?.bundles?.includes('dsh-xiumi-skill'), false);
  assert.doesNotMatch(run(cli, ['--profile', profile, '--dump-config']), /name: dsh-xiumi-skill/);
  assert.match(run(boot, [prefix, profile, 'absent']), /XIUMI_PROFILE_OK=absent/);
} finally {
  rmSync(root, { recursive: true, force: true });
}
console.log('Real DSH CLI profile: tarball installed, skill resource and health executed, uninstalled and absence confirmed.');
