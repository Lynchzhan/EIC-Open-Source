import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const read = (name) => fs.readFileSync(path.join(root, 'src', name), 'utf8');
const css = read('app/layouts/ConsoleLayout.css');
const rules = Array.from(css.matchAll(/([^{}]+)\{([^{}]*)\}/g));
const rule = (selector, declaration) => rules.some(([, selectors, body]) =>
  selectors.trim() === selector && declaration.test(body));

assert.match(read('main.js'), /import '\.\/shared\/styles\/tokens\.css'/);
const layout = read('app/layouts/ConsoleLayout.vue');
assert.match(layout, /class="console-workspace"/);
assert.match(layout, /@import '\.\/ConsoleLayout\.css'/);
for (const name of ['components/ai/AgentWorkspace.vue', 'pages/ai/KnowledgeBaseManagement.vue', 'pages/ai/MyAITasks.vue']) {
  assert.match(read(name), /<header class="[^"]*\beic-page-toolbar\b[^"]*"/, name);
}
assert.ok(rule('.console-workspace .eic-page-toolbar', /grid-template-columns:\s*minmax\(0,1fr\)/));
assert.ok(rule('.console-workspace .eic-page-toolbar > p', /text-align:\s*center/));
assert.ok(rule('.console-workspace > .ai-chat-container', /height:\s*calc\(100dvh - var\(--console-header-height\)\)/));
assert.ok(rule('.is-chat-page .console-workspace > .ai-chat-container', /min-height:\s*0/));

const tokens = read('shared/styles/tokens.css');
const token = (name) => tokens.match(new RegExp(`${name}:\\s*(#[0-9a-f]{6})`, 'i'))[1];
const luminance = (hex) => {
  const rgb = hex.slice(1).match(/../g).map((x) => parseInt(x, 16) / 255)
    .map((x) => x <= .04045 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4);
  return rgb[0] * .2126 + rgb[1] * .7152 + rgb[2] * .0722;
};
const contrast = (a, b) => {
  const values = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (values[0] + .05) / (values[1] + .05);
};
for (const name of ['--eic-text', '--eic-text-secondary', '--eic-muted', '--eic-primary-dark']) {
  assert.ok(contrast(token(name), '#ffffff') >= 4.5, name);
  assert.ok(contrast(token(name), '#edf4fc') >= 4.5, name + ' table header');
}
assert.ok(contrast('#ffffff', token('--eic-primary-dark')) >= 4.5);
console.log(JSON.stringify({ passed: 19, scope: 'layout-css-contract-and-token-contrast',
  browserRequired: true }));
