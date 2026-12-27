/** Pure narrative transaction plans. Only the trusted game host executes and persists effects. */
import { assertPreparedArtifact } from '../artifacts.js';
import type { CharacterRevision, PortrayalRevision, PreparedArtifact } from '../artifacts.js';
import { capability, id } from '../contracts.js';
import { assertPreparedRelease, preflightRelease, sha256Canonical } from '../releases.js';
import type { PreparedRelease } from '../releases.js';
import { assertPreparedStory, preflightStory } from '../story-contracts.js';
import type { PreparedStory, StoryHostEffect } from '../story-contracts.js';
import { StorySession } from '../story-runtime.js';
import { canonical, freeze, integer, list, oneOf, parseJson, record, requireThat, text } from '../validation.js';
import type { Value } from '../validation.js';

const hash = text(64, '^[a-f0-9]{64}$');
const bindingRule = record({
  schema: oneOf('yayay.game-binding/0.1'),
  id, revision: id, instanceId: id, hostId: id, actorId: id,
  storyDigest: hash, releaseDigest: hash,
  roles: list(record({ roleId: id, entityId: id }), 32, 1),
  actions: list(record({ sceneId: id, beatId: id, choiceId: id, actionId: id }), 128),
  supportedCapabilities: list(capability, 64, 1),
  acknowledgedWarnings: list(text(180), 128),
});
const requestRule = record({
  id, instanceId: id, sceneId: id, choiceId: id,
  expectedSequence: integer, expectedHostRevision: integer,
});
const outcomeRule = oneOf('accepted', 'rejected');
const entryRule = record({ request: requestRule, outcome: outcomeRule, committedHostRevision: integer });
export const MAX_GAME_HISTORY = 256;
const checkpointRule = record({
  schema: oneOf('yayay.game-checkpoint/0.1'),
  bindingDigest: hash,
  history: list(entryRule, MAX_GAME_HISTORY),
});
export type GameBinding = Value<typeof bindingRule>;
export type GameRequest = Value<typeof requestRule>;
export type GameCheckpoint = Value<typeof checkpointRule>;
export type GameOutcome = Value<typeof outcomeRule>;
type Artifact = PreparedArtifact<CharacterRevision | PortrayalRevision>;
export interface GameDefinition {
  readonly binding: GameBinding;
  readonly digest: string;
  readonly story: PreparedStory;
  readonly release: PreparedRelease;
  readonly names: Readonly<Record<string, string>>;
}
const definitions = new WeakSet<object>();
function unique(values: readonly string[], code: string): void {
  requireThat(new Set(values).size === values.length, code);
}
function assertDefinition(definition: GameDefinition): void {
  requireThat(definitions.has(definition), 'UNPREPARED_GAME_DEFINITION');
}

/** A binding must be selected by an authorized host, never trusted merely because it parses. */
export async function bindGame(
  story: PreparedStory, release: PreparedRelease, artifacts: readonly Artifact[], json: string,
): Promise<GameDefinition> {
  assertPreparedStory(story);
  assertPreparedRelease(release);
  const binding = bindingRule.parse(parseJson(json));
  requireThat(binding.storyDigest === story.digest, 'STORY_DIGEST_MISMATCH');
  requireThat(binding.releaseDigest === release.digest, 'RELEASE_DIGEST_MISMATCH');
  const content = release.data.content;
  requireThat(release.data.kind === 'story' && content.kind === 'story'
    && content.id === story.data.id && content.revision === story.data.revision
    && content.digest === story.digest && release.data.contentDigest === story.digest, 'RELEASE_CONTENT_MISMATCH');
  requireThat(story.data.status === 'approved' && release.data.status === 'approved', 'CONTENT_NOT_APPROVED');
  unique(binding.roles.map(role => role.roleId), 'DUPLICATE_ROLE_BINDING');
  unique(binding.roles.map(role => role.entityId), 'DUPLICATE_ENTITY_BINDING');
  unique(binding.supportedCapabilities, 'DUPLICATE_CAPABILITY');
  unique(binding.acknowledgedWarnings, 'DUPLICATE_WARNING');
  requireThat(binding.roles.length === story.data.cast.length
    && binding.roles.every(role => story.data.cast.some(cast => cast.roleId === role.roleId)), 'CAST_BINDING_MISMATCH');
  unique(binding.actions.map(action => `${action.sceneId}:${action.beatId}:${action.choiceId}`), 'DUPLICATE_ACTION_BINDING');
  for (const action of binding.actions) {
    const scene = story.data.scenes.find(item => item.id === action.sceneId);
    const beat = scene?.beats.find(item => item.id === action.beatId);
    requireThat(beat?.choices.some(item => item.id === action.choiceId), 'UNKNOWN_ACTION_CHOICE');
  }
  const storyCompatibility = preflightStory(story, binding.supportedCapabilities);
  const releaseCompatibility = preflightRelease(release, binding.supportedCapabilities);
  requireThat(storyCompatibility.compatible && releaseCompatibility.selectable, 'UNSUPPORTED_REQUIRED_CAPABILITY');
  requireThat(Array.isArray(artifacts) && artifacts.length === story.data.cast.length, 'CAST_SNAPSHOT_MISMATCH');
  const snapshots = new Map<string, Artifact>();
  for (const artifact of artifacts) {
    assertPreparedArtifact(artifact);
    const key = `${artifact.data.schema}:${artifact.data.id}:${artifact.data.revision}`;
    requireThat(!snapshots.has(key), 'DUPLICATE_CAST_SNAPSHOT');
    snapshots.set(key, artifact);
  }
  const names: Record<string, string> = Object.create(null) as Record<string, string>;
  const warnings = new Set([...storyCompatibility.warnings, ...releaseCompatibility.warnings]);
  for (const cast of story.data.cast) {
    const snapshot = snapshots.get(`yayay.${cast.kind}/0.1:${cast.id}:${cast.revision}`);
    requireThat(snapshot && snapshot.digest === cast.digest, 'CAST_DIGEST_MISMATCH');
    requireThat(snapshot.data.status === 'approved', 'CAST_NOT_APPROVED');
    requireThat(snapshot.data.capabilities.required.every(cap => binding.supportedCapabilities.includes(cap)),
      'UNSUPPORTED_CAST_CAPABILITY');
    for (const cap of snapshot.data.capabilities.optional) {
      if (!binding.supportedCapabilities.includes(cap)) warnings.add(`UNSUPPORTED_OPTIONAL:${cap}`);
    }
    names[cast.roleId] = snapshot.data.name;
  }
  requireThat(canonical([...warnings].sort()) === canonical([...binding.acknowledgedWarnings].sort()),
    'WARNINGS_NOT_ACKNOWLEDGED');
  // Validate entry before admitting this definition into the prepared-object set.
  new StorySession(story, binding.supportedCapabilities);
  const definition = freeze({ binding, digest: await sha256Canonical(binding), story, release, names });
  definitions.add(definition);
  return definition;
}

export function newGameCheckpoint(definition: GameDefinition): GameCheckpoint {
  assertDefinition(definition);
  return freeze({ schema: 'yayay.game-checkpoint/0.1' as const, bindingDigest: definition.digest, history: [] });
}
function storyCommand(request: GameRequest) {
  return { id: request.id, sceneId: request.sceneId, choiceId: request.choiceId, expectedSequence: request.expectedSequence };
}
function replay(definition: GameDefinition, value: unknown) {
  assertDefinition(definition);
  // Detach caller-owned state. Imported JSON must enter through loadGameCheckpoint.
  const checkpoint = checkpointRule.parse(value);
  requireThat(checkpoint.bindingDigest === definition.digest, 'GAME_BINDING_MISMATCH');
  const session = new StorySession(definition.story, definition.binding.supportedCapabilities);
  const ids = new Set<string>();
  let lastRevision = -1;
  for (const entry of checkpoint.history) {
    requireThat(entry.request.instanceId === definition.binding.instanceId, 'GAME_INSTANCE_MISMATCH');
    requireThat(!ids.has(entry.request.id), 'DUPLICATE_GAME_COMMAND');
    requireThat(entry.request.expectedHostRevision >= lastRevision
      && entry.committedHostRevision > entry.request.expectedHostRevision, 'INVALID_HOST_REVISION_CHAIN');
    ids.add(entry.request.id);
    session.acknowledge(storyCommand(entry.request), { id: entry.request.id, accepted: entry.outcome === 'accepted' ? 'yes' : 'no' });
    lastRevision = entry.committedHostRevision;
  }
  return { checkpoint: freeze(checkpoint), session, lastRevision };
}
export function loadGameCheckpoint(definition: GameDefinition, json: string): GameCheckpoint {
  return replay(definition, parseJson(json)).checkpoint;
}
export function saveGameCheckpoint(definition: GameDefinition, checkpoint: GameCheckpoint): string {
  const output = canonical(replay(definition, checkpoint).checkpoint);
  // No exported checkpoint may exceed its own import boundary.
  parseJson(output);
  return output;
}

/** Public dialogue only: no full world, facts, behavior instructions, or hidden event log. */
export function gameView(definition: GameDefinition, checkpoint: GameCheckpoint, hostRevision: number) {
  const state = replay(definition, checkpoint);
  integer.parse(hostRevision);
  requireThat(hostRevision >= state.lastRevision, 'HOST_ROLLBACK_DETECTED');
  const current = state.session.current();
  const entity = (role: string) => definition.binding.roles.find(item => item.roleId === role)!.entityId;
  return freeze({
    schema: 'yayay.game-view/0.1', instanceId: definition.binding.instanceId,
    hostRevision, sequence: state.session.state().sequence,
    dialogue: current === null ? null : {
      sceneId: current.sceneId, beatId: current.beatId,
      speaker: { roleId: current.speaker, entityId: entity(current.speaker), name: definition.names[current.speaker]! },
      recipients: current.recipients.map(entity), text: current.text,
      choices: current.choices.map(choice => ({ ...choice })),
    },
  });
}
export interface GameStep {
  readonly kind: 'pending';
  readonly request: GameRequest;
  readonly effects: readonly StoryHostEffect[];
  readonly actionIds: readonly string[];
  readonly expectedHostRevision: number;
}
export interface DuplicateGameStep {
  readonly kind: 'duplicate';
  readonly outcome: GameOutcome;
  readonly committedHostRevision: number;
}
const steps = new WeakMap<object, { definition: GameDefinition; checkpoint: GameCheckpoint }>();

/** Plans are pure. Call before executing any host effect; repeat IDs never dispatch twice. */
export function planGameStep(
  definition: GameDefinition, checkpoint: GameCheckpoint, input: unknown, hostRevision: number,
): GameStep | DuplicateGameStep {
  const state = replay(definition, checkpoint);
  const request = requestRule.parse(input);
  integer.parse(hostRevision);
  requireThat(hostRevision >= state.lastRevision, 'HOST_ROLLBACK_DETECTED');
  requireThat(request.instanceId === definition.binding.instanceId, 'GAME_INSTANCE_MISMATCH');
  const prior = state.checkpoint.history.find(entry => entry.request.id === request.id);
  if (prior) {
    requireThat(canonical(prior.request) === canonical(request), 'GAME_COMMAND_ID_REUSED');
    return freeze({ kind: 'duplicate', outcome: prior.outcome, committedHostRevision: prior.committedHostRevision });
  }
  requireThat(state.checkpoint.history.length < MAX_GAME_HISTORY, 'GAME_HISTORY_LIMIT');
  requireThat(request.expectedHostRevision === hostRevision, 'STALE_HOST_REVISION');
  requireThat(hostRevision < Number.MAX_SAFE_INTEGER, 'HOST_REVISION_EXHAUSTED');
  const proposal = state.session.propose(storyCommand(request));
  // Prove that the accepted narrative can be constructed before the host evaluates effects.
  state.session.acknowledge(storyCommand(request), { id: request.id, accepted: 'yes' });
  const actionIds = definition.binding.actions.filter(action => action.sceneId === request.sceneId
    && action.beatId === proposal.fromBeatId && action.choiceId === request.choiceId).map(action => action.actionId);
  const step: GameStep = freeze({ kind: 'pending', request, effects: proposal.effects, actionIds, expectedHostRevision: hostRevision });
  steps.set(step, { definition, checkpoint: state.checkpoint });
  return step;
}

/** Returns a candidate checkpoint, not a persistence receipt. Host saves it WITH world state. */
export function finishGameStep(step: GameStep, outcome: GameOutcome, committedHostRevision: number): GameCheckpoint {
  const source = steps.get(step);
  requireThat(source, 'UNPREPARED_GAME_STEP');
  outcomeRule.parse(outcome);
  integer.parse(committedHostRevision);
  requireThat(committedHostRevision > step.expectedHostRevision, 'INVALID_HOST_REVISION_CHAIN');
  const checkpoint: GameCheckpoint = {
    schema: 'yayay.game-checkpoint/0.1', bindingDigest: source.definition.digest,
    history: [...source.checkpoint.history, { request: step.request, outcome, committedHostRevision }],
  };
  return loadGameCheckpoint(source.definition, canonical(checkpoint));
}
export const gameBindingJsonSchema = freeze({
  $schema: 'https://json-schema.org/draft/2020-12/schema', ...bindingRule.schema,
});
export const gameCheckpointJsonSchema = freeze({
  $schema: 'https://json-schema.org/draft/2020-12/schema', ...checkpointRule.schema,
});
