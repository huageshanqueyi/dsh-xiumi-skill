/** Run every test file in this directory; exit non-zero if any fails. */
import { spawnSync } from 'node:child_process';
import { readdirSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = fileURLToPath(new URL('.', import.meta.url));
const files = readdirSync(here).filter((name) => name.endsWith('.test.mjs')).sort();
let failed = 0;
for (const file of files) {
	console.log(`\n=== ${file} ===`);
	const result = spawnSync(process.execPath, [join(here, file)], { stdio: 'inherit' });
	if (result.status !== 0) failed += 1;
}
if (failed > 0) {
	console.error(`\n${failed} 个测试文件失败`);
	process.exit(1);
}
console.log(`\n${files.length} 个测试文件全部通过`);
