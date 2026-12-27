/** Read/validate/export only; no filesystem writes or external process/provider execution. */
import { open, lstat } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import {
  loadComposition, bindComposition, resolveComposition, exportCompositionText, exportPerformanceDraft,
  compositionJsonSchema,
} from '../dist/composition.js';
import { loadCharacter, loadPortrayal } from '../dist/artifacts.js';
import { ContractError } from '../dist/validation.js';
import { parseCompositionJson } from '../dist/composition-contracts.js';

async function readBounded(path) {
  const before = await lstat(path);
  if (!before.isFile() || before.isSymbolicLink()) throw new ContractError('INPUT_NOT_REGULAR_FILE');
  if (before.size > 1048576) throw new ContractError('INPUT_TOO_LARGE');
  const handle = await open(path, 'r');
  try {
    const stat = await handle.stat();
    if (!stat.isFile() || stat.dev !== before.dev || stat.ino !== before.ino) throw new ContractError('INPUT_CHANGED');
    const buffer = Buffer.alloc(1048577);
    let used = 0;
    while (used < buffer.length) {
      const { bytesRead } = await handle.read(buffer, used, buffer.length - used, null);
      if (!bytesRead) break;
      used += bytesRead;
    }
    if (used > 1048576) throw new ContractError('INPUT_TOO_LARGE');
    return new TextDecoder('utf-8', { fatal: true }).decode(buffer.subarray(0, used));
  } finally { await handle.close(); }
}
async function selectedFromFiles(compositionPath, castPath, selectionPath) {
  const composition = await loadComposition(await readBounded(compositionPath));
  const catalog = parseCompositionJson(await readBounded(castPath));
  if (!Array.isArray(catalog) || catalog.length < 1 || catalog.length > 32) throw new ContractError('INVALID_CAST_CATALOG');
  const artifacts = [];
  const seen = new Set();
  for (const value of catalog) {
    if (!value || typeof value !== 'object' || Array.isArray(value)) throw new ContractError('INVALID_CAST_CATALOG');
    const loader = value.schema === 'yayay.character/0.1' ? loadCharacter
      : value.schema === 'yayay.portrayal/0.1' ? loadPortrayal : null;
    if (!loader) throw new ContractError('INVALID_CAST_SCHEMA');
    const artifact = await loader(JSON.stringify(value));
    const key = `${artifact.data.schema}:${artifact.data.id}:${artifact.data.revision}`;
    if (seen.has(key)) throw new ContractError('DUPLICATE_CAST_SNAPSHOT');
    seen.add(key);
    if (composition.data.cast.some(c => `yayay.${c.kind}/0.1:${c.id}:${c.revision}` === key)) artifacts.push(artifact);
  }
  const bound = bindComposition(composition, artifacts);
  return resolveComposition(bound, await readBounded(selectionPath));
}
try {
  const [command, ...args] = process.argv.slice(2);
  if (command === 'schema' && args.length === 0) console.log(JSON.stringify(compositionJsonSchema, null, 2));
  else if (command === 'validate' && args.length === 1) {
    const composition = await loadComposition(await readBounded(args[0]));
    console.log(JSON.stringify({ validSource: true, digest: composition.digest, castBound: false, selectionResolved: false }));
  } else if (command === 'export' && args.length === 4 && ['manuscript', 'screenplay', 'performance'].includes(args[0])) {
    const selected = await selectedFromFiles(args[1], args[2], args[3]);
    const output = args[0] === 'performance' ? exportPerformanceDraft(selected) : exportCompositionText(selected, args[0]);
    console.log(JSON.stringify(output, null, 2));
  } else if (command === 'demo' && args.length === 1) {
    const directory = new URL('../fixtures/composition/', import.meta.url);
    const cases = JSON.parse(await readBounded(fileURLToPath(new URL('cases.json', directory))));
    const example = cases.find(c => c.name === args[0]);
    if (!example) throw new ContractError('UNKNOWN_EXAMPLE');
    const selected = await selectedFromFiles(fileURLToPath(new URL(example.composition, directory)),
      fileURLToPath(new URL('characters.json', directory)), fileURLToPath(new URL(example.selection, directory)));
    const output = example.format === 'performance' ? exportPerformanceDraft(selected)
      : exportCompositionText(selected, example.format);
    console.log(JSON.stringify(output, null, 2));
  } else {
    console.error('Usage: composition-cli.mjs schema | validate INPUT | demo NAME | export FORMAT COMPOSITION CAST_CATALOG SELECTION');
    process.exitCode = 2;
  }
} catch (error) {
  console.error(error instanceof ContractError ? error.code : 'INPUT_OR_RUNTIME_ERROR');
  process.exitCode = 1;
}
