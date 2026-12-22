// Read-only, bounded inspection of known Xiumi skill locations.
// Do not inspect credential files or walk the user's home recursively.
import { existsSync, readFileSync, readdirSync, realpathSync } from 'node:fs';
import { homedir } from 'node:os';
import { join, resolve } from 'node:path';
import { parseSkillFile } from './skill-bundle.js';

const NAME = 'xiumi-wechat-article';
const PACKAGE = 'dsh-xiumi-skill';

function physical(path) {
  try { return realpathSync(path); } catch { return resolve(path); }
}
function readPackage(file) {
  try { return JSON.parse(readFileSync(file, 'utf8')).version ?? null; }
  catch { return null; }
}
function readSkill(file) {
  try { return parseSkillFile(readFileSync(file, 'utf8')).metadata?.version ?? null; }
  catch { return null; }
}

/** Compare candidates without modifying any file or choosing another skill. */
export function describeInstallations({
  packageRoot,
  dshHome = process.env.DSH_HOME || join(homedir(), '.dsh'),
  cwd = process.cwd(),
} = {}) {
  const root = resolve(packageRoot);
  const home = resolve(dshHome);
  const expected = readPackage(join(root, 'package.json'));
  const activeDir = join(root, 'skills', NAME);
  const copies = [];
  const seen = new Map();
  const add = (kind, dir, pkgRoot, required = false) => {
    const skillFile = join(dir, 'SKILL.md');
    const packageFile = pkgRoot ? join(pkgRoot, 'package.json') : undefined;
    if (!required && !existsSync(skillFile) && !(packageFile && existsSync(packageFile))) return;
    const key = physical(dir);
    if (seen.has(key)) {
      seen.get(key).locations.push(kind);
      return;
    }
    const skillVersion = readSkill(skillFile);
    const packageVersion = packageFile ? readPackage(packageFile) : null;
    const copy = {
      locations: [kind], directory: key, active: required,
      skillVersion, packageVersion,
      status: !skillVersion || (pkgRoot && !packageVersion)
        ? 'unreadable'
        : skillVersion !== expected || (pkgRoot && packageVersion !== expected)
          ? 'version_mismatch'
          : 'aligned',
    };
    copies.push(copy);
    seen.set(key, copy);
  };
  const installed = (kind, pkgRoot) => add(kind, join(pkgRoot, 'skills', NAME), pkgRoot);
  add('active_bundle', activeDir, root, true);
  installed('legacy_plugins', join(home, 'plugins', PACKAGE));
  installed('shared_node_modules', join(home, 'node_modules', PACKAGE));
  installed('profiles_node_modules', join(home, 'profiles', 'node_modules', PACKAGE));
  const profiles = join(home, 'profiles');
  try {
    // Only inspect immediate names in the configured profiles directory.
    for (const entry of readdirSync(profiles, { withFileTypes: true })) {
      if (!entry.isDirectory() || entry.name.startsWith('.') || entry.name === 'node_modules') continue;
      installed('profile:' + entry.name, join(profiles, entry.name, 'node_modules', PACKAGE));
    }
  } catch { /* no local profiles, e.g. testing or custom install */ }
  add('user_file_skill', join(home, 'skills', NAME));
  add('project_file_skill', join(resolve(cwd), '.dsh', 'skills', NAME));
  return {
    expectedVersion: expected,
    activeSkillDirectory: physical(activeDir),
    activeAligned: Boolean(expected && copies[0]?.status === 'aligned'),
    copies,
    warnings: copies.filter(c => c.status !== 'aligned').map(c =>
      c.active
        ? '当前包的 package.json 与 SKILL.md 版本不一致或不可读，请重新安装并重载。'
        : '发现不同版本或不可读的副本：' + c.directory + '；请通过对应配置集升级，必要时手动移除旧文件版。'),
  };
}
