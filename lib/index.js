import { fileURLToPath } from 'node:url';
import { createSkillBundle, parseSkillFile } from './skill-bundle.js';
import { describeInstallations } from './installation-health.js';

/**
 * dsh-xiumi-skill — 秀米 / 微信公众号推文技能包。
 *
 * 这个包只做一件事：把它自带的 `skills/xiumi-wechat-article` 注册到宿主技能
 * 注册表。注册走 `ctx.skills.register()`，是运行时条目（rank 250），优先级高于
 * `~/.dsh/skills` 下的同名文件技能（rank 400）。因此装了本包之后，生效的是包内
 * 这一份；想改技能内容请改包内文件并重载插件，或先禁用本插件再用文件版。
 */
export const name = 'xiumi-skill';

/**
 * Only `skills` is required. `tools` is read defensively inside the bundle (a
 * Cordis context throws when reading an undeclared service), so a host without
 * a tool registry still gets the skill registered instead of losing the whole
 * plugin to a failed activation.
 */
export const inject = ['skills'];

/** 随包发布的技能目录名（= SKILL.md 的 frontmatter name）。 */
export const SKILL_NAMES = ['xiumi-wechat-article'];

/** 包内 skills/ 的绝对路径。 */
export function bundledSkillsDir() {
	return fileURLToPath(new URL('../skills/', import.meta.url));
}

const bundle = createSkillBundle({
	plugin: 'dsh-xiumi-skill',
	healthTool: 'xiumi_skill_health',
	names: SKILL_NAMES,
	directory: bundledSkillsDir,
	diagnose: () => describeInstallations({ packageRoot: fileURLToPath(new URL('..', import.meta.url)) }),
});

/** 重新校验磁盘上的技能文件；不含运行时注册状态。 */
export function checkBundledSkills() {
	return bundle.checkFiles();
}

export { parseSkillFile };

/** 注册随包技能与只读自检工具。 */
export function apply(ctx) {
	bundle.apply(ctx);
}
