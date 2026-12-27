import assert from 'node:assert/strict';
import { createServer } from 'node:net';
import { mkdtemp, mkdir, writeFile, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { passedBrowserReport, probePort, sha256, snapshot, supportedNode } from '../scripts/acceptance-preflight.mjs';

// These are narrow harness-unit checks, not application/browser qualification.
test('Node execution range accepts the selected baseline and newer 24.x', () => {
  assert.equal(supportedNode('24.18.0'), true);
  assert.equal(supportedNode('24.21.0'), true);
});
test('Node execution range rejects older, different-major and malformed values', () => {
  for (const version of ['22.16.0', '24.17.9', '25.0.0', '24.18.0-rc.1', 'unknown']) {
    assert.equal(supportedNode(version), false);
  }
});
test('an occupied listener is refused and left listening', async () => {
  const sentinel = createServer();
  await new Promise((resolve, reject) => { sentinel.once('error', reject); sentinel.listen(0, '127.0.0.1', resolve); });
  const { port } = sentinel.address();
  try {
    assert.deepEqual(await probePort(port), { available: false, code: 'EADDRINUSE' });
    assert.equal(sentinel.listening, true);
  } finally {
    await new Promise((resolve, reject) => sentinel.close((error) => error ? reject(error) : resolve()));
  }
  assert.equal((await probePort(port)).available, true);
});
test('a successful free-port probe closes its own listener', async () => {
  assert.equal((await probePort(0)).available, true);
});
test('SHA-256 is standard, not a supplied success claim', () => {
  assert.equal(sha256('abc'), 'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad');
});
test('source identity includes source changes but excludes generated report residue', async () => {
  const root = await mkdtemp(join(tmpdir(), 'template-preflight-'));
  try {
    await writeFile(join(root, 'input.txt'), 'original\n');
    const first = await snapshot(root);
    await mkdir(join(root, 'reports'));
    await writeFile(join(root, 'reports/result.json'), '{"status":"PASS"}\n');
    assert.equal((await snapshot(root)).digest, first.digest);
    await writeFile(join(root, 'input.txt'), 'changed\n');
    assert.notEqual((await snapshot(root)).digest, first.digest);
  } finally {
    await rm(root, { recursive: true, force: true }); // Exact mkdtemp root owned by this test.
  }
});

function browserReport() {
  return {
    stats: { expected: 1, unexpected: 0, skipped: 0, flaky: 0 }, errors: [],
    suites: [{ specs: [{ tests: [{ expectedStatus: 'passed', results: [{ status: 'passed', retry: 0 }] }] }] }],
  };
}
test('the browser report guard accepts only actually executed success', () => {
  assert.equal(passedBrowserReport(browserReport()), true);
});
test('zero scenarios and skipped or flaky totals cannot qualify', () => {
  assert.equal(passedBrowserReport({ suites: [], errors: [], stats: { expected: 0, unexpected: 0, skipped: 0, flaky: 0 } }), false);
  for (const key of ['skipped', 'flaky', 'unexpected']) {
    const report = browserReport(); report.stats[key] = 1;
    assert.equal(passedBrowserReport(report), false);
  }
});
test('expected failures and retry history cannot qualify as baseline success', () => {
  const expectedFailure = browserReport();
  const child = expectedFailure.suites[0].specs[0].tests[0];
  child.expectedStatus = 'failed'; child.results[0].status = 'failed';
  assert.equal(passedBrowserReport(expectedFailure), false);
  const retried = browserReport(); retried.suites[0].specs[0].tests[0].results[0].retry = 1;
  assert.equal(passedBrowserReport(retried), false);
});
test('runner errors cannot be hidden by a successful test', () => {
  const report = browserReport(); report.errors.push({ message: 'teardown failed' });
  assert.equal(passedBrowserReport(report), false);
});
