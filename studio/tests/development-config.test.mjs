import assert from 'node:assert/strict';
import { builtinModules } from 'node:module';
import { readFileSync, readdirSync } from 'node:fs';
import { dirname, extname, join } from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';
import { ESLint } from 'eslint';
import ts from '@typescript/typescript6';

const root = dirname(dirname(fileURLToPath(import.meta.url)));
const nodeModules = new Set(builtinModules.map((name) => name.replace(/^node:/, '')));

function nodeImportViolations(text, fileName = 'probe.ts') {
  const kind = ['.tsx', '.jsx'].includes(extname(fileName)) ? ts.ScriptKind.TSX : ts.ScriptKind.TS;
  const source = ts.createSourceFile(fileName, text, ts.ScriptTarget.Latest, true, kind);
  const violations = [];
  function inspectSpecifier(specifier) {
    if (!specifier) return;
    const bare = specifier.replace(/^node:/, '').split('/')[0];
    if (specifier.startsWith('node:') || nodeModules.has(bare)) violations.push(specifier);
  }
  function visit(node) {
    if ((ts.isImportDeclaration(node) || ts.isExportDeclaration(node))
        && node.moduleSpecifier && ts.isStringLiteralLike(node.moduleSpecifier)) {
      inspectSpecifier(node.moduleSpecifier.text);
    }
    if (ts.isCallExpression(node) && node.expression.kind === ts.SyntaxKind.ImportKeyword
        && node.arguments.length === 1 && ts.isStringLiteralLike(node.arguments[0])) {
      inspectSpecifier(node.arguments[0].text);
    }
    ts.forEachChild(node, visit);
  }
  visit(source);
  return violations;
}

test('TypeScript compatibility AST guard detects static, export and dynamic Node imports', () => {
  const violations = nodeImportViolations(
    "import fs from 'node:fs'; export * from 'path'; const x = import('fs/promises');",
  );
  assert.deepEqual(violations, ['node:fs', 'path', 'fs/promises']);
});

test('browser source contains no Node built-in imports', () => {
  const violations = [];
  function visit(directory) {
    for (const entry of readdirSync(directory, { withFileTypes: true })) {
      const path = join(directory, entry.name);
      if (entry.isDirectory()) visit(path);
      else if (entry.isFile() && ['.ts', '.tsx', '.js', '.jsx'].includes(extname(entry.name))) {
        for (const specifier of nodeImportViolations(readFileSync(path, 'utf8'), path)) {
          violations.push({ path: path.slice(root.length + 1).replaceAll('\\', '/'), specifier });
        }
      }
    }
  }
  visit(join(root, 'src'));
  assert.deepEqual(violations, []);
});

const eslint = new ESLint({ cwd: root, overrideConfigFile: join(root, 'eslint.config.js') });

test('Node tooling lint retains Node globals and built-ins', async () => {
  const [result] = await eslint.lintText("export { readFile } from 'node:fs'; console.log(process.version);", {
    filePath: join(root, 'scripts', '__node_boundary_probe__.mjs'),
  });
  assert.deepEqual(result.messages, []);
});
