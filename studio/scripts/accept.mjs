import { existsSync, readFileSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, join, relative } from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { assertFreshBrowserOutput, passedBrowserReport, prepareAcceptanceRun, probePort, sha256, snapshot, supportedNode } from './acceptance-preflight.mjs';

// This repository's fixed two-command procedure, not a general command executor.
// Playwright owns the preview server and browsers; no custom process tree killer.
const root = dirname(dirname(fileURLToPath(import.meta.url)));
const workspaceRoot = join(root, '..');
const engineRoot = join(workspaceRoot, 'engine');
const require = createRequire(import.meta.url);
let run;
const result = {
  scope: 'yayay-studio-authoring-workflow',
  status: 'BLOCKED',
  startedAt: new Date().toISOString(),
  environment: { node: process.versions.node, platform: process.platform, arch: process.arch },
  checks: { prerequisites: 'NOT_RUN', build: 'NOT_RUN', browser: 'NOT_RUN', cleanup: 'NOT_RUN' },
  blockers: [],
  errors: [],
  source: null,
  engineSource: null,
  workspace: null,
  artifact: null,
};

function execute(label, cli, args, timeout) {
  const command = [process.execPath, cli, ...args];
  const child = spawnSync(command[0], command.slice(1), {
    cwd: root,
    env: { ...process.env, TEMPLATE_ACCEPTANCE_DIR: run },
    encoding: 'utf8', timeout, maxBuffer: 4 * 1024 * 1024,
  });
  const stdout = child.stdout ?? '';
  const stderr = child.stderr ?? '';
  writeFileSync(join(run, `${label}.stdout.log`), stdout);
  writeFileSync(join(run, `${label}.stderr.log`), stderr);
  process.stdout.write(stdout);
  process.stderr.write(stderr);
  return {
    command: ['node', relative(root, cli).replaceAll('\\', '/'), ...args],
    exitCode: child.status, signal: child.signal,
    error: child.error?.message ?? null,
    stdoutFile: `${label}.stdout.log`, stderrFile: `${label}.stderr.log`,
  };
}

async function accept() {
  try {
    run = prepareAcceptanceRun(root);
    result.source = await snapshot(root);
    result.engineSource = await snapshot(engineRoot);
    const workspacePackage = join(workspaceRoot, 'package.json');
    const workspaceDefinition = join(workspaceRoot, 'pnpm-workspace.yaml');
    const workspaceLock = join(workspaceRoot, 'pnpm-lock.yaml');
    result.workspace = {
      packageSha256: existsSync(workspacePackage) ? sha256(readFileSync(workspacePackage)) : null,
      definitionSha256: existsSync(workspaceDefinition) ? sha256(readFileSync(workspaceDefinition)) : null,
      lockfileSha256: existsSync(workspaceLock) ? sha256(readFileSync(workspaceLock)) : null,
    };
    const manifest = JSON.parse(readFileSync(join(root, 'package.json'), 'utf8'));
    result.manifestSha256 = sha256(readFileSync(join(root, 'package.json')));
    result.expectedPackageManager = manifest.packageManager;
    result.environment.packageManagerAgent = process.env.npm_config_user_agent ?? null;
    const actualPnpm = /(?:^|\s)pnpm\/([^\s]+)/.exec(process.env.npm_config_user_agent ?? '')?.[1];
    if (!supportedNode(process.versions.node)) result.blockers.push('Requires Node >=24.18.0 <25.0.0.');
    if (`pnpm@${actualPnpm}` !== manifest.packageManager) result.blockers.push(`Run pnpm accept with ${manifest.packageManager}.`);
    const lock = workspaceLock;
    if (!existsSync(lock)) result.blockers.push('Missing root workspace pnpm-lock.yaml; generate it with the declared pnpm line before acceptance.');
    else result.lockfileSha256 = sha256(readFileSync(lock));

    let viteCli;
    let playwrightCli;
    for (const name of ['react', 'react-dom', 'vite', '@playwright/test']) {
      try {
        const path = require.resolve(`${name}/package.json`);
        const installed = JSON.parse(readFileSync(path, 'utf8'));
        const expected = manifest.dependencies?.[name] ?? manifest.devDependencies?.[name];
        if (installed.version !== expected) result.blockers.push(`${name} version differs from exact declaration.`);
        if (name === 'vite') viteCli = join(dirname(path), 'bin/vite.js');
        if (name === '@playwright/test') playwrightCli = join(dirname(path), 'cli.js');
      } catch {
        result.blockers.push(`Missing installed package: ${name}.`);
      }
    }
    if (playwrightCli) {
      const { chromium } = require('@playwright/test');
      try {
        const browser = await chromium.launch({ channel: 'msedge', headless: true });
        await browser.close();
      } catch {
        result.blockers.push('Microsoft Edge is unavailable to Playwright on this machine.');
      }
    }
    result.initialPortProbe = await probePort();
    if (!result.initialPortProbe.available) result.blockers.push(`Acceptance port is unavailable (${result.initialPortProbe.code}); existing listeners are untouched.`);
    if (result.blockers.length) {
      result.checks.prerequisites = 'BLOCKED';
      return;
    }
    result.checks.prerequisites = 'PASS';

    result.build = execute('build', viteCli, ['build'], 120_000);
    if (result.build.exitCode !== 0 || result.build.error || result.build.signal) {
      result.status = 'FAIL';
      result.checks.build = 'FAIL';
      result.errors.push('Production build failed; browser suite was not started.');
      return;
    }
    result.checks.build = 'PASS';
    result.artifact = await snapshot(join(root, 'dist'), true);
    assertFreshBrowserOutput(run);
    result.browser = execute('browser', playwrightCli, ['test'], 90_000);
    result.checks.browser = 'FAIL';
    result.status = 'FAIL';
    const reportPath = join(run, 'playwright.json');
    if (existsSync(reportPath)) {
      const report = JSON.parse(readFileSync(reportPath, 'utf8'));
      result.browser.stats = report.stats;
      result.browser.runnerErrors = report.errors ?? [];
      if (result.browser.exitCode === 0 && !result.browser.error && !result.browser.signal
          && passedBrowserReport(report)) {
        result.checks.browser = 'PASS';
      }
    } else {
      result.errors.push('No complete Playwright report; browser scope cannot pass.');
    }

    // A framework return is not independent proof of every possible descendant.
    // Preserve runner errors/timeouts; never kill another process to free this port.
    result.finalPortProbe = await probePort();
    result.cleanupEvidence = 'Playwright lifecycle completion and post-run bind probe; no independent PID census.';
    result.checks.cleanup = result.browser.error || result.browser.signal ? 'BLOCKED'
      : result.finalPortProbe.available ? 'PASS' : 'FAIL';
    if (result.checks.cleanup !== 'PASS') result.errors.push('Owned cleanup could not be fully substantiated; inspect retained diagnostics.');
    if (result.checks.browser === 'PASS' && result.checks.cleanup === 'PASS') result.status = 'PASS';
  } catch (error) {
    result.errors.push(error instanceof Error ? error.message : String(error));
    result.status = result.checks.build === 'NOT_RUN' ? 'BLOCKED' : 'FAIL';
  } finally {
    if (!run) {
      console.error('BLOCKED: acceptance evidence could not be created; no receipt was written.');
      for (const error of result.errors) console.error(`BLOCKED: ${error}`);
      process.exitCode = 2;
    } else {
      try {
        if (result.source && (await snapshot(root)).digest !== result.source.digest) {
          result.errors.push('Studio source changed during the attempt.');
          result.status = 'BLOCKED';
        }
        if (result.engineSource && (await snapshot(engineRoot)).digest !== result.engineSource.digest) {
          result.errors.push('Engine source changed during the attempt.');
          result.status = 'BLOCKED';
        }
        if (result.workspace) {
          const currentWorkspace = {
            packageSha256: existsSync(join(workspaceRoot, 'package.json')) ? sha256(readFileSync(join(workspaceRoot, 'package.json'))) : null,
            definitionSha256: existsSync(join(workspaceRoot, 'pnpm-workspace.yaml')) ? sha256(readFileSync(join(workspaceRoot, 'pnpm-workspace.yaml'))) : null,
            lockfileSha256: existsSync(join(workspaceRoot, 'pnpm-lock.yaml')) ? sha256(readFileSync(join(workspaceRoot, 'pnpm-lock.yaml'))) : null,
          };
          if (JSON.stringify(currentWorkspace) !== JSON.stringify(result.workspace)) {
            result.errors.push('Workspace package/definition/lock changed during the attempt.');
            result.status = 'BLOCKED';
          }
        }
        result.finishedAt = new Date().toISOString();
        writeFileSync(join(run, 'result.json'), `${JSON.stringify(result, null, 2)}\n`);
        console.log(`${result.status}: ${relative(root, run).replaceAll('\\', '/')}/result.json`);
        for (const blocker of result.blockers) console.error(`BLOCKED: ${blocker}`);
        process.exitCode = result.status === 'PASS' ? 0 : result.status === 'BLOCKED' ? 2 : 1;
      } catch (error) {
        console.error('BLOCKED: evidence finalization failed.', error);
        process.exitCode = 2;
      }
    }
  }
}

await accept();
