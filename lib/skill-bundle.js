/**
 * Dependency-free skill bundle: validate the SKILL.md files shipped in this
 * package, register them on the Host skill registry, and report health.
 *
 * Deliberately no third-party imports. A skill package must stay installable
 * from a bare checkout (`dsh plugin add owner/repo`) where no dependency has
 * been fetched yet; anything imported at module scope would break that path.
 */
import { createHash } from 'node:crypto';
import { readFileSync, statSync } from 'node:fs';
import { join, resolve } from 'node:path';

/** Public skill-name grammar: lowercase kebab-case. */
const SKILL_NAME = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;

const FRONTMATTER = /^\uFEFF?---[ \t]*\r?\n([\s\S]*?)\r?\n---[ \t]*(?:\r?\n|$)/;

function message(error) {
	return error instanceof Error ? error.message : String(error);
}

/** Strip one layer of matching quotes and undo the escapes we accept. */
function unquote(raw) {
	const text = raw.trim();
	if (text.length < 2) return text;
	const first = text[0];
	const last = text[text.length - 1];
	if ((first === '"' || first === "'") && last === first) {
		const body = text.slice(1, -1);
		if (first === "'") return body.replaceAll("''", "'");
		return body.replace(/\\(["\\nt])/g, (_match, ch) =>
			ch === 'n' ? '\n' : ch === 't' ? '\t' : ch,
		);
	}
	return text;
}

/**
 * Parse the flat frontmatter subset this package uses: scalar keys, plus one
 * level of nested map (`metadata:` followed by indented keys). A block scalar
 * or a deeper nesting is reported rather than silently misread.
 */
function parseFlat(text) {
	const result = { scalars: new Map(), nested: new Map(), problems: [] };
	let open = undefined;
	for (const rawLine of text.split(/\r?\n/)) {
		if (rawLine.trim() === '' || rawLine.trimStart().startsWith('#')) continue;
		const indent = rawLine.length - rawLine.trimStart().length;
		const line = rawLine.trim();
		const colon = line.indexOf(':');
		if (colon <= 0) {
			result.problems.push('无法解析的行：' + line.slice(0, 60));
			continue;
		}
		const key = line.slice(0, colon).trim();
		const value = line.slice(colon + 1);
		if (indent === 0) {
			if (value.trim() === '' || value.trim() === '|' || value.trim() === '>') {
				open = key;
				result.nested.set(key, new Map());
				if (value.trim() !== '') {
					result.problems.push(`字段 ${key} 使用了块标量，本包只支持单行值`);
				}
				continue;
			}
			open = undefined;
			result.scalars.set(key, unquote(value));
			continue;
		}
		if (open === undefined) {
			result.problems.push(`字段 ${key} 缩进错误：没有可归属的上层键`);
			continue;
		}
		const bucket = result.nested.get(open);
		if (!bucket) {
			result.problems.push(`字段 ${key} 缩进错误`);
			continue;
		}
		if (value.trim() === '') {
			result.problems.push(`字段 ${open}.${key} 目前只支持一层嵌套`);
			continue;
		}
		bucket.set(key, unquote(value));
	}
	return result;
}

/** Read and validate one SKILL.md. Returns either a parsed skill or a problem. */
function analyze(text) {
	const parsed = {
		name: '',
		description: '',
		whenToUse: undefined,
		metadata: undefined,
		invocation: { modelInvocable: true, userInvocable: true },
		content: text,
	};
	const match = FRONTMATTER.exec(text);
	if (!match) {
		return { parsed, error: '缺少完整的 YAML frontmatter（--- 分隔行）。' };
	}
	parsed.content = text.slice(match[0].length).trimStart();
	const flat = parseFlat(match[1]);
	if (flat.problems.length > 0) {
		return { parsed, error: 'frontmatter 无法解析：' + flat.problems.join('；') };
	}
	const scalars = flat.scalars;
	parsed.name = scalars.get('name') ?? '';
	parsed.description = scalars.get('description') ?? '';
	const whenToUse = scalars.get('whenToUse');
	if (whenToUse !== undefined && whenToUse !== '') parsed.whenToUse = whenToUse;
	const disable = scalars.get('disable-model-invocation');
	if (disable === 'true') parsed.invocation.modelInvocable = false;
	const userInvocable = scalars.get('user-invocable');
	if (userInvocable === 'false') parsed.invocation.userInvocable = false;
	const metadata = flat.nested.get('metadata');
	if (metadata !== undefined && metadata.size > 0) {
		parsed.metadata = Object.fromEntries(metadata);
	}
	if (!SKILL_NAME.test(parsed.name)) {
		return { parsed, error: 'name 必须为非空小写 kebab-case 名称，当前为「' + parsed.name + '」。' };
	}
	if (parsed.description.trim() === '') {
		return { parsed, error: 'description 必须为非空字符串。' };
	}
	if (parsed.content.trim() === '') {
		return { parsed, error: '技能正文为空。' };
	}
	return { parsed };
}

/** Public helper kept for tests and for the health tool's diagnostics. */
export function parseSkillFile(text) {
	return analyze(text).parsed;
}

function inspect(directory, name) {
	const file = join(directory, name, 'SKILL.md');
	let text;
	try {
		text = readFileSync(file, 'utf8');
	} catch (error) {
		return {
			check: { name, file, ok: false, code: 'unreadable', detail: 'SKILL.md 不可读取：' + message(error) },
		};
	}
	const result = analyze(text);
	const error =
		result.error ??
		(result.parsed.name === name ? undefined : 'frontmatter name 与技能目录名不一致：' + result.parsed.name);
	if (error) {
		return { check: { name, file, ok: false, code: 'invalid', detail: error } };
	}
	return {
		check: { name, file, ok: true, code: 'valid', detail: file },
		parsed: result.parsed,
		fingerprint: createHash('sha256').update(text).digest('hex'),
	};
}

function matchesRegistered(actual, expected) {
	return (
		actual !== undefined &&
		actual.name === expected.name &&
		actual.description === expected.description &&
		actual.content === expected.content &&
		actual.resourceBase?.kind === 'directory' &&
		resolve(actual.resourceBase.path) === resolve(expected.resourceBase.path)
	);
}

/**
 * @param {{plugin: string, healthTool: string, names: string[], directory: () => string, diagnose?: () => object}} options
 */
export function createSkillBundle(options) {
	const names = [...options.names];
	if (new Set(names).size !== names.length || names.some((name) => !SKILL_NAME.test(name))) {
		throw new Error('skill bundle requires unique kebab-case directory names');
	}
	const directory = () => resolve(options.directory());
	const inspectAll = () => names.map((name) => inspect(directory(), name));

	return {
		/** Disk-only check. Says nothing about whether the Host registered anything. */
		checkFiles() {
			return inspectAll().map((result) => result.check);
		},

		apply(ctx) {
			const registrations = new Map();
			const disposers = [];
			let disposed = false;
			const warn = (detail) => {
				const text = '[' + options.plugin + '] ' + detail;
				try {
					if (typeof ctx.logger?.warn === 'function') {
						ctx.logger.warn(text);
						return;
					}
				} catch { /* optional logger may be absent on newer hosts */ }
				console.warn(text);
			};
			const dispose = () => {
				if (disposed) return;
				disposed = true;
				for (const remove of disposers.splice(0).reverse()) {
					try {
						remove();
					} catch (error) {
						warn('卸载失败：' + message(error));
					}
				}
			};
			// Forward compatibility permits installation, not unknown host APIs.
			// Register nothing without a known lifecycle to clean it up.
			const remedy = '请升级插件或暂时回退至已验证的 DSH 版本，再重载。';
			let lifecycle = false;
			try {
				if (typeof ctx.effect === 'function') {
					ctx.effect(() => dispose);
					lifecycle = true;
				}
			} catch { /* try the documented dispose event as fallback */ }
			try {
				if (typeof ctx.on === 'function') {
					ctx.on('dispose', dispose);
					lifecycle = true;
				}
			} catch { /* the effect hook may still be installed */ }
			if (!lifecycle) {
				warn('DSH 宿主未提供兼容的卸载生命周期 API（effect/on），为避免残留注册，已停止激活。' + remedy);
				return;
			}
			let skillsService;
			try {
				const service = ctx.skills;
				if (typeof service?.register === 'function') skillsService = service;
			} catch { /* report through the registration health path below */ }

			for (const result of inspectAll()) {
				const registration = { definition: undefined, fingerprint: undefined, error: undefined };
				registrations.set(result.check.name, registration);
				if (!result.parsed || !result.fingerprint) {
					warn(result.check.name + '：' + result.check.detail);
					continue;
				}
				const definition = {
					...result.parsed,
					resourceBase: { kind: 'directory', path: join(directory(), result.check.name) },
					source: 'runtime',
				};
				try {
					if (!skillsService) throw new Error('DSH 宿主未提供兼容的 skills.register。' + remedy);
					const remove = skillsService.register(definition);
					if (typeof remove !== 'function') throw new Error('skills.register 未返回卸载函数。');
					disposers.push(remove);
					registration.definition = definition;
					registration.fingerprint = result.fingerprint;
				} catch (error) {
					registration.error = message(error);
					warn(result.check.name + ' 注册失败：' + registration.error);
				}
			}

			const health = async () => {
				const skills = [];
				for (const result of inspectAll()) {
					const registration = registrations.get(result.check.name);
					let registered = false;
					let registryChecked = false;
					let registryError;
					if (!disposed && registration?.definition) {
						try {
							const currentSkills = ctx.skills;
							if (typeof currentSkills?.get !== 'function') {
								registryError = '宿主未提供 skills.get，无法确认技能是否实际生效。' + remedy;
							} else {
								registered = matchesRegistered(
									await currentSkills.get(result.check.name),
									registration.definition,
								);
								registryChecked = true;
							}
						} catch (error) {
							registryError = '读取宿主技能注册表失败：' + message(error) + '。' + remedy;
						}
					}
					let code = 'ready';
					let detail = result.check.file;
					let reloadRequired = false;
					if (disposed) {
						code = 'disposed';
						registered = false;
						detail = '插件已卸载。';
						reloadRequired = true;
					} else if (!result.check.ok) {
						code = result.check.code;
						detail = result.check.detail;
					} else if (registration?.error) {
						code = 'registration_failed';
						detail = '加载时注册失败：' + registration.error;
						reloadRequired = true;
					} else if (!registration?.definition) {
						code = 'not_registered';
						detail = '文件现已有效，但加载时未注册；请重载插件。';
						reloadRequired = true;
					} else if (result.fingerprint !== registration.fingerprint) {
						code = 'changed';
						detail = '文件已变化，当前注册仍是加载时版本；请重载插件。';
						reloadRequired = true;
					} else if (registryError) {
						code = 'registry_unavailable';
						detail = registryError;
					} else if (!registered) {
						code = 'inactive';
						detail = '宿主注册表中的技能缺失或已被其他内容替代；请重载插件。';
						reloadRequired = true;
					}
					skills.push({
						...result.check,
						ok: code === 'ready',
						code,
						detail,
						fileOk: result.check.ok,
						registered,
						registryChecked,
						reloadRequired,
					});
				}
				let installation;
				if (options.diagnose) {
					try { installation = options.diagnose(); }
					catch { installation = { activeAligned: false, warnings: ['版本检查无法完成，请核对安装目录。'] }; }
				}
				return {
					ok: !disposed && skills.every((skill) => skill.ok) && installation?.activeAligned !== false,
					plugin: options.plugin, skills, ...(installation ? { installation } : {}),
				};
			};

			// The health tool is optional. `inject` will not list `tools` because a
			// hard dependency on it would drop the whole plugin (and the skill) on a
			// host with no tool registry. Cordis throws when an undeclared service is
			// read, so the current context is tried behind a try, and a nested fiber
			// is started when `tools` is merely late rather than absent.
			const defineHealthTool = (toolsService, ownEffect) => {
				let remove;
				try {
					remove = toolsService.register({
						name: options.healthTool,
						description:
							options.plugin +
							' 自检：重新验证随包技能文件与宿主注册状态。文件改动或修复后提示重载；自检不修改注册表。',
						parameters: { type: 'object', properties: {} },
						output: {
							schema: { type: 'object', additionalProperties: true },
							render(_args, value) {
								const result = value;
								const lines = [
									options.plugin +
										' 自检' +
										(result.ok ? '：技能资源完整且已注册。' : '：发现技能文件或注册状态异常。'),
								];
								for (const skill of result.skills) {
									lines.push('- ' + skill.name + '：' + (skill.ok ? '✅' : '❌ ' + skill.detail));
									lines.push('  资源根目录：' + resolve(skill.file, '..'));
								}
								if (result.installation) {
									const info = result.installation;
									lines.push('插件版本：' + (info.expectedVersion ?? '未知'));
									for (const copy of info.copies ?? []) {
										lines.push('- ' + copy.locations.join(' / ') + '：'
											+ (copy.packageVersion ?? '文件版') + ' / SKILL ' + (copy.skillVersion ?? '未知')
											+ ' [' + copy.status + '] ' + copy.directory);
									}
									for (const warning of info.warnings ?? []) lines.push('⚠ ' + warning);
								}
								return [{ type: 'text', text: lines.join('\n') }];
							},
						},
						execute: health,
					});
					if (typeof remove !== 'function') throw new Error('tools.register 未返回卸载函数。');
				} catch (error) {
					warn('自检工具未注册：' + message(error));
					return;
				}
				// Let the owning fiber dispose the tool; fall back to our own list.
				if (typeof ownEffect === 'function') ownEffect(remove);
				else disposers.push(remove);
			};

			const readTools = () => {
				try {
					const service = ctx.tools;
					return typeof service?.register === 'function' ? service : undefined;
				} catch {
					return undefined;
				}
			};

			const present = readTools();
			if (present !== undefined) {
				defineHealthTool(present);
			} else if (typeof ctx.plugin === 'function') {
				try {
					// `tools` may simply not be mounted yet. A child fiber waits for it
					// and keeps the tool's lifetime tied to this plugin.
					ctx.plugin({
						name: options.plugin + '-health',
						inject: ['tools'],
						apply(inner) {
							defineHealthTool(inner.tools, (remove) => inner.effect?.(() => remove));
						},
					});
				} catch (error) {
					warn('自检工具不可用：' + message(error));
				}
			}
		},
	};
}

/** Exposed so the Host can report the resolved resource directory. */
export function describeBundleDir(directory) {
	try {
		return statSync(directory).isDirectory() ? directory : undefined;
	} catch {
		return undefined;
	}
}
