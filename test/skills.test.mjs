/**
 * Verify frontmatter parsing against every SKILL.md shipped in this package.
 * Run with: node test/skills.test.mjs
 */
import { readdirSync, readFileSync, existsSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { parseSkillFile, checkBundledSkills } from '../lib/index.js';

const skillsRoot = fileURLToPath(new URL('../skills/', import.meta.url));
let failures = 0;
const check = (label, condition, detail = '') => {
	const ok = Boolean(condition);
	if (!ok) failures += 1;
	console.log((ok ? '  ok   ' : '  FAIL ') + label + (ok || !detail ? '' : ' — ' + detail));
};

const packageVersion = JSON.parse(readFileSync(new URL('../package.json', import.meta.url), 'utf8')).version;
const dirs = readdirSync(skillsRoot, { withFileTypes: true })
	.filter((entry) => entry.isDirectory())
	.map((entry) => entry.name);

console.log('随包技能');
check('至少有一个技能', dirs.length > 0, String(dirs.length));

for (const name of dirs) {
	const file = join(skillsRoot, name, 'SKILL.md');
	check(`${name}：SKILL.md 存在`, existsSync(file));
	if (!existsSync(file)) continue;
	const parsed = parseSkillFile(readFileSync(file, 'utf8'));
	check(`${name}：frontmatter name 与目录一致`, parsed.name === name, parsed.name);
	check(`${name}：description 非空`, parsed.description.trim().length > 0);
	check(`${name}：正文非空`, parsed.content.trim().length > 0);
	check(`${name}：模型可见`, parsed.invocation.modelInvocable === true);
	check(`${name}：用户可调用`, parsed.invocation.userInvocable === true);
	check(`${name}：技能版本与包版本一致`, parsed.metadata?.version === packageVersion, JSON.stringify(parsed.metadata ?? {}));
}

console.log('自检结果');
const files = checkBundledSkills();
check('磁盘检查全部通过', files.every((entry) => entry.ok), files.map((e) => e.name + ':' + e.code).join(','));
check('检查条数与目录数一致', files.length === dirs.length, `${files.length} vs ${dirs.length}`);

if (failures > 0) {
	console.error(`\n${failures} 项失败`);
	process.exit(1);
}
console.log('\n全部通过');
