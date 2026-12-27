/**
 * In-memory editorial operations only.
 *
 * Contract validity, digests, identity requirements, composition binding, and
 * approval semantics are validated by the YAYAY Engine. These helpers preserve
 * user-authored references and make changed content require an explicit new
 * approval selection before preview; they are not an independent contract loader.
 */
import { createCharacterDraft } from './authoring';
import type { CharacterDraft, CueDraft, PortrayalDraft, StudioDraft } from './authoring';

export function compositionToDraft(source: StudioDraft): StudioDraft {
  return { ...source, composition: { ...source.composition, status: 'draft' } };
}

export function reviseComposition(
  source: StudioDraft,
  patch: Partial<StudioDraft['composition']>,
): StudioDraft {
  const composition = { ...source.composition, ...patch };
  const changedMeaning = Object.keys(patch).some((key) => key !== 'status');
  return {
    ...source,
    composition: changedMeaning ? { ...composition, status: 'draft' } : composition,
  };
}

export function reviseCharacter(
  source: StudioDraft,
  index: number,
  patch: Partial<CharacterDraft>,
): StudioDraft {
  if (!source.characters[index]) return source;
  const changedMeaning = Object.keys(patch).some((key) => key !== 'status');
  const characters = source.characters.map((character, characterIndex) => {
    if (index !== characterIndex) return character;
    const revised = { ...character, ...patch };
    if (!changedMeaning) return revised;
    return {
      ...revised,
      status: 'draft' as const,
      portrayal: revised.portrayal
        ? { ...revised.portrayal, status: 'draft' as const }
        : null,
    };
  });
  return compositionToDraft({ ...source, characters });
}

export function revisePortrayal(
  source: StudioDraft,
  index: number,
  patch: Partial<PortrayalDraft>,
): StudioDraft {
  if (!source.characters[index]?.portrayal) return source;
  const changedMeaning = Object.keys(patch).some((key) => key !== 'status');
  const characters = source.characters.map((character, characterIndex) => {
    if (index !== characterIndex || !character.portrayal) return character;
    return {
      ...character,
      portrayal: {
        ...character.portrayal,
        ...patch,
        status: changedMeaning ? 'draft' as const : (patch.status ?? character.portrayal.status),
      },
    };
  });
  return compositionToDraft({ ...source, characters });
}

export function reviseCue(source: StudioDraft, index: number, patch: Partial<CueDraft>): StudioDraft {
  if (!source.cues[index]) return source;
  return compositionToDraft({
    ...source,
    cues: source.cues.map((cue, cueIndex) => cueIndex === index ? { ...cue, ...patch } : cue),
  });
}

/**
 * Renaming a cue is an identity refactor: preserve the authored branch targets
 * rather than pointing them to a nonexistent old cue ID.
 */
export function renameCue(source: StudioDraft, index: number, nextId: string): StudioDraft {
  const previousId = source.cues[index]?.id;
  if (previousId === undefined || previousId === nextId) return source;
  const cues = source.cues.map((cue, cueIndex) => ({
    ...cue,
    id: cueIndex === index ? nextId : cue.id,
    branch: cue.branch
      ? {
          ...cue.branch,
          options: [
            cue.branch.options[0].target === previousId
              ? { ...cue.branch.options[0], target: nextId }
              : cue.branch.options[0],
            cue.branch.options[1].target === previousId
              ? { ...cue.branch.options[1], target: nextId }
              : cue.branch.options[1],
          ] as const,
        }
      : null,
  }));
  return compositionToDraft({ ...source, cues });
}

export function cueIsReferenced(source: StudioDraft, index: number): boolean {
  const id = source.cues[index]?.id;
  if (id === undefined) return false;
  return source.cues.some((cue, cueIndex) =>
    cueIndex !== index && cue.branch?.options.some((option) => option.target === id),
  );
}

export function roleIsReferenced(source: StudioDraft, roleId: string): boolean {
  return source.cues.some((cue) =>
    (cue.kind === 'dialogue' || cue.kind === 'narration') &&
    (cue.speakerRole === roleId || cue.recipientRoles.includes(roleId)),
  );
}

/** Allocate an ID not already used by imported/edited content. */
export function nextCueIdentity(
  source: StudioDraft,
  firstCandidate: number,
): { readonly id: string; readonly nextOrdinal: number } {
  const taken = new Set(source.cues.map((cue) => cue.id));
  let ordinal = Math.max(1, firstCandidate);
  while (taken.has(`cue-${ordinal}`)) ordinal++;
  return { id: `cue-${ordinal}`, nextOrdinal: ordinal + 1 };
}

/** Preserve both role identity and source artifact identity when adding cast. */
export function nextCharacterIdentity(
  source: StudioDraft,
  firstCandidate: number,
): { readonly character: CharacterDraft; readonly nextOrdinal: number } {
  const roleIds = new Set(source.characters.map((character) => character.roleId));
  const artifactIds = new Set(source.characters.flatMap((character) =>
    character.portrayal ? [character.id, character.portrayal.id] : [character.id],
  ));
  let ordinal = Math.max(1, firstCandidate);
  let proposed = createCharacterDraft(ordinal - 1);
  while (roleIds.has(proposed.roleId) || artifactIds.has(proposed.id)) {
    ordinal++;
    proposed = createCharacterDraft(ordinal - 1);
  }
  return { character: proposed, nextOrdinal: ordinal + 1 };
}

/** Imported approval fields are not an authority or an approval receipt. */
export function importedWorkspaceAsDraft(source: StudioDraft): StudioDraft {
  return {
    ...source,
    composition: { ...source.composition, status: 'draft' },
    characters: source.characters.map((character) => ({
      ...character,
      status: 'draft' as const,
      portrayal: character.portrayal
        ? { ...character.portrayal, status: 'draft' as const }
        : null,
    })),
  };
}
