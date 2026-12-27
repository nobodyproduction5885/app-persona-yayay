import { bundleRule, CORE_CAPABILITIES } from './contracts.js';
import type { Bundle } from './contracts.js';
import { canonical, freeze, parseJson, requireThat } from './validation.js';

const prepared = new WeakSet<object>();
export interface PreparedBundle { readonly data: Bundle; readonly digest: string }
export function assertPrepared(bundle: PreparedBundle): void {
  requireThat(prepared.has(bundle), 'UNPREPARED_BUNDLE');
}
function unique(values: readonly string[], location: string): void {
  requireThat(new Set(values).size === values.length, 'DUPLICATE_ID', location);
}
export async function loadBundle(json: string): Promise<PreparedBundle> {
  const data = bundleRule.parse(parseJson(json));
  const { characters, facts, story, scene, capabilities, extensions } = data;
  unique(characters.map(x => x.id), '$.characters');
  unique(facts.map(x => x.id), '$.facts');
  unique(story.arcs.map(x => x.id), '$.story.arcs');
  unique(scene.beats.map(x => x.id), '$.scene.beats');
  unique(scene.participants, '$.scene.participants');
  unique(scene.arcIds, '$.scene.arcIds');
  unique(scene.initialKnowledge.map(x => x.characterId), '$.scene.initialKnowledge');
  unique([...capabilities.required, ...capabilities.optional], '$.capabilities');
  unique(extensions.map(x => x.capability), '$.extensions');
  for (const cap of CORE_CAPABILITIES) requireThat(capabilities.required.includes(cap), 'MISSING_CORE_CAPABILITY');
  const characterIds = new Set(characters.map(x => x.id));
  const participants = new Set(scene.participants);
  const factIds = new Set(facts.map(x => x.id));
  const arcs = new Map(story.arcs.map(x => [x.id, x]));
  const beats = new Map(scene.beats.map(x => [x.id, x]));
  requireThat(scene.participants.every(x => characterIds.has(x)), 'UNKNOWN_CHARACTER');
  requireThat(scene.arcIds.every(x => arcs.has(x)), 'UNKNOWN_ARC');
  requireThat(beats.has(scene.start), 'UNKNOWN_START');
  for (const fact of facts) requireThat(fact.provenance.category === 'authored' || fact.provenance.reference !== null,
    'SOURCE_REFERENCE_REQUIRED');
  for (const arc of story.arcs) {
    const visited = new Set<string>();
    let cursor: string | null = arc.id;
    while (cursor !== null) {
      requireThat(!visited.has(cursor), 'ARC_CYCLE'); visited.add(cursor);
      const node = arcs.get(cursor); requireThat(node, 'UNKNOWN_ARC_PARENT'); cursor = node.parentId;
    }
  }
  for (const known of scene.initialKnowledge) {
    requireThat(participants.has(known.characterId), 'UNKNOWN_PARTICIPANT');
    unique(known.factIds, '$.scene.initialKnowledge');
    requireThat(known.factIds.every(x => factIds.has(x)), 'UNKNOWN_FACT');
  }
  for (const beat of scene.beats) {
    requireThat(participants.has(beat.speaker), 'UNKNOWN_SPEAKER');
    unique(beat.choices.map(x => x.id), '$.scene.beats.choices');
    for (const rule of [...beat.requires, ...beat.choices.flatMap(x => x.requires)]) {
      requireThat(participants.has(rule.characterId), 'UNKNOWN_PARTICIPANT');
      requireThat(factIds.has(rule.factId), 'UNKNOWN_FACT');
    }
    for (const choice of beat.choices) {
      requireThat(choice.target === null || beats.has(choice.target), 'UNKNOWN_TARGET');
      for (const reveal of choice.reveals) {
        requireThat(factIds.has(reveal.factId), 'UNKNOWN_FACT'); unique(reveal.to, '$.reveals.to');
        requireThat(reveal.to.every(x => participants.has(x)), 'UNKNOWN_PARTICIPANT');
      }
      for (const effect of choice.effects) {
        requireThat(!CORE_CAPABILITIES.includes(effect.capability), 'RESERVED_EFFECT_CAPABILITY');
        requireThat(capabilities.required.includes(effect.capability), 'EFFECT_CAPABILITY_NOT_REQUIRED');
      }
    }
  }
  for (const extension of extensions) {
    requireThat(!CORE_CAPABILITIES.includes(extension.capability), 'RESERVED_EXTENSION_CAPABILITY');
    requireThat([...capabilities.required, ...capabilities.optional].includes(extension.capability), 'UNDECLARED_EXTENSION');
  }
  const bytes = new TextEncoder().encode(canonical(data));
  const hash = await globalThis.crypto.subtle.digest('SHA-256', bytes);
  const result = freeze({ data, digest: [...new Uint8Array(hash)].map(x => x.toString(16).padStart(2, '0')).join('') });
  prepared.add(result); return result;
}
export interface Compatibility { readonly compatible: boolean; readonly missing: string[]; readonly warnings: string[] }
export function preflight(bundle: PreparedBundle, supported: readonly string[]): Compatibility {
  assertPrepared(bundle);
  return freeze({ compatible: bundle.data.capabilities.required.every(x => supported.includes(x)),
    missing: bundle.data.capabilities.required.filter(x => !supported.includes(x)),
    warnings: bundle.data.capabilities.optional.filter(x => !supported.includes(x)).map(x => `UNSUPPORTED_OPTIONAL:${x}`) });
}
