/** Explicit local export. Does not render, fetch providers, install tools or overwrite files. */
import { constants } from 'node:fs';
import { createHash } from 'node:crypto';
import { lstat, mkdir, open, realpath, unlink, writeFile } from 'node:fs/promises';
import { dirname, isAbsolute, join, relative, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { loadCharacter, loadPortrayal } from '../dist/artifacts.js';
import { loadRelease } from '../dist/releases.js';
import { loadStory } from '../dist/story-contracts.js';
import { ContractError, parseJson } from '../dist/validation.js';
import { compileAiVideo, parseAiVideoBinding, validateMediaPath } from '../dist/adapters/ai-video.js';

export async function boundedRead(path, maximum) {
  const info = await lstat(path);
  if (!info.isFile() || info.isSymbolicLink()) throw new ContractError('INPUT_NOT_REGULAR_FILE');
  if (info.size > maximum) throw new ContractError('INPUT_TOO_LARGE');
  const handle = await open(path, constants.O_RDONLY | (constants.O_NOFOLLOW ?? 0));
  try {
    const current = await handle.stat();
    if (!current.isFile() || current.size > maximum) throw new ContractError('INPUT_TOO_LARGE');
    const chunks = [];
    let total = 0;
    while (true) {
      const part = Buffer.alloc(Math.min(65536, maximum + 1 - total));
      const {bytesRead} = await handle.read(part, 0, part.length, null);
      if (bytesRead === 0) break;
      chunks.push(part.subarray(0, bytesRead));
      total += bytesRead;
      if (total > maximum) throw new ContractError('INPUT_TOO_LARGE');
    }
    return Buffer.concat(chunks, total);
  } finally { await handle.close(); }
}
async function relativeInput(root, path, suffixes) {
  validateMediaPath(path, suffixes);
  let cursor = root;
  const parts = path.split('/');
  for (const [i, part] of parts.entries()) {
    cursor = join(cursor, part);
    const info = await lstat(cursor);
    if (info.isSymbolicLink() || (i < parts.length - 1 && !info.isDirectory())) throw new ContractError('LINKED_INPUT_REJECTED');
  }
  const resolved = await realpath(cursor);
  const rel = relative(root, resolved);
  if (isAbsolute(rel) || rel === '..' || rel.startsWith(`..${process.platform === 'win32' ? '\\' : '/'}`)) {
    throw new ContractError('INPUT_OUTSIDE_ROOT');
  }
  return resolved;
}
const utf8 = bytes => new TextDecoder('utf-8', {fatal:true}).decode(bytes);

export async function exportAiVideo(storyFile, releaseFile, bindingFile, inputRoot, destination) {
  const sourceLimit = 1_048_576;
  const root = await realpath(inputRoot);
  if (!(await lstat(root)).isDirectory()) throw new ContractError('INPUT_ROOT_NOT_DIRECTORY');
  const [storyText, releaseText, bindingText] = await Promise.all(
    [storyFile,releaseFile,bindingFile].map(async path => utf8(await boundedRead(path,sourceLimit))));
  const story = await loadStory(storyText), release = await loadRelease(releaseText);
  const binding = parseAiVideoBinding(bindingText);
  const characters = [];
  for (const entry of binding.characters) {
    const path = await relativeInput(root,entry.artifactPath,['.json']);
    const text = utf8(await boundedRead(path,sourceLimit));
    const value = parseJson(text);
    const artifact = value?.schema === 'yayay.portrayal/0.1' ? await loadPortrayal(text) : await loadCharacter(text);
    characters.push({roleId:entry.roleId,artifact});
  }
  const result = await compileAiVideo(story,release,characters,bindingText);
  const media = [];
  let total = 0;
  for (const ref of result.media) {
    const path = await relativeInput(root,ref.path,['.png','.jpg','.jpeg','.wav']);
    const bytes = await boundedRead(path,32 * 1024 * 1024);
    total += bytes.length;
    if (total > 128 * 1024 * 1024) throw new ContractError('MEDIA_BUDGET');
    if (createHash('sha256').update(bytes).digest('hex') !== ref.sha256) throw new ContractError('MEDIA_HASH_MISMATCH');
    media.push({...ref,bytes});
  }
  // Exclusive directory ownership. Failures retain a marker; no rollback deletes user data.
  const out = resolve(destination);
  await mkdir(out);
  await writeFile(join(out,'.incomplete'),'Export did not finish. Retry at a new destination.\n',{flag:'wx'});
  const production = join(out,'production');
  await mkdir(production);
  // ai-video itself rejects this marker, including after abrupt process termination.
  await writeFile(join(production,'.importing'),'incomplete',{flag:'wx'});
  for (const file of media) {
    const target = join(production,...file.path.split('/'));
    await mkdir(dirname(target),{recursive:true});
    await writeFile(target,file.bytes,{flag:'wx'});
  }
  const projectBytes = Buffer.from(JSON.stringify(result.project,null,2)+'\n','utf8');
  await writeFile(join(production,'project.json'),projectBytes,{flag:'wx'});
  const provenance = {...result.provenance, projectFileSha256:createHash('sha256').update(projectBytes).digest('hex')};
  await writeFile(join(out,'provenance.json'),JSON.stringify(provenance,null,2)+'\n',{flag:'wx'});
  await unlink(join(out,'.incomplete'));
  await unlink(join(production,'.importing')); // Consumer-visible commit point.
  return {status:'EXPORTED_NOT_RENDERED',shots:result.project.scenes.length,
    totalFrames:result.provenance.totalFrames,mediaFiles:media.length};
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try {
    const args = process.argv.slice(2);
    if (args.length !== 5) throw new ContractError('USAGE_STORY_RELEASE_BINDING_INPUTROOT_NEWOUTPUT');
    console.log(JSON.stringify(await exportAiVideo(...args)));
  } catch (error) {
    console.error(error instanceof ContractError ? error.message : 'EXPORT_IO_ERROR');
    process.exitCode = 1;
  }
}
