/** Smoke test with an installed DeepSeek Harness 0.3 host, not mock services. */
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { createRequire } from 'node:module';
import { isAbsolute, join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import * as plugin from '../lib/index.js';

const prefix = process.argv[2];
assert.ok(prefix, 'Usage: npm run test:dsh -- <DSH npm install prefix>');
// Resolve transitive packages from the DSH installation, including when its
// dependencies are not hoisted to the prefix.
const fromPrefix = createRequire(join(resolve(prefix), 'package.json'));
const fromDsh = createRequire(fromPrefix.resolve('@deepseek-ai/dsh/package.json'));
const load = (name) => import(pathToFileURL(fromDsh.resolve(name)).href);
const [
	{ Context }, { default: SkillRegistry }, { default: SessionData },
	{ default: SessionProjection }, { default: SystemPrompt }, { default: Tools }, nativeTools,
] = await Promise.all([
	'@deepseek-ai/cordis', '@deepseek-ai/dsh-skill',
	'@deepseek-ai/dsh-session-data-persisted', '@deepseek-ai/dsh-session-projection',
	'@deepseek-ai/dsh-system-prompt', '@deepseek-ai/dsh-tools',
	'@deepseek-ai/dsh-tool-registry-native',
].map(load));

// Use the installed DSH's exact engine evaluator (not a mocked SemVer helper).
// Future version strings establish only admission semantics, not host runtime tests.
const { evaluatePluginCompatibility } = await load('@deepseek-ai/dsh-app-boot');
const manifest = JSON.parse(await readFile(new URL('../package.json', import.meta.url), 'utf8'));
for (const version of ['0.2.2-rc.5', '0.3.0-rc.1', '0.3.0-rc.4', '0.3.0-rc.5',
	'0.4.0-alpha.1', '0.4.0-alpha.2', '0.4.0-alpha.3', '0.4.0-rc.1', '0.4.0-rc.2',
	'0.4.0-rc.99', '0.4.0', '0.4.1-alpha.1', '0.4.1', '0.4.1-rc.1', '0.4.99']) {
	assert.equal(evaluatePluginCompatibility(manifest, {}, version), undefined, 'expected admission: ' + version);
}
for (const version of ['0.2.2-rc.4', '0.3.0-alpha.3', '0.4.0-alpha.0', '0.5.0-0',
	'0.5.0-alpha.1', '0.5.0-rc.1', '0.5.0', '1.0.0']) {
	const issue = evaluatePluginCompatibility(manifest, {}, version);
	assert.ok(issue?.requirements?.['engines.dsh'] && issue.exempted === false, 'expected rejection: ' + version);
}
console.log('Actual DSH engine evaluator: 15 admitted and 8 rejected version cases passed.');

const ctx = new Context();
const skillName = 'xiumi-wechat-article';
const toolName = 'xiumi_skill_health';
try {
	await ctx.plugin(SkillRegistry);
	const first = ctx.plugin(plugin);
	await first;
	const skill = await ctx.skills.get(skillName);
	assert.equal(skill?.source, 'runtime');
	assert.equal(skill.invocation.userInvocable, true);
	assert.equal(skill.resourceBase?.kind, 'directory');
	assert.ok(isAbsolute(skill.resourceBase.path));
	assert.match(await readFile(join(skill.resourceBase.path, 'SKILL.md'), 'utf8'), /name: xiumi-wechat-article/);

	await ctx.plugin(SessionData);
	await ctx.plugin(SessionProjection);
	await ctx.plugin(SystemPrompt);
	await ctx.plugin(Tools);
	await ctx.plugin(nativeTools);

	async function checkHealth() {
		const tool = ctx.tools.get(toolName);
		assert.ok(tool, 'the Standard-compatible native registry exposes the health tool');
		const result = await tool.execute({});
		assert.equal(result.ok, true);
		assert.equal(result.skills[0].registered, true);
		assert.equal(result.skills[0].code, 'ready');
		assert.match(tool.output.render({}, result)[0].text, /✅/u);
	}
	await checkHealth();
	await first.dispose();
	assert.equal(await ctx.skills.get(skillName), undefined);
	assert.equal(ctx.tools.get(toolName), undefined);

	const again = ctx.plugin(plugin);
	await again;
	await checkHealth();
	await again.dispose();
	assert.equal(await ctx.skills.get(skillName), undefined);
	assert.equal(ctx.tools.get(toolName), undefined);
} finally {
	await ctx.fiber.dispose();
}
const version = fromPrefix('@deepseek-ai/dsh/package.json').version;
console.log(`DSH ${version}: skill loading, resource paths, health and unload/reload passed.`);
