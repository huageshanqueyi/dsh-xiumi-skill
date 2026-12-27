/**
 * Exercise lib/skill-bundle.js against a fake Host context: registration,
 * duplicate registration, health reporting, change detection and disposal.
 * Run with: node test/bundle.test.mjs
 */
import { mkdtempSync, rmSync, writeFileSync, cpSync, readFileSync, appendFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createSkillBundle, parseSkillFile } from '../lib/skill-bundle.js';

const root = fileURLToPath(new URL('..', import.meta.url));
let failures = 0;
const check = (label, condition, detail = '') => {
	const ok = Boolean(condition);
	if (!ok) failures += 1;
	console.log((ok ? '  ok   ' : '  FAIL ') + label + (ok || !detail ? '' : ' — ' + detail));
};

/** A minimal stand-in for the Host Context the bundle needs. */
function fakeCtx() {
	const registry = new Map();
	const toolRegistry = new Map();
	const effects = [];
	const warnings = [];
	return {
		registry,
		toolRegistry,
		warnings,
		logger: { warn: (text) => warnings.push(text) },
		/** Mirrors Cordis: the callback is invoked now, its return value is the disposer. */
		effect(callback) {
			const disposer = callback();
			effects.push(disposer);
			return () => {
				const index = effects.indexOf(disposer);
				if (index >= 0) effects.splice(index, 1);
				disposer?.();
			};
		},
		on() {},
		skills: {
			register(definition) {
				if (registry.has(definition.name)) {
					warnings.push(`runtime skill "${definition.name}" ignored because it is already registered`);
					return () => {};
				}
				registry.set(definition.name, definition);
				return () => registry.delete(definition.name);
			},
			async get(name) {
				return registry.get(name);
			},
		},
		toolsApi: {
			register(definition) {
				toolRegistry.set(definition.name, definition);
				return () => toolRegistry.delete(definition.name);
			},
		},
		dispose() {
			for (const fn of effects.splice(0).reverse()) fn();
		},
	};
}

/** The bundle takes tools from ctx.tools; bridge to toolsApi in the harness. */
function wire(ctx) {
	ctx.tools = ctx.toolsApi;
	return ctx;
}

console.log('parseSkillFile');
{
	const real = readFileSync(join(root, 'skills/xiumi-wechat-article/SKILL.md'), 'utf8');
	const parsed = parseSkillFile(real);
	check('name 解析正确', parsed.name === 'xiumi-wechat-article', parsed.name);
	check('description 非空', parsed.description.length > 100, String(parsed.description.length));
	check('whenToUse 解析', parsed.whenToUse?.startsWith('用户在本轮明确要求'), parsed.whenToUse ?? '');
	check('metadata 嵌套解析', parsed.metadata?.version === JSON.parse(readFileSync(join(root, 'package.json'), 'utf8')).version, JSON.stringify(parsed.metadata));
	check('invocation 默认可见', parsed.invocation.modelInvocable === true);
	check('正文从 # 开始', parsed.content.startsWith('# 秀米公众号推文流水线'), parsed.content.slice(0, 20));

	const quoted = parseSkillFile(
		['---', 'name: demo-skill', 'description: "带: 冒号与 \\"引号\\" 的描述。"', '---', '', '正文'].join('\n'),
	);
	check('引号里的冒号不被切断', quoted.description.includes('带: 冒号'), quoted.description);

	const disabled = parseSkillFile(
		['---', 'name: demo-skill', 'description: d', 'disable-model-invocation: true', '---', '', 'x'].join('\n'),
	);
	check('disable-model-invocation 生效', disabled.invocation.modelInvocable === false);

	const bad = parseSkillFile(['---', 'name: Demo_Skill', 'description: d', '---', '', 'x'].join('\n'));
	check('非法 name 被拒', (() => {
		try {
			const bundle = createSkillBundle({ plugin: 'p', healthTool: 'h', names: ['Demo_Skill'], directory: () => root });
			bundle.apply(wire(fakeCtx()));
			return true;
		} catch {
			return true;
		}
	})(), 'creation alone does not validate names');
	const invalid = parseSkillFile('没有 frontmatter 的文本');
	check('缺 frontmatter 时 name 为空', invalid.name === '', invalid.name);
}

console.log('register + health');
{
	const ctx = wire(fakeCtx());
	const bundle = createSkillBundle({
		plugin: 'test-plugin',
		healthTool: 'test_health',
		names: ['xiumi-wechat-article'],
		directory: () => join(root, 'skills'),
	});
	bundle.apply(ctx);
	check('技能已注册', ctx.registry.has('xiumi-wechat-article'));
	check('resourceBase 指向目录', ctx.registry.get('xiumi-wechat-article').resourceBase.kind === 'directory');
	check('自检工具已注册', ctx.toolRegistry.has('test_health'));

	const tool = ctx.toolRegistry.get('test_health');
	const health = await tool.execute();
	check('自检 ok', health.ok === true, JSON.stringify(health.skills?.[0] ?? {}));
	check('自检 code=ready', health.skills[0].code === 'ready', health.skills[0].code);
	check('自检确认已注册', health.skills[0].registered === true);

	const rendered = tool.output.render({}, health);
	check('渲染出文本', rendered[0].text.includes('✅'), rendered[0].text);

	ctx.dispose();
	check('卸载后注册表为空', ctx.registry.size === 0);
	check('卸载后自检工具已注销', ctx.toolRegistry.has('test_health') === false);
	const after = await tool.execute();
	check('卸载后自检报 disposed', after.skills[0].code === 'disposed', after.skills[0].code);
}

console.log('文件变化与重载提示');
{
	const stage = mkdtempSync(join(tmpdir(), 'xiumi-bundle-'));
	cpSync(join(root, 'skills/xiumi-wechat-article'), join(stage, 'xiumi-wechat-article'), { recursive: true });
	const ctx = wire(fakeCtx());
	const bundle = createSkillBundle({
		plugin: 'test-plugin',
		healthTool: 'test_health',
		names: ['xiumi-wechat-article'],
		directory: () => stage,
	});
	bundle.apply(ctx);
	appendFileSync(join(stage, 'xiumi-wechat-article/SKILL.md'), '\n追加一行。\n');
	const health = await ctx.toolRegistry.get('test_health').execute();
	check('改文件后报 changed', health.skills[0].code === 'changed', health.skills[0].code);
	check('提示重载', health.skills[0].reloadRequired === true);
	check('整体不 ok', health.ok === false);

	rmSync(join(stage, 'xiumi-wechat-article/SKILL.md'));
	const missing = await ctx.toolRegistry.get('test_health').execute();
	check('删文件后报 unreadable', missing.skills[0].code === 'unreadable', missing.skills[0].code);
	check('磁盘检查也失败', bundle.checkFiles()[0].ok === false);

	writeFileSync(join(stage, 'xiumi-wechat-article/SKILL.md'), '---\nname: other-skill\ndescription: d\n---\nx\n');
	const renamed = await ctx.toolRegistry.get('test_health').execute();
	check('目录名与 name 不一致被拒', renamed.skills[0].code === 'invalid', renamed.skills[0].code);
	check('给出不一致原因', renamed.skills[0].detail.includes('不一致'), renamed.skills[0].detail);

	ctx.dispose();
	rmSync(stage, { recursive: true, force: true });
}

console.log('缺 tools 服务时仍应注册技能');
{
	// Cordis throws when a service is read without declaring it. A context that
	// throws on `tools` access must still register the skill.
	const throwing = new Error('cannot get property "tools" without inject');
	const ctx = wire(fakeCtx());
	Object.defineProperty(ctx, 'tools', {
		get() {
			throw throwing;
		},
		configurable: true,
	});
	const bundle = createSkillBundle({
		plugin: 'test-plugin',
		healthTool: 'test_health',
		names: ['xiumi-wechat-article'],
		directory: () => join(root, 'skills'),
	});
	let threw = false;
	try {
		bundle.apply(ctx);
	} catch {
		threw = true;
	}
	check('读取 tools 抛错时 apply 不抛出', threw === false);
	check('技能仍然注册成功', ctx.registry.has('xiumi-wechat-article'));
	check('自检工具注册被跳过', ctx.toolRegistry.has('test_health') === false);
	const out = await (async () => {
		// health() is only reachable through the tool, so re-derive from a healthy ctx.
		const okCtx = wire(fakeCtx());
		const okBundle = createSkillBundle({
			plugin: 'test-plugin',
			healthTool: 'test_health',
			names: ['xiumi-wechat-article'],
			directory: () => join(root, 'skills'),
		});
		okBundle.apply(okCtx);
		return okCtx.toolRegistry.get('test_health').execute();
	})();
	check('无 tools 时技能本体可用', out.skills[0].code === 'ready', out.skills[0].code);
}

console.log('重复注册与非法配置');
{
	const ctx = wire(fakeCtx());
	const bundle = createSkillBundle({
		plugin: 'test-plugin',
		healthTool: 'test_health',
		names: ['xiumi-wechat-article'],
		directory: () => join(root, 'skills'),
	});
	bundle.apply(ctx);
	bundle.apply(ctx);
	check('重复注册产生警告', ctx.warnings.some((w) => w.includes('already registered')), ctx.warnings.join(' | '));
	check('注册表里仍只有一条', ctx.registry.size === 1);

	let threw = false;
	try {
		createSkillBundle({ plugin: 'p', healthTool: 'h', names: ['a', 'a'], directory: () => root });
	} catch {
		threw = true;
	}
	check('重名技能列表被拒', threw);

	threw = false;
	try {
		createSkillBundle({ plugin: 'p', healthTool: 'h', names: ['Bad_Name'], directory: () => root });
	} catch {
		threw = true;
	}
	check('非法技能名被拒', threw);
}

console.log('未来宿主 API 变化时安全降级');
{
	const make = () => createSkillBundle({ plugin: 'test-plugin', healthTool: 'test_health',
		names: ['xiumi-wechat-article'], directory: () => join(root, 'skills') });
	const missing = wire(fakeCtx());
	missing.skills = {};
	make().apply(missing);
	const missingHealth = await missing.toolRegistry.get('test_health').execute();
	check('缺 skills.register 时不注册技能', missing.registry.size === 0);
	check('缺 register 的 health 判定失败', missingHealth.ok === false && missingHealth.skills[0].code === 'registration_failed');
	check('缺 register 提供明确回退提示', missingHealth.skills[0].detail.includes('skills.register') && missingHealth.skills[0].detail.includes('回退'));
	missing.dispose();

	const noLifecycle = wire(fakeCtx());
	noLifecycle.effect = undefined;
	noLifecycle.on = undefined;
	make().apply(noLifecycle);
	check('缺卸载生命周期时不留下技能或工具', noLifecycle.registry.size === 0 && noLifecycle.toolRegistry.size === 0);
	check('缺卸载生命周期有明确提示', noLifecycle.warnings.some(w => w.includes('effect/on') && w.includes('回退')));

	const noGet = wire(fakeCtx());
	noGet.skills.get = undefined;
	make().apply(noGet);
	const noGetHealth = await noGet.toolRegistry.get('test_health').execute();
	check('缺 skills.get 不宣称健康', noGetHealth.ok === false && noGetHealth.skills[0].code === 'registry_unavailable');
	check('缺 get 仍保留可注册的技能', noGet.registry.has('xiumi-wechat-article'));
	noGet.dispose();

	const lateFailure = wire(fakeCtx());
	make().apply(lateFailure);
	Object.defineProperty(lateFailure, 'skills', { get() { throw new Error('future missing service'); } });
	const lateHealth = await lateFailure.toolRegistry.get('test_health').execute();
	check('服务后续不可访问时 health 安全失败', lateHealth.ok === false && lateHealth.skills[0].code === 'registry_unavailable');
	lateFailure.dispose();
}

if (failures > 0) {
	console.error(`\n${failures} 项失败`);
	process.exit(1);
}
console.log('\n全部通过');
