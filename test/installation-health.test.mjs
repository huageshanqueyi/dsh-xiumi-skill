import assert from 'node:assert/strict';
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { describeInstallations } from '../lib/installation-health.js';

const dir = mkdtempSync(join(tmpdir(), 'xiumi-health-'));
const pkg = join(dir, 'active');
const dshHome = join(dir, 'dsh');
const cwd = join(dir, 'work');
function skill(dir, version) {
  mkdirSync(dir, { recursive: true });
  writeFileSync(join(dir, 'SKILL.md'), '---\nname: xiumi-wechat-article\ndescription: fixture\nmetadata:\n  version: ' + version + '\n---\ntext\n');
}
function packageDir(dir, pv, sv) {
  skill(join(dir, 'skills', 'xiumi-wechat-article'), sv);
  writeFileSync(join(dir, 'package.json'), JSON.stringify({version: pv}));
}
try {
  packageDir(pkg, '1.8.0', '1.8.0');
  packageDir(join(dshHome, 'profiles', 'web', 'node_modules', 'dsh-xiumi-skill'), '1.7.1', '1.6.0');
  packageDir(join(dshHome, 'plugins', 'dsh-xiumi-skill'), '1.8.0', '1.8.0');
  skill(join(dshHome, 'skills', 'xiumi-wechat-article'), '1.6.0');
  skill(join(cwd, '.dsh', 'skills', 'xiumi-wechat-article'), '1.8.0');

  const report = describeInstallations({packageRoot: pkg, dshHome, cwd});
  assert.equal(report.expectedVersion, '1.8.0');
  assert.equal(report.activeAligned, true);
  assert.equal(report.copies.length, 5);
  assert.equal(report.warnings.length, 2);
  assert.equal(report.copies.find(c => c.locations.includes('profile:web')).status, 'version_mismatch');
  assert.equal(report.copies.find(c => c.locations.includes('user_file_skill')).skillVersion, '1.6.0');

  skill(join(pkg, 'skills', 'xiumi-wechat-article'), '1.7.1');
  assert.equal(describeInstallations({packageRoot: pkg, dshHome, cwd}).activeAligned, false);
  rmSync(join(pkg, 'skills', 'xiumi-wechat-article', 'SKILL.md'));
  assert.equal(describeInstallations({packageRoot: pkg, dshHome, cwd}).copies[0].status, 'unreadable');
} finally { rmSync(dir, {recursive: true, force: true}); }
console.log('installation version diagnostics passed');
