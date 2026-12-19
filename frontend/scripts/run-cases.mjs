import { spawnSync } from 'node:child_process';
import { readdirSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('../', import.meta.url));
const directory = path.join(root, 'tests');
const cases = readdirSync(directory)
  // DOM 用例通过 tests/safeHtml.html 在浏览器中运行。
  .filter(name => name.endsWith('.cases.js') && name !== 'safeHtml.cases.js')
  .sort()
  .map(name => path.join(directory, name));
const run = spawnSync(process.execPath, ['--test', ...cases], { cwd: root, stdio: 'inherit' });
if (run.error) throw run.error;
process.exitCode = run.status ?? 1;
