/** Reference server-side host. Does not authenticate users, start a server, or own game rules. */
import { randomUUID } from 'node:crypto';
import {
  finishGameStep, gameView, loadGameCheckpoint, MAX_GAME_HISTORY, newGameCheckpoint, planGameStep,
} from '../dist/adapters/game-host.js';
import { ContractError, canonical } from '../dist/validation.js';
import { STORY_CORE_CAPABILITIES } from '../dist/story-contracts.js';

const SAVE_KEY = 'yayayNarrative';
const PROFILE = 'yayay.open-gate-save/0.1';
const MAX_INSTANCES = 16;
const uncertainStores = new WeakSet();
const ID = /^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/;
function fail(code) { throw new ContractError(code); }
function strict(value, keys) {
  if (!value || typeof value !== 'object' || Array.isArray(value)
      || Object.keys(value).sort().join('|') !== [...keys].sort().join('|')) fail('INVALID_HOST_RECORD');
}
function identifier(value) {
  if (typeof value !== 'string' || !ID.test(value) || /[\r\n]/.test(value)) fail('INVALID_HOST_IDENTIFIER');
}
function safeRevision(value) {
  if (!Number.isSafeInteger(value) || value < 0 || value > Number.MAX_SAFE_INTEGER) fail('INVALID_HOST_REVISION');
}
function registrySnapshot(actions) {
  if (!(actions instanceof Map) || actions.size > 128) fail('INVALID_ACTION_REGISTRY');
  const result = new Map();
  for (const [name, input] of actions) {
    identifier(name);
    const action = structuredClone(input);
    switch (action?.type) {
      case 'equip':
        strict(action, ['type', 'roleId', 'itemId']); identifier(action.roleId); identifier(action.itemId); break;
      case 'unequip':
        strict(action, ['type', 'roleId', 'slot']); identifier(action.roleId);
        if (!['weapon', 'armor', 'utility'].includes(action.slot)) fail('UNSUPPORTED_HOST_ACTION');
        break;
      case 'provisions':
        strict(action, ['type', 'resource', 'amount', 'direction']);
        if (!['ammo', 'medicine', 'supplies'].includes(action.resource)
            || !['pack', 'store'].includes(action.direction)
            || !Number.isSafeInteger(action.amount) || action.amount < 1 || action.amount > 100) fail('UNSUPPORTED_HOST_ACTION');
        break;
      case 'mission':
        strict(action, ['type', 'mission', 'choice']);
        // No PvP, invitations, hostile-zone entry, battle creation, or consent impersonation.
        if (!['clinic:mercy', 'clinic:talk', 'water:repair', 'relay:listen'].includes(`${action.mission}:${action.choice}`)) fail('UNSUPPORTED_HOST_ACTION');
        break;
      default: fail('UNSUPPORTED_HOST_ACTION');
    }
    result.set(name, Object.freeze(action));
  }
  return result;
}

export class OpenGateNarrativeHost {
  #store; #definition; #api; #actions; #registryIdentity; #busy = false; #uncertain = false;
  constructor({ store, definition, api, actions = new Map() }) {
    if (!store || typeof store.commit !== 'function' || typeof api?.execute !== 'function'
        || typeof api.verifyWorld !== 'function' || typeof api.RuleError !== 'function'
        || (api.roleEntityAuthorized !== undefined && typeof api.roleEntityAuthorized !== 'function'))
      fail('INVALID_HOST_PORT');
    if (uncertainStores.has(store)) fail('PERSISTENCE_READBACK_REQUIRED');
    if (definition?.binding?.hostId !== 'open-gate') fail('WRONG_HOST_PROFILE');
    // This validates the prepared-object brand as well as the declared role/release pins.
    newGameCheckpoint(definition);
    if (definition.binding.supportedCapabilities.some(cap => !STORY_CORE_CAPABILITIES.includes(cap))) {
      fail('UNIMPLEMENTED_HOST_CAPABILITY');
    }
    this.#store = store;
    this.#definition = definition;
    this.#api = Object.freeze({ ...api });
    this.#actions = registrySnapshot(actions);
    for (const binding of definition.binding.actions) {
      if (!this.#actions.has(binding.actionId)) fail('UNBOUND_HOST_ACTION');
    }
    // Pin the trusted action registry separately; portable author content cannot redefine it.
    this.#registryIdentity = canonical([...this.#actions].sort(([a], [b]) => a < b ? -1 : a > b ? 1 : 0));
  }
  #authorized(actorId) {
    if (this.#uncertain) fail('PERSISTENCE_OUTCOME_UNKNOWN');
    if (actorId !== this.#definition.binding.actorId) fail('HOST_ACTOR_MISMATCH');
  }
  #world(world = this.#store.world) {
    this.#api.verifyWorld(world);
    safeRevision(world.revision);
    const player = world.players[this.#definition.binding.actorId];
    if (!player) fail('UNKNOWN_HOST_ACTOR');
    for (const role of this.#definition.binding.roles) {
      // The consumer owns entity identity. Evaluate this policy on every
      // read and candidate: authors and prior snapshots cannot grant authority.
      // Legacy synthetic survivor bindings retain the original fallback.
      const allowed = this.#api.roleEntityAuthorized === undefined
        ? player.survivors.some(survivor => survivor.id === role.entityId)
        : this.#api.roleEntityAuthorized(world, this.#definition.binding.actorId, role);
      if (allowed !== true) fail('HOST_ENTITY_NOT_OWNED');
    }
    return world;
  }
  #namespace(world, allowMissing = false) {
    if (!Object.hasOwn(world, SAVE_KEY)) {
      if (!allowMissing) fail('MISSING_GAME_CHECKPOINT');
      return { schema: PROFILE, sessions: [] };
    }
    const namespace = world[SAVE_KEY];
    strict(namespace, ['schema', 'sessions']);
    if (namespace.schema !== PROFILE || !Array.isArray(namespace.sessions)
        || namespace.sessions.length > MAX_INSTANCES) fail('INVALID_GAME_NAMESPACE');
    const seen = new Set();
    for (const slot of namespace.sessions) {
      strict(slot, ['instanceId', 'actorId', 'registryIdentity', 'checkpoint']);
      identifier(slot.instanceId); identifier(slot.actorId);
      if (seen.has(slot.instanceId) || typeof slot.registryIdentity !== 'string'
          || slot.registryIdentity.length > 32768) fail('INVALID_GAME_NAMESPACE');
      seen.add(slot.instanceId);
    }
    return namespace;
  }
  #checkpoint(world) {
    const slot = this.#namespace(world).sessions.find(item => item.instanceId === this.#definition.binding.instanceId);
    if (!slot || slot.actorId !== this.#definition.binding.actorId) fail('MISSING_GAME_CHECKPOINT');
    if (slot.registryIdentity !== this.#registryIdentity) fail('HOST_ACTION_REGISTRY_CHANGED');
    return loadGameCheckpoint(this.#definition, canonical(slot.checkpoint));
  }
  #putCheckpoint(world, checkpoint, initialize = false) {
    const namespace = this.#namespace(world, initialize);
    const sessions = [...namespace.sessions];
    const index = sessions.findIndex(item => item.instanceId === this.#definition.binding.instanceId);
    const slot = {
      instanceId: this.#definition.binding.instanceId, actorId: this.#definition.binding.actorId,
      registryIdentity: this.#registryIdentity, checkpoint,
    };
    if (index < 0) {
      if (!initialize || sessions.length >= MAX_INSTANCES) fail('GAME_INSTANCE_LIMIT');
      sessions.push(slot);
    } else {
      if (initialize) fail('GAME_INSTANCE_EXISTS');
      sessions[index] = slot;
    }
    world[SAVE_KEY] = { schema: PROFILE, sessions };
  }
  #commit(source, candidate) {
    // All writers must use the consumer's single-writer Store/event-loop authority.
    if (this.#store.world !== source || this.#store.world.revision >= candidate.revision) fail('HOST_CHANGED_DURING_TRANSACTION');
    this.#world(candidate);
    try {
      const result = this.#store.commit(candidate);
      if (result && typeof result.then === 'function') {
        // This port is deliberately synchronous. Observe rejection without enabling retries.
        Promise.resolve(result).catch(() => {});
        fail('ASYNC_PERSISTENCE_UNSUPPORTED');
      }
      if (this.#store.world !== candidate) fail('PERSISTENCE_NOT_CONFIRMED');
    } catch {
      // A write/rename can succeed before a caller observes an error. Never replay blindly.
      this.#uncertain = true;
      uncertainStores.add(this.#store);
      fail('PERSISTENCE_OUTCOME_UNKNOWN');
    }
  }
  initialize(actorId) {
    this.#authorized(actorId);
    if (this.#busy) fail('HOST_BUSY');
    this.#busy = true;
    try {
      const source = this.#world();
      if (source.revision === Number.MAX_SAFE_INTEGER) fail('HOST_REVISION_EXHAUSTED');
      const candidate = structuredClone(source);
      this.#putCheckpoint(candidate, newGameCheckpoint(this.#definition), true);
      candidate.revision = source.revision + 1;
      const view = this.#viewFor(candidate);
      this.#commit(source, candidate);
      return view;
    } finally { this.#busy = false; }
  }
  #evaluate(step, source) {
    if (step.effects.length !== 0) fail('UNSUPPORTED_HOST_EFFECT');
    let candidate = structuredClone(source);
    try {
      for (const actionId of step.actionIds) {
        const action = this.#actions.get(actionId);
        if (!action) fail('UNBOUND_HOST_ACTION');
        let command = { ...action };
        if ('roleId' in command) {
          const role = this.#definition.binding.roles.find(item => item.roleId === command.roleId);
          if (!role) fail('UNKNOWN_ACTION_ROLE');
          delete command.roleId; command.survivor = role.entityId;
        }
        if ('itemId' in command) { command.item = command.itemId; delete command.itemId; }
        candidate = this.#api.execute(candidate, this.#definition.binding.actorId, command).world;
      }
      this.#world(candidate);
      return { outcome: 'accepted', world: candidate };
    } catch (error) {
      if (!(error instanceof this.#api.RuleError)) throw error;
      // Throw away every partially evaluated copy. No secrets/raw rule exception in public UI.
      return { outcome: 'rejected', world: structuredClone(source) };
    }
  }
  view(actorId) {
    this.#authorized(actorId);
    return this.#viewFor(this.#world());
  }
  #viewFor(source) {
    this.#world(source);
    const checkpoint = this.#checkpoint(source);
    const view = gameView(this.#definition, checkpoint, source.revision);
    if (!view.dialogue) return view;
    return {
      ...view, dialogue: { ...view.dialogue, choices: view.dialogue.choices.map(choice => {
        const hostActions = this.#definition.binding.actions
          .filter(a => a.sceneId === view.dialogue.sceneId && a.beatId === view.dialogue.beatId && a.choiceId === choice.id)
          .map(a => ({ actionId: a.actionId, ...this.#actions.get(a.actionId) }));
        if (checkpoint.history.length >= MAX_GAME_HISTORY || source.revision === Number.MAX_SAFE_INTEGER) {
          return { ...choice, hostActions, enabled: false, reasonCode: checkpoint.history.length >= MAX_GAME_HISTORY
            ? 'GAME_HISTORY_LIMIT' : 'HOST_REVISION_EXHAUSTED' };
        }
        const request = {
          id: randomUUID(), instanceId: view.instanceId, sceneId: view.dialogue.sceneId,
          choiceId: choice.id, expectedSequence: view.sequence, expectedHostRevision: view.hostRevision,
        };
        const step = planGameStep(this.#definition, checkpoint, request, source.revision);
        if (step.kind !== 'pending') fail('INVALID_PREVIEW_ID');
        const evaluation = this.#evaluate(step, source);
        return { ...choice, hostActions, enabled: evaluation.outcome === 'accepted',
          reasonCode: evaluation.outcome === 'accepted' ? null : 'HOST_RULE_REJECTED' };
      }) },
    };
  }
  dispatch(actorId, request) {
    this.#authorized(actorId);
    if (this.#busy) fail('HOST_BUSY');
    this.#busy = true;
    try {
      const source = this.#world();
      const checkpoint = this.#checkpoint(source);
      const step = planGameStep(this.#definition, checkpoint, request, source.revision);
      if (step.kind === 'duplicate') return { ...step, view: this.view(actorId) };
      const evaluated = this.#evaluate(step, source);
      // One authority revision for the combined transaction, even when no gameplay action ran.
      evaluated.world.revision = source.revision + 1;
      const next = finishGameStep(step, evaluated.outcome, evaluated.world.revision);
      this.#putCheckpoint(evaluated.world, next);
      const view = this.#viewFor(evaluated.world);
      this.#commit(source, evaluated.world);
      return { kind: 'committed', outcome: evaluated.outcome, committedHostRevision: evaluated.world.revision,
        view };
    } finally { this.#busy = false; }
  }
}
