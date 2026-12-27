import { capability, id } from './contracts.js';
import { canonical, freeze, integer, jsonObject, list, nullable, oneOf, parseJson, record, requireThat, text } from './validation.js';
import type { Json, Value } from './validation.js';

const digest = text(64, '^[a-f0-9]{64}$');
const castRef = record({ roleId: id, kind: oneOf('character', 'portrayal'), id, revision: id, digest });
const fact = record({ id, text: text(4000), provenance: record({ category: oneOf('authored', 'imported', 'documented', 'interpretation', 'disputed'), reference: nullable(id) }) });
const condition = record({
  kind: oneOf('knows', 'not-knows', 'event-recorded', 'event-not-recorded'),
  roleId: nullable(id),
  factId: nullable(id),
  eventId: nullable(id),
});
const reveal = record({ factId: id, to: list(id, 32, 1) });
const narrativeEvent = record({
  id,
  kind: oneOf('promise', 'relationship', 'milestone', 'decision', 'revelation'),
  actorId: id,
  targetId: nullable(id),
  key: id,
  value: text(500),
});
const hostEffect = record({ capability, payload: jsonObject });
const choice = record({
  id,
  label: text(240),
  targetBeatId: nullable(id),
  requires: list(condition, 64),
  reveals: list(reveal, 64),
  events: list(narrativeEvent, 64),
  effects: list(hostEffect, 32),
});
const beat = record({
  id,
  speaker: id,
  recipients: list(id, 32),
  intent: nullable(text(240)),
  text: text(4000),
  direction: nullable(text(1000)),
  requires: list(condition, 64),
  choices: list(choice, 32, 1),
});
const scene = record({
  id,
  presentationOrder: integer,
  chronologyOrder: integer,
  participants: list(id, 32, 1),
  arcIds: list(id, 128, 1),
  requires: list(condition, 64),
  initialKnowledge: list(record({ roleId: id, factIds: list(id, 256) }), 32),
  startBeatId: id,
  beats: list(beat, 256, 1),
});
const arc = record({
  id,
  parentId: nullable(id),
  question: text(1000),
  participants: list(id, 32, 1),
  plannedResolution: nullable(text(2000)),
});
const transition = record({ fromSceneId: id, choiceId: id, toSceneId: nullable(id) });
const extension = record({ capability, payload: jsonObject });

export const storyRule = record({
  schema: oneOf('yayay.story-bundle/0.1'),
  id,
  revision: id,
  status: oneOf('draft', 'approved'),
  capabilities: record({ required: list(capability, 64), optional: list(capability, 64) }),
  extensions: list(extension, 64),
  cast: list(castRef, 32, 1),
  facts: list(fact, 512),
  arcs: list(arc, 128, 1),
  startSceneId: id,
  scenes: list(scene, 128, 1),
  transitions: list(transition, 512, 1),
});
export type StoryBundle = Value<typeof storyRule>;
export type StoryCondition = Value<typeof condition>;
export type StoryChoice = Value<typeof choice>;
export type StoryNarrativeEvent = Value<typeof narrativeEvent>;
export type StoryHostEffect = Value<typeof hostEffect>;

export const storyCommandRule = record({ id, sceneId: id, choiceId: id, expectedSequence: integer });
export const storyReceiptRule = record({ id, accepted: oneOf('yes', 'no') });
const storyHistoryEntry = record({ command: storyCommandRule, receipt: storyReceiptRule });
export const storySaveRule = record({ schema: oneOf('yayay.story-save/0.1'), storyDigest: digest, history: list(storyHistoryEntry, 2000) });
export type StoryCommand = Value<typeof storyCommandRule>;
export type StoryReceipt = Value<typeof storyReceiptRule>;
export type StoryHistoryEntry = Value<typeof storyHistoryEntry>;

export const STORY_CORE_CAPABILITIES = Object.freeze(['yayay.story/1', 'yayay.dialogue/1', 'yayay.knowledge/1', 'yayay.arcs/1']);
const prepared = new WeakSet<object>();
export interface PreparedStory { readonly data: StoryBundle; readonly digest: string }
export interface StoryCompatibility { readonly compatible:boolean; readonly missing:string[]; readonly warnings:string[] }

function unique(values: readonly string[], location: string, code='DUPLICATE_ID'): void {
  requireThat(new Set(values).size === values.length, code, location);
}
function conditionRefs(rule: StoryCondition, roles:Set<string>, facts:Set<string>, events:Set<string>, path:string): void {
  if (rule.kind === 'knows' || rule.kind === 'not-knows') {
    requireThat(rule.roleId !== null && roles.has(rule.roleId), 'UNKNOWN_ROLE', path);
    requireThat(rule.factId !== null && facts.has(rule.factId), 'UNKNOWN_FACT', path);
    requireThat(rule.eventId === null, 'INVALID_CONDITION_FIELDS', path);
  } else {
    requireThat(rule.eventId !== null && events.has(rule.eventId), 'UNKNOWN_EVENT', path);
    requireThat(rule.roleId === null && rule.factId === null, 'INVALID_CONDITION_FIELDS', path);
  }
}
async function sha256(value: unknown): Promise<string> {
  const bytes = new TextEncoder().encode(canonical(value));
  const hash = await globalThis.crypto.subtle.digest('SHA-256', bytes);
  return [...new Uint8Array(hash)].map(x=>x.toString(16).padStart(2,'0')).join('');
}
export async function loadStory(json:string):Promise<PreparedStory> {
  const data = storyRule.parse(parseJson(json));
  const roles = new Set(data.cast.map(x=>x.roleId)); unique(data.cast.map(x=>x.roleId), '$.cast');
  const artifactRefs = data.cast.map(x=>`${x.kind}:${x.id}:${x.revision}`); unique(artifactRefs, '$.cast.artifact', 'DUPLICATE_ARTIFACT_BINDING');
  const facts = new Set(data.facts.map(x=>x.id)); unique(data.facts.map(x=>x.id), '$.facts');
  unique(data.arcs.map(x=>x.id), '$.arcs');
  unique(data.scenes.map(x=>x.id), '$.scenes');
  unique(data.scenes.map(x=>String(x.presentationOrder)), '$.scenes.presentationOrder', 'DUPLICATE_PRESENTATION_ORDER');
  unique([...data.capabilities.required,...data.capabilities.optional], '$.capabilities', 'DUPLICATE_CAPABILITY');
  unique(data.extensions.map(x=>x.capability), '$.extensions', 'DUPLICATE_EXTENSION');
  for (const required of STORY_CORE_CAPABILITIES) requireThat(data.capabilities.required.includes(required), 'MISSING_CORE_CAPABILITY');
  const arcs = new Map(data.arcs.map(x=>[x.id,x]));
  for (const item of data.arcs) {
    requireThat(item.participants.every(x=>roles.has(x)), 'UNKNOWN_ROLE', '$.arcs.participants');
    const visited = new Set<string>(); let cursor:string|null=item.id;
    while(cursor!==null){ requireThat(!visited.has(cursor),'ARC_CYCLE'); visited.add(cursor); const node=arcs.get(cursor); requireThat(node,'UNKNOWN_ARC_PARENT'); cursor=node.parentId; }
  }
  for (const f of data.facts) requireThat(f.provenance.category === 'authored' || f.provenance.reference !== null, 'SOURCE_REFERENCE_REQUIRED');
  const scenes = new Map(data.scenes.map(x=>[x.id,x])); requireThat(scenes.has(data.startSceneId),'UNKNOWN_START_SCENE');
  const eventDefs: StoryNarrativeEvent[] = [];
  for (const s of data.scenes) for (const b of s.beats) for (const c of b.choices) eventDefs.push(...c.events);
  unique(eventDefs.map(x=>x.id), '$.scenes.events', 'DUPLICATE_EVENT');
  const events = new Set(eventDefs.map(x=>x.id));
  for (const e of eventDefs) { requireThat(roles.has(e.actorId),'UNKNOWN_ROLE'); requireThat(e.targetId===null||roles.has(e.targetId),'UNKNOWN_ROLE'); }
  for (const s of data.scenes) {
    unique(s.participants, '$.scenes.participants'); unique(s.arcIds,'$.scenes.arcIds'); unique(s.initialKnowledge.map(x=>x.roleId),'$.scenes.initialKnowledge'); unique(s.beats.map(x=>x.id),'$.scenes.beats');
    requireThat(s.participants.every(x=>roles.has(x)),'UNKNOWN_ROLE'); requireThat(s.arcIds.every(x=>arcs.has(x)),'UNKNOWN_ARC');
    for(const k of s.initialKnowledge){ requireThat(s.participants.includes(k.roleId),'UNKNOWN_PARTICIPANT'); unique(k.factIds,'$.scenes.initialKnowledge.factIds'); requireThat(k.factIds.every(x=>facts.has(x)),'UNKNOWN_FACT'); }
    const beats=new Map(s.beats.map(x=>[x.id,x])); requireThat(beats.has(s.startBeatId),'UNKNOWN_START_BEAT');
    for(const r of s.requires) conditionRefs(r,roles,facts,events,'$.scenes.requires');
    for(const b of s.beats){
      requireThat(s.participants.includes(b.speaker),'UNKNOWN_SPEAKER'); requireThat(b.recipients.every(x=>s.participants.includes(x)),'UNKNOWN_RECIPIENT'); unique(b.recipients,'$.scenes.beats.recipients'); unique(b.choices.map(x=>x.id),'$.scenes.beats.choices');
      for(const r of b.requires) conditionRefs(r,roles,facts,events,'$.scenes.beats.requires');
      for(const c of b.choices){
        requireThat(c.targetBeatId===null||beats.has(c.targetBeatId),'UNKNOWN_TARGET_BEAT');
        for(const r of c.requires) conditionRefs(r,roles,facts,events,'$.scenes.beats.choices.requires');
        for(const rv of c.reveals){ requireThat(facts.has(rv.factId),'UNKNOWN_FACT'); unique(rv.to,'$.reveals.to'); requireThat(rv.to.every(x=>roles.has(x)),'UNKNOWN_ROLE'); }
        for(const effect of c.effects){ requireThat(!STORY_CORE_CAPABILITIES.includes(effect.capability),'RESERVED_EFFECT_CAPABILITY'); requireThat(data.capabilities.required.includes(effect.capability),'EFFECT_CAPABILITY_NOT_REQUIRED'); }
      }
    }
  }
  const transitionKeys=data.transitions.map(x=>`${x.fromSceneId}:${x.choiceId}`); unique(transitionKeys,'$.transitions','DUPLICATE_TRANSITION');
  for(const t of data.transitions){
    const from=scenes.get(t.fromSceneId); requireThat(from,'UNKNOWN_TRANSITION_SCENE');
    const choiceMatches=from.beats.flatMap(b=>b.choices).filter(c=>c.id===t.choiceId); requireThat(choiceMatches.length===1,'UNKNOWN_TRANSITION_CHOICE');
    requireThat(choiceMatches[0]!.targetBeatId===null,'TRANSITION_FROM_NONTERMINAL_CHOICE');
    requireThat(t.toSceneId===null||scenes.has(t.toSceneId),'UNKNOWN_TRANSITION_TARGET');
  }
  for(const s of data.scenes) for(const b of s.beats) for(const c of b.choices) if(c.targetBeatId===null)
    requireThat(data.transitions.some(t=>t.fromSceneId===s.id&&t.choiceId===c.id),'MISSING_TERMINAL_TRANSITION');
  for(const x of data.extensions){ requireThat(!STORY_CORE_CAPABILITIES.includes(x.capability),'RESERVED_EXTENSION_CAPABILITY'); requireThat([...data.capabilities.required,...data.capabilities.optional].includes(x.capability),'UNDECLARED_EXTENSION'); }
  const result=freeze({data,digest:await sha256(data)}); prepared.add(result); return result;
}
export function assertPreparedStory(story:PreparedStory):void { requireThat(prepared.has(story),'UNPREPARED_STORY'); }
export function preflightStory(story:PreparedStory,supported:readonly string[]):StoryCompatibility { assertPreparedStory(story); const missing=story.data.capabilities.required.filter(x=>!supported.includes(x)); return freeze({compatible:missing.length===0,missing,warnings:story.data.capabilities.optional.filter(x=>!supported.includes(x)).map(x=>`UNSUPPORTED_OPTIONAL:${x}`)}); }

export interface JsonDiff { readonly path:string; readonly before:Json|undefined; readonly after:Json|undefined }
/**
 * Structural JSON comparison. Existing consumers retain atomic-array semantics
 * by default. Authoring UIs may opt into indexed array paths without copying
 * the Engine's diff/limit rules into their own components.
 */
export function diffJson(
  before: Json,
  after: Json,
  limit = 1000,
  options: { readonly traverseArrays?: boolean } = {},
): readonly JsonDiff[] {
  requireThat(Number.isSafeInteger(limit) && limit > 0 && limit <= 10000, 'INVALID_DIFF_LIMIT');
  const out: JsonDiff[] = [];
  function walk(a: Json | undefined, b: Json | undefined, path: string): void {
    if (canonical(a) === canonical(b)) return;
    if (out.length >= limit) requireThat(false, 'DIFF_LIMIT');
    if (options.traverseArrays && Array.isArray(a) && Array.isArray(b)) {
      const length = Math.max(a.length, b.length);
      for (let i = 0; i < length; i++) walk(a[i], b[i], `${path}.${i}`);
      return;
    }
    const aObj = a !== null && typeof a === 'object' && !Array.isArray(a);
    const bObj = b !== null && typeof b === 'object' && !Array.isArray(b);
    if (aObj && bObj) {
      const keys = [...new Set([...Object.keys(a as object), ...Object.keys(b as object)])].sort();
      for (const k of keys) {
        walk((a as Record<string, Json>)[k], (b as Record<string, Json>)[k], `${path}.${k}`);
      }
      return;
    }
    out.push(freeze({ path, before: a, after: b }));
  }
  walk(before, after, '$');
  return freeze(out);
}
export const storyJsonSchema=freeze({$schema:'https://json-schema.org/draft/2020-12/schema',title:'YAYAY Story Bundle 0.1 (candidate contract)',...storyRule.schema});
