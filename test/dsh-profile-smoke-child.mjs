/** Boot the isolated DSH profile through the real runtime (no model requests). */
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { createRequire } from 'node:module';
import { isAbsolute, join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
const [prefix, profile, phase] = process.argv.slice(2);
assert.ok(prefix && profile && ['present', 'absent'].includes(phase));
const fromDsh = createRequire(resolve(prefix, 'node_modules/@deepseek-ai/dsh/package.json'));
const load = (name) => import(pathToFileURL(fromDsh.resolve(name)).href);
const [{ runProfile }, { loadLayeredEnv }] = await Promise.all([
  load('@deepseek-ai/dsh/profile-boot'), load('@deepseek-ai/dsh-app-boot'),
]);
let ctx;
try {
  ({ ctx } = await runProfile({ environment: loadLayeredEnv('dsh'), profile, patchFiles: [], args: [] }));
  const skill = await ctx.skills.get('xiumi-wechat-article');
  const tool = ctx.tools.get('xiumi_skill_health');
  if (phase === 'absent') {
    assert.equal(skill, undefined);
    assert.equal(tool, undefined);
  } else {
    assert.equal(skill?.source, 'runtime');
    assert.equal(skill?.invocation.userInvocable, true);
    assert.equal(skill?.resourceBase?.kind, 'directory');
    assert.ok(isAbsolute(skill.resourceBase.path));
    assert.match(await readFile(join(skill.resourceBase.path, 'SKILL.md'), 'utf8'), /name: xiumi-wechat-article/);
    assert.ok(tool);
    const batch = await ctx.tools.execute({
      calls: [{ type: 'tool-call', id: 'xiumi-profile-health', name: 'xiumi_skill_health', arguments: '{}' }],
      signal: AbortSignal.timeout(30_000),
    });
    const result = batch.results[0].result;
    assert.equal(result.isError, false);
    assert.equal(result.value.ok, true);
    assert.equal(result.value.skills[0].registered, true);
    assert.equal(result.value.skills[0].code, 'ready');
  }
} finally {
  if (ctx) await Promise.race([ctx.fiber.dispose().catch(() => undefined), new Promise(r => setTimeout(r, 1500))]);
}
process.stdout.write('XIUMI_PROFILE_OK=' + phase + '\n', () => process.exit(0));
