import { assertPreparedArtifact } from './artifacts.js';
import type { CharacterRevision, PortrayalRevision, PreparedArtifact } from './artifacts.js';
import { canonical, freeze, requireThat } from './validation.js';
import { sha256Canonical } from './releases.js';
import { COMPOSITION_CAPABILITIES, compositionRule, isSpoken, parseCompositionJson, plainText, selectionRule } from './composition-contracts.js';
import type { CastReference, Composition, Cue, SelectionRequest } from './composition-contracts.js';

export interface PreparedComposition { readonly data: Composition; readonly digest: string }
type Artifact = PreparedArtifact<CharacterRevision | PortrayalRevision>;
const prepared = new WeakSet<object>();
const bindings = new WeakMap<object, { names: ReadonlyMap<string, string> }>();
const selections = new WeakSet<object>();
export interface BoundComposition {
  readonly composition: PreparedComposition;
  readonly warnings: readonly string[];
}
export interface SelectedCue {
  readonly occurrenceId: string;
  readonly cueId: string;
  readonly kind: Cue['kind'];
  readonly text: string;
  readonly speaker: (CastReference & { name: string }) | null;
  readonly recipients: readonly string[];
  readonly direction: string | null;
}
export interface SelectedComposition {
  readonly data: {
    readonly schema: 'yayay.selected-composition/0.1';
    readonly source: { id: string; revision: string; digest: string };
    readonly title: string;
    readonly cast: readonly (CastReference & { name: string })[];
    readonly cues: readonly SelectedCue[];
    readonly decisions: SelectionRequest['decisions'];
    readonly warnings: readonly string[];
  };
  readonly digest: string;
}
function unique(values: readonly string[], code: string): void {
  requireThat(new Set(values).size === values.length, code);
}
export async function loadComposition(json: string): Promise<PreparedComposition> {
  const data = compositionRule.parse(parseCompositionJson(json));
  unique(data.cast.map(c => c.roleId), 'DUPLICATE_ROLE');
  unique(data.cues.map(c => c.id), 'DUPLICATE_CUE');
  const caps = [...data.capabilities.required, ...data.capabilities.optional];
  unique(caps, 'DUPLICATE_CAPABILITY');
  requireThat(data.capabilities.required.includes('yayay.composition/1'), 'MISSING_COMPOSITION_CAPABILITY');
  if (data.cues.some(c => c.flow)) {
    requireThat(data.capabilities.required.includes('yayay.composition-flow/1'), 'MISSING_FLOW_CAPABILITY');
  }
  const ids = new Set(data.cues.map(c => c.id));
  const roles = new Set(data.cast.map(c => c.roleId));
  const pins = new Map<string, string>();
  for (const cast of data.cast) {
    const key = `${cast.kind}:${cast.id}:${cast.revision}`;
    requireThat(!pins.has(key) || pins.get(key) === cast.digest, 'CONFLICTING_CAST_PINS');
    pins.set(key, cast.digest); // One character revision may legitimately fill several named roles.
  }
  for (const cue of data.cues) {
    if (isSpoken(cue)) {
      requireThat(roles.has(cue.speaker), 'UNKNOWN_SPEAKER');
      unique(cue.recipients ?? [], 'DUPLICATE_RECIPIENT');
      requireThat((cue.recipients ?? []).every(r => roles.has(r)), 'UNKNOWN_RECIPIENT');
    }
    if (cue.flow?.kind === 'jump') requireThat(ids.has(cue.flow.target), 'UNKNOWN_TARGET');
    if (cue.flow?.kind === 'branch') {
      unique(cue.flow.options.map(o => o.id), 'DUPLICATE_OPTION');
      requireThat(cue.flow.options.every(o => o.target === null || ids.has(o.target)), 'UNKNOWN_TARGET');
    }
  }
  unique((data.extensions ?? []).map(e => e.capability), 'DUPLICATE_EXTENSION');
  for (const extension of data.extensions ?? []) {
    requireThat(caps.includes(extension.capability), 'UNDECLARED_EXTENSION');
    requireThat(!COMPOSITION_CAPABILITIES.includes(extension.capability), 'RESERVED_EXTENSION');
  }
  const result = freeze({ data, digest: await sha256Canonical(data) });
  prepared.add(result);
  return result;
}

/** Resolve exact snapshots; approval flags and hashes are not authentication or rights clearance. */
export function bindComposition(composition: PreparedComposition, artifacts: readonly Artifact[]): BoundComposition {
  requireThat(prepared.has(composition), 'UNPREPARED_COMPOSITION');
  requireThat(composition.data.status === 'approved', 'COMPOSITION_NOT_APPROVED');
  requireThat(Array.isArray(artifacts) && artifacts.length > 0 && artifacts.length <= 32, 'INVALID_CAST_SNAPSHOTS');
  const snapshots = new Map<string, Artifact>();
  const missing = (required: readonly string[]) => required.some(c => !COMPOSITION_CAPABILITIES.includes(c));
  requireThat(!missing(composition.data.capabilities.required), 'UNSUPPORTED_REQUIRED_CAPABILITY');
  const warnings = new Set(composition.data.capabilities.optional
    .filter(c => !COMPOSITION_CAPABILITIES.includes(c)).map(c => `UNSUPPORTED_OPTIONAL:${c}`));
  for (const artifact of artifacts) {
    assertPreparedArtifact(artifact);
    const key = `${artifact.data.schema}:${artifact.data.id}:${artifact.data.revision}`;
    requireThat(!snapshots.has(key), 'DUPLICATE_CAST_SNAPSHOT');
    snapshots.set(key, artifact);
  }
  const names = new Map<string, string>();
  const used = new Set<string>();
  for (const cast of composition.data.cast) {
    const key = `yayay.${cast.kind}/0.1:${cast.id}:${cast.revision}`;
    const artifact = snapshots.get(key);
    requireThat(artifact && artifact.digest === cast.digest, 'CAST_DIGEST_MISMATCH');
    requireThat(artifact.data.status === 'approved', 'CAST_NOT_APPROVED');
    requireThat(!missing(artifact.data.capabilities.required), 'UNSUPPORTED_CAST_CAPABILITY');
    plainText(120, true).parse(artifact.data.name);
    // Check decoded names too, because the legacy artifact loader accepts Unicode without this check.
    parseCompositionJson(JSON.stringify(artifact.data.name));
    for (const cap of artifact.data.capabilities.optional) {
      if (!COMPOSITION_CAPABILITIES.includes(cap)) warnings.add(`UNSUPPORTED_OPTIONAL:${cap}`);
    }
    used.add(key); names.set(cast.roleId, artifact.data.name);
  }
  requireThat(used.size === snapshots.size, 'UNREFERENCED_CAST_SNAPSHOT');
  const bound = freeze({ composition, warnings: [...warnings].sort() });
  bindings.set(bound, { names });
  return bound;
}

/** Select an authored path, not gameplay: no events, effect dispatch, or world-state changes. */
export async function resolveComposition(bound: BoundComposition, selectionJson: string): Promise<SelectedComposition> {
  const binding = bindings.get(bound);
  requireThat(binding, 'UNPREPARED_COMPOSITION_BINDING');
  const selection = selectionRule.parse(parseCompositionJson(selectionJson));
  requireThat(selection.compositionDigest === bound.composition.digest, 'COMPOSITION_DIGEST_MISMATCH');
  unique(selection.acknowledgedWarnings, 'DUPLICATE_WARNING');
  requireThat(canonical([...selection.acknowledgedWarnings].sort()) === canonical(bound.warnings), 'WARNINGS_NOT_ACKNOWLEDGED');
  const { data: composition } = bound.composition;
  const positions = new Map(composition.cues.map((cue, i) => [cue.id, i]));
  const cast = new Map(composition.cast.map(c => [c.roleId, c]));
  const cues: SelectedCue[] = [];
  let position: number | null = 0;
  let decisionIndex = 0;
  let expandedBytes = 0;
  while (position !== null) {
    requireThat(cues.length < 1024, 'COMPOSITION_STEP_LIMIT');
    const cue: Cue = composition.cues[position]!;
    const speaker = isSpoken(cue) ? { ...cast.get(cue.speaker)!, name: binding.names.get(cue.speaker)! } : null;
    expandedBytes += new TextEncoder().encode(cue.text).byteLength;
    requireThat(expandedBytes <= 1_048_576, 'COMPOSITION_OUTPUT_LIMIT');
    cues.push({ occurrenceId: `cue.${cues.length}`, cueId: cue.id, kind: cue.kind, text: cue.text, speaker,
      recipients: isSpoken(cue) ? [...cue.recipients ?? []] : [],
      direction: isSpoken(cue) ? cue.direction ?? null : null });
    const flow: Cue['flow'] = cue.flow;
    if (!flow) position = position + 1 < composition.cues.length ? position + 1 : null;
    else if (flow.kind === 'end') position = null;
    else if (flow.kind === 'jump') position = positions.get(flow.target)!;
    else {
      const decision = selection.decisions[decisionIndex++];
      requireThat(decision, 'CHOICE_REQUIRED');
      requireThat(decision.cueId === cue.id, 'DECISION_OUT_OF_ORDER');
      const option: { id: string; label: string; target: string | null } | undefined =
        flow.options.find(o => o.id === decision.optionId);
      requireThat(option, 'UNKNOWN_OPTION');
      position = option.target === null ? null : positions.get(option.target)!;
    }
  }
  requireThat(decisionIndex === selection.decisions.length, 'EXCESS_DECISIONS');
  const referencedRoles = new Set(cues.flatMap(cue => [
    ...(cue.speaker ? [cue.speaker.roleId] : []), ...cue.recipients,
  ]));
  const selectedCast = composition.cast.filter(c => referencedRoles.has(c.roleId))
    .map(c => ({ ...c, name: binding.names.get(c.roleId)! }));
  const data = freeze({ schema: 'yayay.selected-composition/0.1' as const,
    source: { id: composition.id, revision: composition.revision, digest: bound.composition.digest },
    title: composition.title, cast: selectedCast, cues, decisions: selection.decisions, warnings: [...bound.warnings] });
  requireThat(new TextEncoder().encode(canonical(data)).byteLength <= 2_097_152, 'COMPOSITION_OUTPUT_LIMIT');
  const result = freeze({ data, digest: await sha256Canonical(data) });
  selections.add(result);
  return result;
}
export function assertSelectedComposition(selected: SelectedComposition): void {
  requireThat(selections.has(selected), 'UNPREPARED_COMPOSITION_SELECTION');
}

/** Pure Engine-owned inspection of an incomplete authored composition selection. */
export interface CompositionPathDecision {
  readonly visit: number;
  readonly cueId: string;
  readonly prompt: string;
  readonly options: readonly { readonly id: string; readonly label: string; readonly target: string | null }[];
  readonly selectedOptionId: string | null;
}
export interface CompositionPathInspection {
  readonly complete: boolean;
  readonly reached: readonly CompositionPathDecision[];
  readonly visitedCueCount: number;
}
export function inspectCompositionPath(
  composition: PreparedComposition,
  suppliedDecisions: SelectionRequest['decisions'],
): CompositionPathInspection {
  requireThat(prepared.has(composition), 'UNPREPARED_COMPOSITION');
  const selection = selectionRule.parse({
    schema: 'yayay.composition-selection/0.1',
    compositionDigest: composition.digest,
    decisions: suppliedDecisions,
    acknowledgedWarnings: [],
  });
  const positions = new Map(composition.data.cues.map((cue, index) => [cue.id, index]));
  const reached: CompositionPathDecision[] = [];
  let position: number | null = 0;
  let decisionIndex = 0;
  let visitedCueCount = 0;
  let expandedBytes = 0;
  while (position !== null) {
    requireThat(visitedCueCount < 1024, 'COMPOSITION_STEP_LIMIT');
    const cue: Cue = composition.data.cues[position]!;
    visitedCueCount += 1;
    expandedBytes += new TextEncoder().encode(cue.text).byteLength;
    requireThat(expandedBytes <= 1_048_576, 'COMPOSITION_OUTPUT_LIMIT');
    const flow: Cue['flow'] = cue.flow;
    if (!flow) {
      position = position + 1 < composition.data.cues.length ? position + 1 : null;
    } else if (flow.kind === 'end') {
      position = null;
    } else if (flow.kind === 'jump') {
      position = positions.get(flow.target)!;
    } else {
      const choice = selection.decisions[decisionIndex];
      if (!choice) {
        reached.push({ visit: visitedCueCount - 1, cueId: cue.id, prompt: flow.prompt,
          options: flow.options.map(option => ({ ...option })), selectedOptionId: null });
        return freeze({ complete: false, reached, visitedCueCount });
      }
      requireThat(choice.cueId === cue.id, 'DECISION_OUT_OF_ORDER');
      const option: (typeof flow.options)[number] | undefined = flow.options.find(option => option.id === choice.optionId);
      requireThat(option, 'UNKNOWN_OPTION');
      reached.push({ visit: visitedCueCount - 1, cueId: cue.id, prompt: flow.prompt,
        options: flow.options.map(item => ({ ...item })), selectedOptionId: choice.optionId });
      decisionIndex += 1;
      position = option.target === null ? null : positions.get(option.target)!;
    }
  }
  requireThat(decisionIndex === selection.decisions.length, 'EXCESS_DECISIONS');
  return freeze({ complete: true, reached, visitedCueCount });
}
