import { loadCharacter, loadPortrayal } from '@nobodyworld/yayay-character-engine/artifacts';
import {
  bindComposition,
  exportCompositionText,
  exportPerformanceDraft,
  loadComposition,
  resolveComposition,
  inspectCompositionPath,
} from '@nobodyworld/yayay-character-engine/composition';
import type { CompositionPathInspection } from '@nobodyworld/yayay-character-engine/composition';
import { loadRelease } from '@nobodyworld/yayay-character-engine/releases';
import { diffJson } from '@nobodyworld/yayay-character-engine/story-contracts';
import type { Json } from '@nobodyworld/yayay-character-engine/validation';

export type EngineValidationResult =
  | { readonly ok: true; readonly id: string; readonly revision: string; readonly digest: string }
  | { readonly ok: false; readonly code: string };

export type EngineBridgeProbe =
  | {
      readonly ok: true;
      readonly characterDigest: string;
      readonly compositionDigest: string;
    }
  | { readonly ok: false; readonly code: string };

export type CompositionPreviewResult =
  | {
      readonly ok: true;
      readonly manuscript: string;
      readonly screenplay: string;
      readonly performance: ReturnType<typeof exportPerformanceDraft>;
    }
  | { readonly ok: false; readonly code: string; readonly warnings?: readonly string[] };

function errorCode(error: unknown): string {
  if (error && typeof error === 'object' && 'code' in error) {
    const value = (error as { code?: unknown }).code;
    if (typeof value === 'string' && value.length > 0) return value;
  }
  return 'ENGINE_VALIDATION_FAILED';
}

export async function validateCharacterDraft(source: string): Promise<EngineValidationResult> {
  try {
    const prepared = await loadCharacter(source);
    return {
      ok: true,
      id: prepared.data.id,
      revision: prepared.data.revision,
      digest: prepared.digest,
    };
  } catch (error) {
    return { ok: false, code: errorCode(error) };
  }
}

export async function validatePortrayalDraft(source: string): Promise<EngineValidationResult> {
  try {
    const prepared = await loadPortrayal(source);
    return {
      ok: true,
      id: prepared.data.id,
      revision: prepared.data.revision,
      digest: prepared.digest,
    };
  } catch (error) {
    return { ok: false, code: errorCode(error) };
  }
}

export async function validateReleaseDraft(source: string): Promise<EngineValidationResult> {
  try {
    const prepared = await loadRelease(source);
    return {
      ok: true,
      id: prepared.data.id,
      revision: prepared.data.revision,
      digest: prepared.digest,
    };
  } catch (error) {
    return { ok: false, code: errorCode(error) };
  }
}

export async function validateCompositionDraft(source: string): Promise<EngineValidationResult> {
  try {
    const prepared = await loadComposition(source);
    return {
      ok: true,
      id: prepared.data.id,
      revision: prepared.data.revision,
      digest: prepared.digest,
    };
  } catch (error) {
    return { ok: false, code: errorCode(error) };
  }
}

export type StudioPathInspectionResult =
  | { readonly ok: true; readonly path: CompositionPathInspection }
  | { readonly ok: false; readonly code: string };

/** Engine-authored traversal; Studio only renders the returned visited decisions. */
export async function inspectAuthoringPath(
  compositionSource: string,
  decisions: readonly { readonly cueId: string; readonly optionId: string }[],
): Promise<StudioPathInspectionResult> {
  try {
    const prepared = await loadComposition(compositionSource);
    return { ok: true, path: inspectCompositionPath(prepared, decisions) };
  } catch (error) {
    return { ok: false, code: errorCode(error) };
  }
}

export function diffAuthoringState(before: unknown, after: unknown) {
  const left = JSON.parse(JSON.stringify(before)) as Json;
  const right = JSON.parse(JSON.stringify(after)) as Json;
  return diffJson(left, right, 1000, { traverseArrays: true });
}

async function loadArtifactSource(source: string) {
  let parsed: unknown;
  try {
    parsed = JSON.parse(source);
  } catch {
    throw new Error('INVALID_ARTIFACT_SOURCE');
  }
  if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
    throw new Error('INVALID_ARTIFACT_SOURCE');
  }
  const schema = (parsed as { schema?: unknown }).schema;
  if (schema === 'yayay.character/0.1') return loadCharacter(source);
  if (schema === 'yayay.portrayal/0.1') return loadPortrayal(source);
  throw new Error('UNSUPPORTED_ARTIFACT_SOURCE');
}

export async function previewApprovedComposition(
  artifactSources: readonly string[],
  compositionSource: string,
  decisions: readonly { readonly cueId: string; readonly optionId: string }[] = [],
  acknowledgedWarnings: readonly string[] = [],
): Promise<CompositionPreviewResult> {
  try {
    const loaded = await Promise.all(artifactSources.map(loadArtifactSource));
    // The Engine permits one pinned character revision to occupy several cast roles,
    // but bindComposition expects each underlying artifact snapshot exactly once.
    const distinct = new Map<string, (typeof loaded)[number]>();
    for (const artifact of loaded) {
      const key = `${artifact.data.schema}:${artifact.data.id}:${artifact.data.revision}`;
      const previous = distinct.get(key);
      if (previous && previous.digest !== artifact.digest) {
        return { ok: false, code: 'CONFLICTING_CAST_SNAPSHOTS' };
      }
      if (!previous) distinct.set(key, artifact);
    }
    const composition = await loadComposition(compositionSource);
    const bound = bindComposition(composition, [...distinct.values()]);
    // Warning review is an explicit author decision. Do not silently populate
    // acknowledgments merely because the Engine reported optional-capability loss.
    if (bound.warnings.some((warning) => !acknowledgedWarnings.includes(warning))) {
      return {
        ok: false,
        code: 'WARNINGS_REQUIRE_ACKNOWLEDGMENT',
        warnings: [...bound.warnings],
      };
    }
    const selected = await resolveComposition(
      bound,
      JSON.stringify({
        schema: 'yayay.composition-selection/0.1',
        compositionDigest: composition.digest,
        decisions: [...decisions],
        acknowledgedWarnings: [...acknowledgedWarnings],
      }),
    );
    return {
      ok: true,
      manuscript: exportCompositionText(selected, 'manuscript').text,
      screenplay: exportCompositionText(selected, 'screenplay').text,
      performance: exportPerformanceDraft(selected),
    };
  } catch (error) {
    return { ok: false, code: errorCode(error) };
  }
}

const bridgeCharacter = {
  schema: 'yayay.character/0.1',
  id: 'studio-bridge-character',
  revision: 'draft-1',
  status: 'draft',
  name: 'Bridge Character',
  summary: 'Synthetic browser bridge validation character.',
  behavior: {
    background: null,
    values: [],
    priorities: [],
    wants: [],
    fears: [],
    obligations: [],
    loyalties: [],
    speech: {
      style: 'Plainspoken and concise.',
      directives: [],
      examples: [],
    },
    constraints: [],
    knowledgeRefs: [],
    relationshipRefs: [],
  },
  capabilities: {
    required: [],
    optional: [],
  },
} as const;

export async function probeEngineBridge(): Promise<EngineBridgeProbe> {
  const character = await validateCharacterDraft(JSON.stringify(bridgeCharacter));
  if (!character.ok) return character;

  const composition = {
    schema: 'yayay.composition/0.1',
    id: 'studio-bridge-composition',
    revision: 'draft-1',
    status: 'draft',
    title: 'Studio bridge check',
    cast: [
      {
        roleId: 'speaker',
        kind: 'character',
        id: bridgeCharacter.id,
        revision: bridgeCharacter.revision,
        digest: character.digest,
      },
    ],
    cues: [
      {
        id: 'line-1',
        kind: 'narration',
        speaker: 'speaker',
        text: 'The browser is using the YAYAY engine.',
      },
    ],
    capabilities: {
      required: ['yayay.composition/1'],
      optional: [],
    },
  } as const;

  const selected = await validateCompositionDraft(JSON.stringify(composition));
  if (!selected.ok) return selected;

  return {
    ok: true,
    characterDigest: character.digest,
    compositionDigest: selected.digest,
  };
}
