import { parseCompositionJson } from '@nobodyworld/yayay-character-engine/composition';
import {
  diffAuthoringState,
  previewApprovedComposition,
  validateCharacterDraft,
  validateCompositionDraft,
  validatePortrayalDraft,
  validateReleaseDraft,
} from './engine-bridge';
import type {
  CompositionPreviewResult,
  EngineValidationResult,
} from './engine-bridge';

export type ApprovalStatus = 'draft' | 'approved';
export type CueKind = 'dialogue' | 'narration' | 'prose' | 'heading';
export type RoleId = string;
export type CastArtifactKind = 'character' | 'portrayal';

export interface DepartureDraft {
  readonly field: string;
  readonly rationale: string;
}

export interface PortrayalDraft {
  readonly id: string;
  readonly revision: string;
  readonly status: ApprovalStatus;
  readonly name: string;
  readonly summary: string;
  readonly background: string;
  readonly speechStyle: string;
  readonly departures: readonly DepartureDraft[];
}

export interface BranchOptionDraft {
  readonly id: string;
  readonly label: string;
  readonly target: string | null;
}

export interface BranchDraft {
  readonly prompt: string;
  readonly options: readonly [BranchOptionDraft, BranchOptionDraft];
}

export interface CharacterDraft {
  readonly roleId: RoleId;
  readonly castKind: CastArtifactKind;
  readonly portrayal: PortrayalDraft | null;
  readonly id: string;
  readonly revision: string;
  readonly status: ApprovalStatus;
  readonly name: string;
  readonly summary: string;
  readonly background: string;
  readonly speechStyle: string;
  readonly values: readonly string[];
  readonly priorities: readonly string[];
  readonly wants: readonly string[];
  readonly fears: readonly string[];
  readonly obligations: readonly string[];
  readonly loyalties: readonly string[];
  readonly speechDirectives: readonly string[];
  readonly constraints: readonly string[];
  readonly knowledgeRefs: readonly string[];
  readonly relationshipRefs: readonly string[];
}

export interface CueDraft {
  readonly id: string;
  readonly kind: CueKind;
  readonly speakerRole: RoleId;
  readonly recipientRoles: readonly RoleId[];
  readonly text: string;
  readonly direction: string;
  readonly branch: BranchDraft | null;
}

export interface StudioDraft {
  readonly composition: {
    readonly id: string;
    readonly revision: string;
    readonly status: ApprovalStatus;
    readonly title: string;
  };
  readonly characters: readonly CharacterDraft[];
  readonly cues: readonly CueDraft[];
}

export type CandidateReleaseBundleResult =
  | { readonly ok: true; readonly source: string; readonly count: number }
  | { readonly ok: false; readonly code: string };

export interface StudioValidation {
  readonly characterSources: readonly string[];
  readonly characterResults: readonly EngineValidationResult[];
  readonly portrayalSources: readonly (string | null)[];
  readonly portrayalResults: readonly (EngineValidationResult | null)[];
  readonly castSources: readonly string[];
  readonly castResults: readonly EngineValidationResult[];
  readonly compositionSource: string | null;
  readonly compositionResult: EngineValidationResult | null;
  readonly ok: boolean;
}

function defaultCharacter(roleId: RoleId, suffix: string): CharacterDraft {
  return {
    roleId,
    castKind: 'character',
    portrayal: null,
    id: `character-${suffix}`,
    revision: 'r1',
    status: 'draft',
    name: `Character ${suffix.toUpperCase()}`,
    summary: `Authored character ${suffix.toUpperCase()}.`,
    background: '',
    speechStyle: 'Direct and thoughtful.',
    values: [],
    priorities: [],
    wants: [],
    fears: [],
    obligations: [],
    loyalties: [],
    speechDirectives: [],
    constraints: [],
    knowledgeRefs: [],
    relationshipRefs: [],
  };
}

export function createCharacterDraft(index: number): CharacterDraft {
  const ordinal = index + 1;
  return {
    ...defaultCharacter(`role-${ordinal}`, String(ordinal)),
    name: `Character ${ordinal}`,
    summary: `Authored character ${ordinal}.`,
  };
}

export function createPortrayalDraft(character: CharacterDraft): PortrayalDraft {
  return {
    id: `${character.id}-portrayal`,
    revision: 'r1',
    status: 'draft',
    name: character.name,
    summary: `Adaptation of ${character.name} for this work.`,
    background: character.background,
    speechStyle: character.speechStyle,
    departures: [],
  };
}

export const initialStudioDraft: StudioDraft = {
  composition: {
    id: 'first-conversation',
    revision: 'r1',
    status: 'draft',
    title: 'First conversation',
  },
  characters: [
    {
      ...defaultCharacter('role-a', 'a'),
      name: 'Character A',
      summary: 'The first authored character.',
      speechStyle: 'Direct and thoughtful.',
    },
    {
      ...defaultCharacter('role-b', 'b'),
      name: 'Character B',
      summary: 'The second authored character.',
      speechStyle: 'Measured and curious.',
    },
  ],
  cues: [
    {
      id: 'line-1',
      kind: 'dialogue',
      speakerRole: 'role-a',
      recipientRoles: ['role-b'],
      text: 'We should decide what happens next.',
      direction: '',
      branch: null,
    },
    {
      id: 'line-2',
      kind: 'dialogue',
      speakerRole: 'role-b',
      recipientRoles: ['role-a'],
      text: 'Then let us make it deliberate.',
      direction: '',
      branch: null,
    },
  ],
};

function behaviorObject(
  character: CharacterDraft,
  background = character.background,
  speechStyle = character.speechStyle,
) {
  return {
    background: background.trim() ? background : null,
    values: [...character.values],
    priorities: [...character.priorities],
    wants: [...character.wants],
    fears: [...character.fears],
    obligations: [...character.obligations],
    loyalties: [...character.loyalties],
    speech: {
      style: speechStyle,
      directives: [...character.speechDirectives],
      examples: [],
    },
    constraints: [...character.constraints],
    knowledgeRefs: [...character.knowledgeRefs],
    relationshipRefs: [...character.relationshipRefs],
  };
}

function characterObject(draft: CharacterDraft) {
  return {
    schema: 'yayay.character/0.1',
    id: draft.id,
    revision: draft.revision,
    status: draft.status,
    name: draft.name,
    summary: draft.summary,
    behavior: behaviorObject(draft),
    capabilities: {
      required: [],
      optional: [],
    },
  };
}

export function characterSource(draft: CharacterDraft): string {
  return JSON.stringify(characterObject(draft), null, 2);
}

function portrayalObject(character: CharacterDraft, portrayal: PortrayalDraft) {
  return {
    schema: 'yayay.portrayal/0.1',
    id: portrayal.id,
    revision: portrayal.revision,
    status: portrayal.status,
    name: portrayal.name,
    summary: portrayal.summary,
    source: {
      kind: 'character',
      id: character.id,
      revision: character.revision,
    },
    departures: portrayal.departures.map((departure) => ({
      field: departure.field,
      rationale: departure.rationale,
    })),
    behavior: behaviorObject(character, portrayal.background, portrayal.speechStyle),
    capabilities: {
      required: [],
      optional: [],
    },
  };
}

export function portrayalSource(character: CharacterDraft): string | null {
  if (!character.portrayal) return null;
  return JSON.stringify(portrayalObject(character, character.portrayal), null, 2);
}

function cueObject(cue: CueDraft) {
  const flow = cue.branch
    ? {
        flow: {
          kind: 'branch' as const,
          prompt: cue.branch.prompt,
          options: cue.branch.options.map((option) => ({
            id: option.id,
            label: option.label,
            target: option.target,
          })),
        },
      }
    : {};

  if (cue.kind === 'prose' || cue.kind === 'heading') {
    return { id: cue.id, kind: cue.kind, text: cue.text, ...flow };
  }
  return {
    id: cue.id,
    kind: cue.kind,
    speaker: cue.speakerRole,
    text: cue.text,
    ...(cue.recipientRoles.length ? { recipients: [...cue.recipientRoles] } : {}),
    ...(cue.direction.trim() ? { direction: cue.direction } : {}),
    ...flow,
  };
}

function compositionObject(
  draft: StudioDraft,
  castResults: readonly Extract<EngineValidationResult, { ok: true }>[],
) {
  const hasFlow = draft.cues.some((cue) => cue.branch !== null);
  return {
    schema: 'yayay.composition/0.1',
    id: draft.composition.id,
    revision: draft.composition.revision,
    status: draft.composition.status,
    title: draft.composition.title,
    cast: draft.characters.map((character, index) => {
      const result = castResults[index]!;
      return {
        roleId: character.roleId,
        kind: character.castKind,
        id: result.id,
        revision: result.revision,
        digest: result.digest,
      };
    }),
    cues: draft.cues.map(cueObject),
    capabilities: {
      required: [
        'yayay.composition/1',
        ...(hasFlow ? ['yayay.composition-flow/1'] : []),
      ],
      optional: [],
    },
  };
}

export async function validateStudioDraft(draft: StudioDraft): Promise<StudioValidation> {
  const characterSources = draft.characters.map(characterSource);
  const characterResults = await Promise.all(characterSources.map(validateCharacterDraft));

  const portrayalSources = draft.characters.map(portrayalSource);
  const portrayalResults = await Promise.all(
    portrayalSources.map((source) =>
      source === null ? Promise.resolve(null) : validatePortrayalDraft(source),
    ),
  );

  const castSources = draft.characters.map((character, index) => {
    if (character.castKind === 'character') return characterSources[index]!;
    return portrayalSources[index] ?? '';
  });
  const castResults = draft.characters.map((character, index) => {
    if (character.castKind === 'character') return characterResults[index]!;
    return portrayalResults[index] ?? { ok: false as const, code: 'PORTRAYAL_REQUIRED' };
  });

  if (castResults.some((result) => !result.ok)) {
    return {
      characterSources,
      characterResults,
      portrayalSources,
      portrayalResults,
      castSources,
      castResults,
      compositionSource: null,
      compositionResult: null,
      ok: false,
    };
  }

  const prepared = castResults as readonly Extract<EngineValidationResult, { ok: true }>[];
  const compositionSource = JSON.stringify(
    compositionObject(draft, prepared),
    null,
    2,
  );
  const compositionResult = await validateCompositionDraft(compositionSource);
  return {
    characterSources,
    characterResults,
    portrayalSources,
    portrayalResults,
    castSources,
    castResults,
    compositionSource,
    compositionResult,
    ok:
      characterResults.every((result) => result.ok) &&
      portrayalResults.every((result) => result === null || result.ok) &&
      compositionResult.ok,
  };
}

export function compareStudioDrafts(before: StudioDraft, after: StudioDraft) {
  return diffAuthoringState(before, after);
}

function releaseManifest(
  kind: 'character' | 'portrayal',
  id: string,
  revision: string,
  digest: string,
  label: string,
) {
  return {
    schema: 'yayay.release/0.1',
    kind,
    id: `release.${id}`,
    revision,
    status: 'candidate',
    content: {
      kind,
      id,
      revision,
      digest,
    },
    contentDigest: digest,
    supersedes: null,
    capabilities: {
      required: [],
      optional: [],
    },
    label,
    notes: null,
  };
}

export async function prepareCandidateReleaseBundle(
  draft: StudioDraft,
): Promise<CandidateReleaseBundleResult> {
  const validation = await validateStudioDraft(draft);
  if (!validation.ok) return { ok: false, code: 'AUTHORING_VALIDATION_FAILED' };

  const candidates = new Map<string, ReturnType<typeof releaseManifest>>();
  function addCandidate(
    kind: 'character' | 'portrayal',
    id: string,
    revision: string,
    digest: string,
    label: string,
  ): boolean {
    const key = `${kind}:${id}:${revision}`;
    const prior = candidates.get(key);
    if (prior) return prior.contentDigest === digest;
    candidates.set(key, releaseManifest(kind, id, revision, digest, label));
    return true;
  }

  for (let index = 0; index < draft.characters.length; index++) {
    const character = draft.characters[index]!;
    const characterResult = validation.characterResults[index];
    if (character.status === 'approved' && characterResult?.ok) {
      if (!addCandidate(
        'character',
        characterResult.id,
        characterResult.revision,
        characterResult.digest,
        character.name,
      )) return { ok: false, code: 'CONFLICTING_ARTIFACT_REVISIONS' };
    }

    const portrayal = character.portrayal;
    const portrayalResult = validation.portrayalResults[index];
    if (portrayal?.status === 'approved' && portrayalResult?.ok) {
      if (!addCandidate(
        'portrayal',
        portrayalResult.id,
        portrayalResult.revision,
        portrayalResult.digest,
        portrayal.name,
      )) return { ok: false, code: 'CONFLICTING_ARTIFACT_REVISIONS' };
    }
  }

  const manifests = [...candidates.values()];
  if (manifests.length === 0) return { ok: false, code: 'NO_APPROVED_ARTIFACTS' };

  for (const manifest of manifests) {
    const result = await validateReleaseDraft(JSON.stringify(manifest));
    if (!result.ok) return { ok: false, code: `RELEASE_${result.code}` };
  }

  return {
    ok: true,
    count: manifests.length,
    source: JSON.stringify(
      {
        schema: 'yayay.studio-release-bundle/0.1',
        status: 'candidate',
        releases: manifests,
      },
      null,
      2,
    ),
  };
}

export async function previewStudioDraft(
  draft: StudioDraft,
  decisions: readonly { readonly cueId: string; readonly optionId: string }[] = [],
  acknowledgedWarnings: readonly string[] = [],
): Promise<CompositionPreviewResult> {
  const validation = await validateStudioDraft(draft);
  if (!validation.ok || validation.compositionSource === null) {
    return { ok: false, code: 'AUTHORING_VALIDATION_FAILED' };
  }
  return previewApprovedComposition(
    validation.castSources,
    validation.compositionSource,
    decisions,
    acknowledgedWarnings,
  );
}

export const STUDIO_WORKSPACE_SCHEMA = 'yayay.studio-workspace/0.3' as const;
const LEGACY_WORKSPACE_SCHEMAS = new Set([
  'yayay.studio-workspace/0.1',
  'yayay.studio-workspace/0.2',
]);

export type WorkspaceImportResult =
  | { readonly ok: true; readonly draft: StudioDraft; readonly migratedFrom: string | null }
  | { readonly ok: false; readonly code: string };

function isRecord(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

function onlyKnownKeys(value: Record<string, unknown>, keys: readonly string[]): boolean {
  return Object.keys(value).every((key) => keys.includes(key));
}

function hasAllKeys(value: Record<string, unknown>, keys: readonly string[]): boolean {
  return keys.every((key) => Object.hasOwn(value, key));
}

function isApprovalStatus(value: unknown): value is ApprovalStatus {
  return value === 'draft' || value === 'approved';
}

function isCueKind(value: unknown): value is CueKind {
  return value === 'dialogue' || value === 'narration' || value === 'prose' || value === 'heading';
}

function isCastKind(value: unknown): value is CastArtifactKind {
  return value === 'character' || value === 'portrayal';
}

function readStringList(value: unknown): readonly string[] | null {
  if (value === undefined) return [];
  if (!Array.isArray(value) || !value.every((item) => typeof item === 'string')) return null;
  return [...value];
}

function readDepartures(value: unknown): readonly DepartureDraft[] | null {
  if (value === undefined) return [];
  if (!Array.isArray(value)) return null;
  const departures = value.map((item) => {
    if (!isRecord(item) || !onlyKnownKeys(item, ['field', 'rationale']) ||
        typeof item.field !== 'string' || typeof item.rationale !== 'string') {
      return null;
    }
    return { field: item.field, rationale: item.rationale };
  });
  if (departures.some((item) => item === null)) return null;
  return departures as DepartureDraft[];
}

function readPortrayal(value: unknown): PortrayalDraft | null {
  if (value === null || value === undefined) return null;
  if (
    !isRecord(value) ||
    !onlyKnownKeys(value, ['id', 'revision', 'status', 'name', 'summary', 'background', 'speechStyle', 'departures']) ||
    !hasAllKeys(value, ['id', 'revision', 'status', 'name', 'summary', 'background', 'speechStyle', 'departures']) ||
    typeof value.id !== 'string' ||
    typeof value.revision !== 'string' ||
    !isApprovalStatus(value.status) ||
    typeof value.name !== 'string' ||
    typeof value.summary !== 'string' ||
    typeof value.background !== 'string' ||
    typeof value.speechStyle !== 'string'
  ) return null;
  const departures = readDepartures(value.departures);
  if (!departures) return null;
  return {
    id: value.id,
    revision: value.revision,
    status: value.status,
    name: value.name,
    summary: value.summary,
    background: value.background,
    speechStyle: value.speechStyle,
    departures,
  };
}

function readCharacter(
  value: unknown,
  fallbackRoleId: string | undefined,
  strict: boolean,
): CharacterDraft | null {
  if (!isRecord(value)) return null;
  const keys = [
    'roleId', 'castKind', 'portrayal', 'id', 'revision', 'status', 'name',
    'summary', 'background', 'speechStyle', 'values', 'priorities', 'wants',
    'fears', 'obligations', 'loyalties', 'speechDirectives', 'constraints',
    'knowledgeRefs', 'relationshipRefs',
  ];
  if (!onlyKnownKeys(value, keys) || (strict && !hasAllKeys(value, keys))) return null;
  const roleId = typeof value.roleId === 'string' ? value.roleId : fallbackRoleId;
  const castKind = value.castKind === undefined ? 'character' : value.castKind;
  if (
    typeof roleId !== 'string' ||
    !isCastKind(castKind) ||
    typeof value.id !== 'string' ||
    typeof value.revision !== 'string' ||
    !isApprovalStatus(value.status) ||
    typeof value.name !== 'string' ||
    typeof value.summary !== 'string' ||
    typeof value.background !== 'string' ||
    typeof value.speechStyle !== 'string'
  ) return null;

  const values = readStringList(value.values);
  const priorities = readStringList(value.priorities);
  const wants = readStringList(value.wants);
  const fears = readStringList(value.fears);
  const obligations = readStringList(value.obligations);
  const loyalties = readStringList(value.loyalties);
  const speechDirectives = readStringList(value.speechDirectives);
  const constraints = readStringList(value.constraints);
  const knowledgeRefs = readStringList(value.knowledgeRefs);
  const relationshipRefs = readStringList(value.relationshipRefs);
  const portrayal = readPortrayal(value.portrayal);
  if (
    !values || !priorities || !wants || !fears || !obligations || !loyalties ||
    !speechDirectives || !constraints || !knowledgeRefs || !relationshipRefs ||
    (value.portrayal !== undefined && value.portrayal !== null && portrayal === null)
  ) {
    return null;
  }
  if (castKind === 'portrayal' && portrayal === null) return null;

  return {
    roleId,
    castKind,
    portrayal,
    id: value.id,
    revision: value.revision,
    status: value.status,
    name: value.name,
    summary: value.summary,
    background: value.background,
    speechStyle: value.speechStyle,
    values,
    priorities,
    wants,
    fears,
    obligations,
    loyalties,
    speechDirectives,
    constraints,
    knowledgeRefs,
    relationshipRefs,
  };
}

function readBranch(value: unknown): BranchDraft | null {
  if (value === null || value === undefined) return null;
  if (!isRecord(value) || !onlyKnownKeys(value, ['prompt', 'options']) ||
      typeof value.prompt !== 'string' || !Array.isArray(value.options) || value.options.length !== 2) {
    return null;
  }
  const options = value.options.map((option) => {
    if (
      !isRecord(option) ||
      !onlyKnownKeys(option, ['id', 'label', 'target']) ||
      typeof option.id !== 'string' ||
      typeof option.label !== 'string' ||
      !(option.target === null || typeof option.target === 'string')
    ) return null;
    return { id: option.id, label: option.label, target: option.target };
  });
  if (!options[0] || !options[1]) return null;
  return { prompt: value.prompt, options: [options[0], options[1]] };
}

function readCue(value: unknown, schema: string): CueDraft | null {
  if (!isRecord(value)) return null;
  const current = schema === STUDIO_WORKSPACE_SCHEMA;
  const keys = [
    'id', 'kind', 'speakerRole',
    schema === 'yayay.studio-workspace/0.1' ? 'recipientRole' : 'recipientRoles',
    'text', 'direction', 'branch',
  ];
  const required = [
    'id', 'kind', 'speakerRole', 'recipientRoles', 'text', 'direction', 'branch',
  ];
  if (!onlyKnownKeys(value, keys) || (current && !hasAllKeys(value, required))) return null;
  if (
    typeof value.id !== 'string' ||
    !isCueKind(value.kind) ||
    typeof value.speakerRole !== 'string' ||
    typeof value.text !== 'string' ||
    typeof value.direction !== 'string'
  ) return null;

  let recipientRoles: readonly string[] | null;
  if (schema === 'yayay.studio-workspace/0.1') {
    const recipientRole = value.recipientRole;
    recipientRoles =
      recipientRole === undefined || recipientRole === null
        ? []
        : typeof recipientRole === 'string'
          ? [recipientRole]
          : null;
  } else {
    recipientRoles = readStringList(value.recipientRoles);
  }
  if (!recipientRoles) return null;

  const branch = readBranch(value.branch);
  if (value.branch !== null && value.branch !== undefined && branch === null) return null;
  return {
    id: value.id,
    kind: value.kind,
    speakerRole: value.speakerRole,
    recipientRoles,
    text: value.text,
    direction: value.direction,
    branch,
  };
}

function readStudioDraft(value: unknown, schema: string): StudioDraft | null {
  if (!isRecord(value) || !onlyKnownKeys(value, ['composition', 'characters', 'cues']) ||
      !isRecord(value.composition) || !onlyKnownKeys(value.composition, ['id', 'revision', 'status', 'title']) ||
      !Array.isArray(value.characters) || !Array.isArray(value.cues)) {
    return null;
  }
  if (
    typeof value.composition.id !== 'string' ||
    typeof value.composition.revision !== 'string' ||
    !isApprovalStatus(value.composition.status) ||
    typeof value.composition.title !== 'string' ||
    value.characters.length < 1 ||
    value.characters.length > 32 ||
    value.cues.length < 1
  ) return null;

  const characters = value.characters.map((character, index) => {
    const fallback =
      schema === 'yayay.studio-workspace/0.1' && index === 0 ? 'role-a' :
      schema === 'yayay.studio-workspace/0.1' && index === 1 ? 'role-b' :
      undefined;
    return readCharacter(character, fallback, schema === STUDIO_WORKSPACE_SCHEMA);
  });
  const cues = value.cues.map((cue) => readCue(cue, schema));
  if (characters.some((character) => character === null) || cues.some((cue) => cue === null)) return null;

  return {
    composition: {
      id: value.composition.id,
      revision: value.composition.revision,
      status: value.composition.status,
      title: value.composition.title,
    },
    characters: characters as CharacterDraft[],
    cues: cues as CueDraft[],
  };
}

export function exportStudioWorkspace(draft: StudioDraft): string {
  return JSON.stringify(
    {
      schema: STUDIO_WORKSPACE_SCHEMA,
      draft,
    },
    null,
    2,
  );
}

export async function importStudioWorkspace(source: string): Promise<WorkspaceImportResult> {
  if (typeof source !== 'string' || new TextEncoder().encode(source).byteLength > 1_048_576) {
    return { ok: false, code: 'WORKSPACE_INPUT_TOO_LARGE' };
  }

  let parsed: unknown;
  try {
    // Reuse the Engine's bounded duplicate-key/Unicode-aware JSON reader.
    // Studio owns only its workspace envelope mapping, not JSON parsing semantics.
    parsed = parseCompositionJson(source);
  } catch {
    return { ok: false, code: 'WORKSPACE_INVALID_JSON' };
  }

  if (!isRecord(parsed) || !onlyKnownKeys(parsed, ['schema', 'draft']) ||
      !hasAllKeys(parsed, ['schema', 'draft']) || typeof parsed.schema !== 'string') {
    return { ok: false, code: 'WORKSPACE_SCHEMA_MISMATCH' };
  }
  const schema = parsed.schema;
  if (schema !== STUDIO_WORKSPACE_SCHEMA && !LEGACY_WORKSPACE_SCHEMAS.has(schema)) {
    return { ok: false, code: 'WORKSPACE_SCHEMA_MISMATCH' };
  }

  const draft = readStudioDraft(parsed.draft, schema);
  if (!draft) return { ok: false, code: 'WORKSPACE_INVALID_SHAPE' };

  // Engine validation is the authority for every authored branch and target.
  // Keep the complete workspace intact; the editor must expose all visited choices.
  const validation = await validateStudioDraft(draft);
  if (!validation.ok) return { ok: false, code: 'WORKSPACE_ENGINE_REJECTED' };

  return {
    ok: true,
    draft: structuredClone(draft),
    migratedFrom: schema === STUDIO_WORKSPACE_SCHEMA ? null : schema,
  };
}

export function nextRevisionId(current: string): string {
  const match = /^r([0-9]+)$/.exec(current);
  if (match) return `r${Number(match[1]) + 1}`;
  return `${current}-next`;
}

export function createNextDraftRevision(draft: StudioDraft): StudioDraft {
  return {
    composition: {
      ...draft.composition,
      revision: nextRevisionId(draft.composition.revision),
      status: 'draft',
    },
    characters: draft.characters.map((character) => ({
      ...character,
      revision: nextRevisionId(character.revision),
      status: 'draft' as const,
      portrayal: character.portrayal
        ? {
            ...character.portrayal,
            revision: nextRevisionId(character.portrayal.revision),
            status: 'draft' as const,
          }
        : null,
    })),
    cues: structuredClone(draft.cues),
  };
}
