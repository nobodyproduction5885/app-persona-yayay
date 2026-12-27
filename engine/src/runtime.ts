import { commandRule, CORE_CAPABILITIES, receiptRule, saveRule } from './contracts.js';
import type { Choice, Command, Condition, HistoryEntry, HostReceipt } from './contracts.js';
import { assertPrepared, preflight } from './bundle.js';
import type { PreparedBundle } from './bundle.js';
import { canonical, freeze, parseJson, requireThat } from './validation.js';

type Knowledge = Map<string, Set<string>>;

/** The embedding application authenticates the host and owns external side effects. */
export class SceneSession {
  readonly #bundle: PreparedBundle;
  #beatId: string | null;
  #sequence = 0;
  #knowledge: Knowledge;
  readonly #history: HistoryEntry[] = [];
  readonly warnings: readonly string[];

  constructor(bundle: PreparedBundle, supported: readonly string[] = CORE_CAPABILITIES) {
    assertPrepared(bundle);
    requireThat(bundle.data.status === 'approved', 'BUNDLE_NOT_APPROVED');
    const compatibility = preflight(bundle, supported);
    requireThat(compatibility.compatible, 'UNSUPPORTED_REQUIRED_CAPABILITY');
    this.#bundle = bundle;
    this.warnings = compatibility.warnings;
    this.#beatId = bundle.data.scene.start;
    this.#knowledge = new Map(bundle.data.scene.participants.map(id => [id, new Set<string>()]));
    for (const item of bundle.data.scene.initialKnowledge) this.#knowledge.set(item.characterId, new Set(item.factIds));
    requireThat(this.#allows(this.#beat()!.requires, this.#knowledge), 'BLOCKED_ENTRY');
  }
  #beat() { return this.#bundle.data.scene.beats.find(x => x.id === this.#beatId) ?? null; }
  #allows(conditions: readonly Condition[], knowledge: Knowledge): boolean {
    return conditions.every(rule => {
      const knows = knowledge.get(rule.characterId)?.has(rule.factId) === true;
      return rule.kind === 'knows' ? knows : !knows;
    });
  }
  #after(choice: Choice): Knowledge {
    const next = new Map([...this.#knowledge].map(([id, facts]) => [id, new Set(facts)]));
    for (const reveal of choice.reveals) for (const to of reveal.to) next.get(to)!.add(reveal.factId);
    return next;
  }
  #available(choice: Choice): boolean {
    if (!this.#allows(choice.requires, this.#knowledge)) return false;
    const target = this.#bundle.data.scene.beats.find(x => x.id === choice.target);
    return !target || this.#allows(target.requires, this.#after(choice));
  }
  state() {
    return freeze({ bundleDigest: this.#bundle.digest, beatId: this.#beatId, sequence: this.#sequence,
      knowledge: [...this.#knowledge].map(([characterId, facts]) => ({ characterId, factIds: [...facts].sort() })) });
  }
  /** Game-host projection. It exposes no future beats or opaque extension payloads. */
  current() {
    const beat = this.#beat();
    return beat === null ? null : freeze({ id: beat.id, speaker: beat.speaker, text: beat.text,
      direction: beat.direction,
      choices: beat.choices.filter(choice => this.#available(choice)).map(({ id, label }) => ({ id, label })) });
  }
  /** Logical context scoping, not an authorization boundary against a hostile host. */
  contextFor(characterId: string) {
    requireThat(this.#knowledge.has(characterId), 'UNKNOWN_PARTICIPANT');
    return freeze({ character: this.#bundle.data.characters.find(x => x.id === characterId)!,
      knownFacts: this.#bundle.data.facts.filter(fact => this.#knowledge.get(characterId)!.has(fact.id)) });
  }
  propose(input: Command) {
    const command = commandRule.parse(input);
    requireThat(!this.#history.some(x => x.command.id === command.id), 'COMMAND_ALREADY_RECORDED');
    requireThat(this.#history.length < 1000, 'HISTORY_LIMIT');
    requireThat(command.expectedSequence === this.#sequence, 'STALE_COMMAND');
    const beat = this.#beat(); requireThat(beat, 'SCENE_COMPLETE');
    const choice = beat.choices.find(x => x.id === command.choiceId);
    requireThat(choice && this.#available(choice), 'CHOICE_UNAVAILABLE');
    return freeze({ schema: 'yayay.transition-proposal/0.1', bundleDigest: this.#bundle.digest,
      command, fromBeat: beat.id, toBeat: choice.target, effects: choice.effects, reveals: choice.reveals });
  }
  /** Call only after the host validates the proposal and commits or rejects its own effects. */
  acknowledge(input: Command, acknowledgment: HostReceipt) {
    const command = commandRule.parse(input);
    const receipt = receiptRule.parse(acknowledgment);
    const previous = this.#history.find(x => x.command.id === command.id);
    if (previous) {
      requireThat(canonical(previous) === canonical({ command, receipt }), 'COMMAND_ID_REUSED');
      return freeze({ outcome: 'duplicate' as const, state: this.state() });
    }
    requireThat(!this.#history.some(x => x.receipt.id === receipt.id), 'RECEIPT_ID_REUSED');
    requireThat(this.#history.length < 1000, 'HISTORY_LIMIT');
    const proposal = this.propose(command);
    if (receipt.accepted) {
      const choice = this.#beat()!.choices.find(x => x.id === command.choiceId)!;
      this.#knowledge = this.#after(choice);
      this.#beatId = proposal.toBeat;
      this.#sequence += 1;
    }
    this.#history.push(freeze({ command, receipt }));
    return freeze({ outcome: receipt.accepted ? 'accepted' as const : 'rejected' as const, state: this.state() });
  }
  save(): string {
    return canonical({ schema: 'yayay.scene-save/0.1', bundleDigest: this.#bundle.digest, history: this.#history });
  }
}
export function restoreSession(bundle: PreparedBundle, json: string, supported: readonly string[] = CORE_CAPABILITIES): SceneSession {
  assertPrepared(bundle);
  const saved = saveRule.parse(parseJson(json));
  requireThat(saved.bundleDigest === bundle.digest, 'BUNDLE_DIGEST_MISMATCH');
  const session = new SceneSession(bundle, supported);
  for (const entry of saved.history) {
    const result = session.acknowledge(entry.command, entry.receipt);
    requireThat(result.outcome !== 'duplicate', 'NON_CANONICAL_HISTORY');
  }
  return session;
}
