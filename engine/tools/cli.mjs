import { readFile, stat } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { bundleJsonSchema, compileProduction, ContractError, loadBundle, preflight, CORE_CAPABILITIES } from '../dist/index.js';

async function readBounded(path) {
  const info = await stat(path);
  if (!info.isFile()) throw new ContractError('INPUT_NOT_FILE');
  if (info.size > 1048576) throw new ContractError('INPUT_TOO_LARGE');
  return readFile(path, 'utf8');
}
try {
  const [command, path, ...choices] = process.argv.slice(2);
  if (command === 'schema' && path === undefined) {
    console.log(JSON.stringify(bundleJsonSchema, null, 2));
  } else if (command === 'demo' && path === undefined) {
    const fixture = fileURLToPath(new URL('../fixtures/bridge-scene.json', import.meta.url));
    console.log(JSON.stringify(compileProduction(await loadBundle(await readBounded(fixture)), ['reveal', 'finish']), null, 2));
  } else if (command === 'validate' && path && choices.length === 0) {
    const bundle = await loadBundle(await readBounded(path));
    console.log(JSON.stringify({ valid: true, digest: bundle.digest, compatibility: preflight(bundle, CORE_CAPABILITIES) }, null, 2));
  } else if (command === 'video' && path && choices.length > 0) {
    console.log(JSON.stringify(compileProduction(await loadBundle(await readBounded(path)), choices), null, 2));
  } else {
    console.error('Usage: cli.mjs demo | schema | validate INPUT | video INPUT CHOICE...');
    process.exitCode = 2;
  }
} catch (error) {
  // Never echo source text, credentials or native filesystem error paths.
  console.error(error instanceof ContractError ? error.message : 'INPUT_OR_RUNTIME_ERROR');
  process.exitCode = 1;
}
