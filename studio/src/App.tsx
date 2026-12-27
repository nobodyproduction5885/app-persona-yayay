import { useEffect, useMemo, useRef, useState } from 'react';
import {
  compareStudioDrafts,
  createNextDraftRevision,
  createPortrayalDraft,
  exportStudioWorkspace,
  importStudioWorkspace,
  initialStudioDraft,
  prepareCandidateReleaseBundle,
  previewStudioDraft,
  validateStudioDraft,
} from './domain/authoring';
import type {
  ApprovalStatus,
  BranchDraft,
  CharacterDraft,
  CueDraft,
  PortrayalDraft,
  CueKind,
  RoleId,
  StudioDraft,
  StudioValidation,
} from './domain/authoring';

import {
  compositionToDraft,
  cueIsReferenced,
  importedWorkspaceAsDraft,
  nextCharacterIdentity,
  nextCueIdentity,
  renameCue,
  reviseCharacter,
  reviseComposition,
  reviseCue,
  revisePortrayal,
  roleIsReferenced,
} from './domain/editor-operations';
import { inspectAuthoringPath } from './domain/engine-bridge';
import type { StudioPathInspectionResult } from './domain/engine-bridge';

type Preview = Awaited<ReturnType<typeof previewStudioDraft>>;
type PreviewMode = 'manuscript' | 'screenplay' | 'performance';
interface PreviewReceipt {
  readonly draft: StudioDraft;
  readonly branchSelection: string;
  readonly mode: PreviewMode;
  readonly result: Preview;
}
interface PreviewRequest {
  readonly draft: StudioDraft;
  readonly branchSelection: string;
}
interface ReleaseReceipt {
  readonly draft: StudioDraft;
  readonly source: string | null;
  readonly message: string;
}
interface WarningReview {
  readonly draft: StudioDraft;
  readonly branchSelection: string;
  readonly warnings: readonly string[];
}
interface PathInspectionReceipt {
  readonly draft: StudioDraft;
  readonly branchSelection: string;
  readonly result: StudioPathInspectionResult;
}
interface AuthoredDecision {
  readonly cueId: string;
  readonly optionId: string;
}
type CharacterListField =
  | 'values'
  | 'priorities'
  | 'wants'
  | 'fears'
  | 'obligations'
  | 'loyalties'
  | 'speechDirectives'
  | 'constraints'
  | 'knowledgeRefs'
  | 'relationshipRefs';

function cloneDraft(draft: StudioDraft): StudioDraft {
  return structuredClone(draft);
}

function characterLabel(index: number): string {
  if (index === 0) return 'Character A';
  if (index === 1) return 'Character B';
  return `Character ${index + 1}`;
}

function isSpoken(kind: CueKind): boolean {
  return kind === 'dialogue' || kind === 'narration';
}

function listText(values: readonly string[]): string {
  return values.join('\n');
}

function parseList(value: string): string[] {
  return value
    .split(/\r?\n/)
    .map((item) => item.trim())
    .filter(Boolean);
}

interface CharacterListEditorProps {
  readonly label: string;
  readonly values: readonly string[];
  readonly onCommit: (values: string[]) => void;
}

function CharacterListEditor({ label, values, onCommit }: CharacterListEditorProps) {
  const [text, setText] = useState(() => listText(values));

  useEffect(() => {
    setText(listText(values));
  }, [values]);

  return (
    <textarea
      aria-label={label}
      rows={3}
      value={text}
      onChange={(event) => setText(event.target.value)}
      onBlur={() => {
        const parsed = parseList(text);
        if (parsed.length !== values.length || parsed.some((entry, index) => entry !== values[index])) {
          onCommit(parsed);
        }
      }}
    />
  );
}

export default function App() {
  const [draft, setDraft] = useState<StudioDraft>(() => cloneDraft(initialStudioDraft));
  const [baseline, setBaseline] = useState<StudioDraft>(() => cloneDraft(initialStudioDraft));
  const [validationReceipt, setValidationReceipt] = useState<{
    readonly draft: StudioDraft;
    readonly result: StudioValidation | null;
    readonly pending: boolean;
  } | null>(null);
  const [previewReceipt, setPreviewReceipt] = useState<PreviewReceipt | null>(null);
  const [previewRequest, setPreviewRequest] = useState<PreviewRequest | null>(null);
  const [warningReview, setWarningReview] = useState<WarningReview | null>(null);
  const previewRequestId = useRef(0);
  const releaseRequestId = useRef(0);
  const importRequestId = useRef(0);
  const activeImportId = useRef<number | null>(null);
  const [nextCueNumber, setNextCueNumber] = useState(3);
  const [nextCharacterNumber, setNextCharacterNumber] = useState(3);
  const [pathDecisions, setPathDecisions] = useState<readonly AuthoredDecision[]>([]);
  const [pathReceipt, setPathReceipt] = useState<PathInspectionReceipt | null>(null);
  const [workspaceText, setWorkspaceText] = useState('');
  const [workspaceMessage, setWorkspaceMessage] = useState<string | null>(null);
  const [releaseReceipt, setReleaseReceipt] = useState<ReleaseReceipt | null>(null);

  // The Engine intentionally bounds structural diffs. A very large authored
  // change must not crash the editor or prevent explicit workspace export.
  const comparison = useMemo(() => {
    try {
      return { changes: compareStudioDrafts(baseline, draft), exceeded: false };
    } catch (error) {
      if (error && typeof error === 'object' && 'code' in error &&
          (error as { code: unknown }).code === 'DIFF_LIMIT') {
        return { changes: [], exceeded: true };
      }
      throw error;
    }
  }, [baseline, draft]);
  const changes = comparison.changes;
  const fullyApproved =
    draft.composition.status === 'approved' &&
    draft.characters.length > 0 &&
    draft.characters.every((character) =>
      character.status === 'approved' &&
      (character.castKind === 'character' || character.portrayal?.status === 'approved'),
    );
  const hasBranch = draft.cues.some((cue) => cue.branch !== null);
  // An authored path is a visit-ordered sequence, not a cueId-to-option map:
  // the same authored branch may be visited more than once by a legitimate jump.
  const branchSelection = JSON.stringify(pathDecisions);
  const pathInspection = pathReceipt?.draft === draft &&
    pathReceipt.branchSelection === branchSelection ? pathReceipt.result : null;
  const reachedDecisions = pathInspection?.ok ? pathInspection.path.reached : [];
  const pathReady = !hasBranch || (pathInspection?.ok === true && pathInspection.path.complete);
  // Receipts are bound to the exact in-memory source object and chosen path.
  // A late async response cannot make a revised draft look validated/exportable.
  const validation = validationReceipt?.draft === draft ? validationReceipt.result : null;
  const validating = validationReceipt?.draft === draft ? validationReceipt.pending : true;
  const readyForPreview = fullyApproved && validation?.ok === true;
  const preview = previewReceipt?.draft === draft &&
    previewReceipt.branchSelection === branchSelection ? previewReceipt.result : null;
  const previewMode = previewReceipt?.mode ?? 'manuscript';
  const previewing = previewRequest?.draft === draft &&
    previewRequest.branchSelection === branchSelection;
  const releaseBundle = releaseReceipt?.draft === draft ? releaseReceipt.source : null;
  const releaseMessage = releaseReceipt?.draft === draft ? releaseReceipt.message : null;
  const acknowledgedWarnings = warningReview?.draft === draft &&
    warningReview.branchSelection === branchSelection ? warningReview.warnings : [];
  const previewWarnings = preview && !preview.ok ? preview.warnings ?? [] : [];
  const warningsAcknowledged = previewWarnings.length > 0 &&
    previewWarnings.length === acknowledgedWarnings.length &&
    previewWarnings.every((warning) => acknowledgedWarnings.includes(warning));

  useEffect(() => {
    let current = true;
    setValidationReceipt({ draft, result: null, pending: true });
    previewRequestId.current += 1;
    releaseRequestId.current += 1;
    setPreviewReceipt(null);
    setPreviewRequest(null);
    setReleaseReceipt(null);
    setWarningReview(null);
    void validateStudioDraft(draft).then((result) => {
      if (current) setValidationReceipt({ draft, result, pending: false });
    }).catch(() => {
      if (current) setValidationReceipt({ draft, result: null, pending: false });
    });
    return () => {
      current = false;
    };
  }, [draft]);

  // Only Engine inspection decides which branch occurrence is reachable next.
  // A stale inspection cannot resurrect an obsolete path after source/choice edits.
  useEffect(() => {
    if (!hasBranch || !validation?.ok || validation.compositionSource === null) {
      setPathReceipt(null);
      return;
    }
    let live = true;
    const currentDraft = draft;
    const currentSelection = branchSelection;
    setPathReceipt(null);
    void inspectAuthoringPath(validation.compositionSource, pathDecisions).then((result) => {
      if (live) setPathReceipt({ draft: currentDraft, branchSelection: currentSelection, result });
    }).catch(() => {
      if (live) setPathReceipt({
        draft: currentDraft, branchSelection: currentSelection,
        result: { ok: false, code: 'PATH_INSPECTION_FAILED' },
      });
    });
    return () => { live = false; };
  }, [draft, validation, hasBranch, branchSelection, pathDecisions]);

  // An older asynchronously validated import must never replace newer edits.
  function editDraft(change: Parameters<typeof setDraft>[0]): void {
    importRequestId.current += 1;
    if (activeImportId.current !== null) {
      activeImportId.current = null;
      setWorkspaceMessage('Import cancelled because authoring changed during validation.');
    }
    setDraft(change);
    setPathDecisions([]);
    setPathReceipt(null);
  }

  function updateComposition(patch: Partial<StudioDraft['composition']>): void {
    editDraft((current) => reviseComposition(current, patch));
  }

  function updateCharacter(index: number, patch: Partial<CharacterDraft>): void {
    editDraft((current) => reviseCharacter(current, index, patch));
  }

  function updateCharacterList(index: number, field: CharacterListField, entries: string[]): void {
    editDraft((current) => reviseCharacter(
      current, index, { [field]: entries } as Partial<CharacterDraft>,
    ));
  }

  function setCastKind(index: number, castKind: CharacterDraft['castKind']): void {
    editDraft((current) => compositionToDraft({
      ...current,
      characters: current.characters.map((character, characterIndex) => {
        if (characterIndex !== index) return character;
        if (castKind === 'character') return { ...character, castKind };
        return {
          ...character,
          castKind,
          portrayal: character.portrayal ?? createPortrayalDraft(character),
        };
      }),
    }));
  }

  function updatePortrayal(index: number, patch: Partial<PortrayalDraft>): void {
    editDraft((current) => revisePortrayal(current, index, patch));
  }

  function addDeparture(index: number): void {
    const character = draft.characters[index];
    if (!character?.portrayal) return;
    updatePortrayal(index, {
      departures: [
        ...character.portrayal.departures,
        { field: 'behavior', rationale: 'Explain the deliberate adaptation.' },
      ],
    });
  }

  function updateDeparture(
    characterIndex: number,
    departureIndex: number,
    patch: Partial<PortrayalDraft['departures'][number]>,
  ): void {
    const portrayal = draft.characters[characterIndex]?.portrayal;
    if (!portrayal) return;
    updatePortrayal(characterIndex, {
      departures: portrayal.departures.map((departure, index) =>
        index === departureIndex ? { ...departure, ...patch } : departure,
      ),
    });
  }

  function removeDeparture(characterIndex: number, departureIndex: number): void {
    const portrayal = draft.characters[characterIndex]?.portrayal;
    if (!portrayal) return;
    updatePortrayal(characterIndex, {
      departures: portrayal.departures.filter((_, index) => index !== departureIndex),
    });
  }

  function updateRoleId(index: number, nextRoleId: RoleId): void {
    editDraft((current) => {
      const previousRoleId = current.characters[index]?.roleId;
      if (!previousRoleId) return current;
      return compositionToDraft({
        ...current,
        characters: current.characters.map((character, characterIndex) =>
          characterIndex === index ? { ...character, roleId: nextRoleId } : character,
        ),
        cues: current.cues.map((cue) => ({
          ...cue,
          speakerRole: cue.speakerRole === previousRoleId ? nextRoleId : cue.speakerRole,
          recipientRoles: cue.recipientRoles.map((roleId) =>
            roleId === previousRoleId ? nextRoleId : roleId,
          ),
        })),
      });
    });
  }

  function addCharacter(): void {
    if (draft.characters.length >= 32) return;
    const selected = nextCharacterIdentity(draft, nextCharacterNumber);
    setNextCharacterNumber(selected.nextOrdinal);
    editDraft((current) => compositionToDraft({
      ...current, characters: [...current.characters, selected.character],
    }));
  }

  function removeCharacter(index: number): void {
    const character = draft.characters[index];
    if (!character || draft.characters.length <= 1 || roleIsReferenced(draft, character.roleId)) return;
    editDraft((current) => compositionToDraft({
      ...current,
      characters: current.characters.filter((_, characterIndex) => characterIndex !== index),
    }));
  }

  function updateCue(index: number, patch: Partial<CueDraft>): void {
    editDraft((current) => reviseCue(current, index, patch));
  }

  function updateCueId(index: number, nextId: string): void {
    const previousId = draft.cues[index]?.id;
    if (previousId === undefined || previousId === nextId) return;
    editDraft((current) => renameCue(current, index, nextId));
  }

  function addCue(kind: CueKind): void {
    const speakerRole = draft.characters[0]?.roleId ?? 'role-1';
    const selected = nextCueIdentity(draft, nextCueNumber);
    const cue: CueDraft = {
      id: selected.id,
      kind,
      speakerRole,
      recipientRoles: [],
      text: kind === 'heading' ? 'New heading' : kind === 'prose' ? 'New prose.' : 'New line.',
      direction: '',
      branch: null,
    };
    setNextCueNumber(selected.nextOrdinal);
    editDraft((current) => compositionToDraft({ ...current, cues: [...current.cues, cue] }));
  }

  function removeCue(index: number): void {
    if (draft.cues.length <= 1 || cueIsReferenced(draft, index)) return;
    editDraft((current) => compositionToDraft({
      ...current,
      cues: current.cues.filter((_, cueIndex) => cueIndex !== index),
    }));
  }

  function addBranch(index: number): void {
    const cue = draft.cues[index];
    if (!cue) return;
    const nextTarget = draft.cues[index + 1]?.id ?? null;
    const branch: BranchDraft = {
      prompt: 'Choose what happens next',
      options: [
        { id: `${cue.id}-continue`, label: 'Continue', target: nextTarget },
        { id: `${cue.id}-end`, label: 'End here', target: null },
      ],
    };
    updateCue(index, { branch });
  }

  function removeBranch(index: number): void {
    updateCue(index, { branch: null });
  }

  function updateBranch(index: number, branch: BranchDraft): void {
    updateCue(index, { branch });
  }

  function toggleRecipient(cueIndex: number, roleId: RoleId, checked: boolean): void {
    const cue = draft.cues[cueIndex];
    if (!cue) return;
    const recipientRoles = checked
      ? [...new Set([...cue.recipientRoles, roleId])]
      : cue.recipientRoles.filter((recipient) => recipient !== roleId);
    updateCue(cueIndex, { recipientRoles });
  }

  function prepareWorkspaceExport(): void {
    importRequestId.current += 1;
    activeImportId.current = null;
    setWorkspaceText(exportStudioWorkspace(draft));
    setWorkspaceMessage('Workspace JSON prepared. Copy or save it wherever you choose.');
  }

  async function importWorkspace(): Promise<void> {
    const requestId = ++importRequestId.current;
    activeImportId.current = requestId;
    const submittedText = workspaceText;
    setWorkspaceMessage('Validating workspace…');
    try {
      const result = await importStudioWorkspace(submittedText);
      // Edits, pasted JSON changes, exports, and subsequent imports all revoke
      // this request. It must never overwrite a more recent authoring decision.
      if (requestId !== importRequestId.current || activeImportId.current !== requestId) return;
      activeImportId.current = null;
      if (!result.ok) {
        setWorkspaceMessage(`Import stopped safely: ${result.code}`);
        return;
      }
      const imported = cloneDraft(result.draft);
      const next = importedWorkspaceAsDraft(imported);
      setDraft(next);
      setBaseline(imported);
      setPathDecisions([]);
    setPathReceipt(null);
      setPreviewReceipt(null);
      setNextCueNumber(next.cues.length + 1);
      setNextCharacterNumber(next.characters.length + 1);
      setWorkspaceMessage(
        result.migratedFrom
          ? `Workspace migrated from ${result.migratedFrom} and revalidated; approvals were reset to Draft for review.`
          : 'Workspace imported and revalidated; approvals were reset to Draft for review.',
      );
    } catch {
      if (requestId === importRequestId.current && activeImportId.current === requestId) {
        activeImportId.current = null;
        setWorkspaceMessage('Import stopped safely: workspace validation failed.');
      }
    }
  }

  function startNextRevision(): void {
    const next = createNextDraftRevision(draft);
    setBaseline(cloneDraft(draft));
    editDraft(next);
    setPathDecisions([]);
    setPathReceipt(null);
    setPreviewReceipt(null);
    setWorkspaceMessage('Created the next draft revision; approval was intentionally reset.');
  }

  async function prepareReleases(): Promise<void> {
    const source = draft;
    const requestId = ++releaseRequestId.current;
    setReleaseReceipt({ draft: source, source: null, message: 'Preparing candidate releases…' });
    try {
      const result = await prepareCandidateReleaseBundle(source);
      if (requestId !== releaseRequestId.current) return;
      setReleaseReceipt({
        draft: source,
        source: result.ok ? result.source : null,
        message: result.ok
          ? `Prepared ${result.count} Engine-validated candidate release${result.count === 1 ? '' : 's'}. Nothing was approved or published.`
          : `Candidate release preparation stopped: ${result.code}`,
      });
    } catch {
      if (requestId === releaseRequestId.current) {
        setReleaseReceipt({ draft: source, source: null, message: 'Candidate release preparation failed.' });
      }
    }
  }

  async function createPreview(mode: PreviewMode): Promise<void> {
    if (hasBranch && !pathReady) return;
    const source = draft;
    const selection = branchSelection;
    const requestId = ++previewRequestId.current;
    const decisions = [...pathDecisions];
    setPreviewReceipt(null);
    setPreviewRequest({ draft: source, branchSelection: selection });
    try {
      const result = await previewStudioDraft(source, decisions, acknowledgedWarnings);
      if (requestId === previewRequestId.current) {
        setPreviewReceipt({ draft: source, branchSelection: selection, mode, result });
      }
    } catch {
      if (requestId === previewRequestId.current) {
        setPreviewReceipt({
          draft: source,
          branchSelection: selection,
          mode,
          result: { ok: false, code: 'PREVIEW_REQUEST_FAILED' },
        });
      }
    } finally {
      if (requestId === previewRequestId.current) setPreviewRequest(null);
    }
  }

  const compositionCode =
    validation?.compositionResult && !validation.compositionResult.ok
      ? validation.compositionResult.code
      : null;

  return (
    <main className="studio-shell" aria-label="YAYAY Studio">
      <header className="studio-header">
        <div>
          <p className="eyebrow">YAYAY</p>
          <h1>Character & narrative studio</h1>
          <p className="lede">Author once. Adapt deliberately.</p>
        </div>
        <div
          className="engine-pill"
          data-state={validating ? 'checking' : validation?.ok ? 'ready' : 'error'}
          aria-live="polite"
        >
          {validating
            ? 'Checking engine…'
            : validation?.ok
              ? 'Engine validation ready'
              : 'Engine validation needs attention'}
        </div>
      </header>

      <section className="workspace-tools" aria-labelledby="workspace-heading">
        <div className="section-heading">
          <div>
            <p className="section-kicker">Portable session</p>
            <h2 id="workspace-heading">Workspace</h2>
          </div>
          <div className="button-row">
            <button type="button" onClick={prepareWorkspaceExport}>Export workspace JSON</button>
            <button type="button" onClick={() => void importWorkspace()} disabled={!workspaceText.trim()}>
              Import pasted JSON
            </button>
            <button type="button" onClick={startNextRevision}>Start next revision</button>
          </div>
        </div>
        <p className="muted">
          No autosave or database: this JSON is an explicit portable authoring session, not an approval receipt.
        </p>
        <textarea
          className="workspace-json"
          aria-label="Workspace JSON"
          rows={8}
          value={workspaceText}
          onChange={(event) => {
            importRequestId.current += 1;
            activeImportId.current = null;
            setWorkspaceText(event.target.value);
            setWorkspaceMessage(null);
          }}
          placeholder="Export the current workspace or paste a YAYAY Studio workspace JSON here."
        />
        {workspaceMessage ? <p className="workspace-message" aria-live="polite">{workspaceMessage}</p> : null}
      </section>

      <section className="editor-section" aria-labelledby="composition-heading">
        <div className="section-heading">
          <div>
            <p className="section-kicker">Work</p>
            <h2 id="composition-heading">Composition</h2>
          </div>
          <label className="status-control">
            Status
            <select
              aria-label="Composition status"
              value={draft.composition.status}
              onChange={(event) =>
                updateComposition({ status: event.target.value as ApprovalStatus })
              }
            >
              <option value="draft">Draft</option>
              <option value="approved">Approved</option>
            </select>
          </label>
        </div>

        <div className="field-grid">
          <label>
            Title
            <input value={draft.composition.title} onChange={(event) => updateComposition({ title: event.target.value })} />
          </label>
          <label>
            ID
            <input value={draft.composition.id} onChange={(event) => updateComposition({ id: event.target.value })} />
          </label>
          <label>
            Revision
            <input value={draft.composition.revision} onChange={(event) => updateComposition({ revision: event.target.value })} />
          </label>
        </div>
        {compositionCode ? <p className="validation-error">Composition: {compositionCode}</p> : null}
      </section>

      <section className="editor-section" aria-labelledby="characters-heading">
        <div className="section-heading">
          <div>
            <p className="section-kicker">Cast</p>
            <h2 id="characters-heading">Characters</h2>
          </div>
          <button type="button" onClick={addCharacter} disabled={draft.characters.length >= 32}>
            + Add character
          </button>
        </div>

        <div className="character-grid">
          {draft.characters.map((character, index) => {
            const result = validation?.characterResults[index];
            const portrayalResult = validation?.portrayalResults[index];
            return (
              <article className="editor-card" key={`cast-slot-${index}`}>
                <div className="section-heading compact">
                  <div>
                    <p className="section-kicker">Cast role</p>
                    <h3>{characterLabel(index)}</h3>
                  </div>
                  <div className="button-row">
                    <label className="status-control">
                      Base status
                      <select
                        aria-label={`${characterLabel(index)} status`}
                        value={character.status}
                        onChange={(event) =>
                          updateCharacter(index, { status: event.target.value as ApprovalStatus })
                        }
                      >
                        <option value="draft">Draft</option>
                        <option value="approved">Approved</option>
                      </select>
                    </label>
                    <label className="status-control">
                      Cast as
                      <select
                        aria-label={`${characterLabel(index)} cast kind`}
                        value={character.castKind}
                        onChange={(event) =>
                          setCastKind(index, event.target.value as CharacterDraft['castKind'])
                        }
                      >
                        <option value="character">Base character</option>
                        <option value="portrayal">Portrayal</option>
                      </select>
                    </label>
                    <button
                      type="button"
                      className="danger-button"
                      disabled={draft.characters.length <= 1 || roleIsReferenced(draft, character.roleId)}
                      title={roleIsReferenced(draft, character.roleId)
                        ? 'Reassign the authored lines and recipients before removing this role.'
                        : undefined}
                      onClick={() => removeCharacter(index)}
                    >
                      Remove
                    </button>
                  </div>
                </div>

                <div className="field-grid two">
                  <label>
                    Name
                    <input aria-label={`${characterLabel(index)} name`} value={character.name} onChange={(event) => updateCharacter(index, { name: event.target.value })} />
                  </label>
                  <label>
                    Role ID
                    <input aria-label={`${characterLabel(index)} role ID`} value={character.roleId} onChange={(event) => updateRoleId(index, event.target.value)} />
                  </label>
                  <label>
                    Character ID
                    <input aria-label={`${characterLabel(index)} ID`} value={character.id} onChange={(event) => updateCharacter(index, { id: event.target.value })} />
                  </label>
                  <label>
                    Revision
                    <input aria-label={`${characterLabel(index)} revision`} value={character.revision} onChange={(event) => updateCharacter(index, { revision: event.target.value })} />
                  </label>
                  <label>
                    Speech style
                    <input aria-label={`${characterLabel(index)} speech style`} value={character.speechStyle} onChange={(event) => updateCharacter(index, { speechStyle: event.target.value })} />
                  </label>
                </div>
                <label>
                  Summary
                  <textarea aria-label={`${characterLabel(index)} summary`} rows={2} value={character.summary} onChange={(event) => updateCharacter(index, { summary: event.target.value })} />
                </label>
                <label>
                  Background
                  <textarea aria-label={`${characterLabel(index)} background`} rows={3} value={character.background} onChange={(event) => updateCharacter(index, { background: event.target.value })} />
                </label>
                <details className="character-details">
                  <summary>Motivation & voice</summary>
                  <p className="muted">One item per line. These values are stored in the real YAYAY character contract.</p>
                  <div className="character-list-grid">
                    {([
                      ['Values', 'values'],
                      ['Priorities', 'priorities'],
                      ['Wants', 'wants'],
                      ['Fears', 'fears'],
                      ['Obligations', 'obligations'],
                      ['Loyalties', 'loyalties'],
                      ['Speech directives', 'speechDirectives'],
                      ['Constraints', 'constraints'],
                      ['Knowledge refs', 'knowledgeRefs'],
                      ['Relationship refs', 'relationshipRefs'],
                    ] as const).map(([label, field]) => (
                      <label key={field}>
                        {label}
                        <CharacterListEditor
                          label={`${characterLabel(index)} ${label.toLowerCase()}`}
                          values={character[field]}
                          onCommit={(entries) => updateCharacterList(index, field, entries)}
                        />
                      </label>
                    ))}
                  </div>
                </details>

                {character.portrayal ? (
                  <details className="portrayal-details" open={character.castKind === 'portrayal'}>
                    <summary>Portrayal / adaptation</summary>
                    <p className="muted">
                      Separate adaptation revision sourced from the base character; departures must be explicit.
                    </p>
                    <div className="field-grid two">
                      <label>
                        Portrayal name
                        <input
                          aria-label={`${characterLabel(index)} portrayal name`}
                          value={character.portrayal.name}
                          onChange={(event) => updatePortrayal(index, { name: event.target.value })}
                        />
                      </label>
                      <label>
                        Portrayal ID
                        <input
                          aria-label={`${characterLabel(index)} portrayal ID`}
                          value={character.portrayal.id}
                          onChange={(event) => updatePortrayal(index, { id: event.target.value })}
                        />
                      </label>
                      <label>
                        Portrayal revision
                        <input
                          aria-label={`${characterLabel(index)} portrayal revision`}
                          value={character.portrayal.revision}
                          onChange={(event) => updatePortrayal(index, { revision: event.target.value })}
                        />
                      </label>
                      <label>
                        Portrayal status
                        <select
                          aria-label={`${characterLabel(index)} portrayal status`}
                          value={character.portrayal.status}
                          onChange={(event) =>
                            updatePortrayal(index, { status: event.target.value as ApprovalStatus })
                          }
                        >
                          <option value="draft">Draft</option>
                          <option value="approved">Approved</option>
                        </select>
                      </label>
                      <label>
                        Portrayal speech style
                        <input
                          aria-label={`${characterLabel(index)} portrayal speech style`}
                          value={character.portrayal.speechStyle}
                          onChange={(event) => updatePortrayal(index, { speechStyle: event.target.value })}
                        />
                      </label>
                    </div>
                    <label>
                      Portrayal summary
                      <textarea
                        aria-label={`${characterLabel(index)} portrayal summary`}
                        rows={2}
                        value={character.portrayal.summary}
                        onChange={(event) => updatePortrayal(index, { summary: event.target.value })}
                      />
                    </label>
                    <label>
                      Portrayal background
                      <textarea
                        aria-label={`${characterLabel(index)} portrayal background`}
                        rows={3}
                        value={character.portrayal.background}
                        onChange={(event) => updatePortrayal(index, { background: event.target.value })}
                      />
                    </label>

                    <div className="section-heading compact portrayal-departure-heading">
                      <div>
                        <p className="section-kicker">Departures</p>
                        <h4>Reviewed adaptation differences</h4>
                      </div>
                      <button type="button" onClick={() => addDeparture(index)}>+ Add departure</button>
                    </div>
                    {character.portrayal.departures.map((departure, departureIndex) => (
                      <div className="departure-row" key={departureIndex}>
                        <label>
                          Field
                          <input
                            aria-label={`${characterLabel(index)} departure ${departureIndex + 1} field`}
                            value={departure.field}
                            onChange={(event) =>
                              updateDeparture(index, departureIndex, { field: event.target.value })
                            }
                          />
                        </label>
                        <label>
                          Rationale
                          <textarea
                            aria-label={`${characterLabel(index)} departure ${departureIndex + 1} rationale`}
                            rows={2}
                            value={departure.rationale}
                            onChange={(event) =>
                              updateDeparture(index, departureIndex, { rationale: event.target.value })
                            }
                          />
                        </label>
                        <button
                          type="button"
                          className="danger-button"
                          onClick={() => removeDeparture(index, departureIndex)}
                        >
                          Remove departure
                        </button>
                      </div>
                    ))}
                  </details>
                ) : character.castKind === 'portrayal' ? (
                  <p className="validation-error">Portrayal source is required.</p>
                ) : null}

                {result && !result.ok ? (
                  <p className="validation-error">Base character: {result.code}</p>
                ) : result?.ok ? (
                  <p className="validation-ok">Base valid · {result.digest.slice(0, 10)}…</p>
                ) : null}
                {portrayalResult && !portrayalResult.ok ? (
                  <p className="validation-error">Portrayal: {portrayalResult.code}</p>
                ) : portrayalResult?.ok ? (
                  <p className="validation-ok">Portrayal valid · {portrayalResult.digest.slice(0, 10)}…</p>
                ) : null}
              </article>
            );
          })}
        </div>
      </section>

      <section className="editor-section" aria-labelledby="cues-heading">
        <div className="section-heading">
          <div>
            <p className="section-kicker">Sequence</p>
            <h2 id="cues-heading">Cues</h2>
          </div>
          <div className="button-row" aria-label="Add cue">
            <button type="button" onClick={() => addCue('dialogue')}>+ Dialogue</button>
            <button type="button" onClick={() => addCue('narration')}>+ Narration</button>
            <button type="button" onClick={() => addCue('prose')}>+ Prose</button>
            <button type="button" onClick={() => addCue('heading')}>+ Heading</button>
          </div>
        </div>

        <div className="cue-list">
          {draft.cues.map((cue, index) => (
            <article className="cue-card" key={`cue-slot-${index}`}>
              <div className="cue-topline">
                <label>
                  Kind
                  <select aria-label={`Cue ${index + 1} kind`} value={cue.kind} onChange={(event) => updateCue(index, { kind: event.target.value as CueKind })}>
                    <option value="dialogue">Dialogue</option>
                    <option value="narration">Narration</option>
                    <option value="prose">Prose</option>
                    <option value="heading">Heading</option>
                  </select>
                </label>
                <label>
                  ID
                  <input aria-label={`Cue ${index + 1} ID`} value={cue.id} onChange={(event) => updateCueId(index, event.target.value)} />
                </label>
                {isSpoken(cue.kind) ? (
                  <label>
                    Speaker
                    <select aria-label={`Cue ${index + 1} speaker`} value={cue.speakerRole} onChange={(event) => updateCue(index, { speakerRole: event.target.value })}>
                      {draft.characters.map((character) => (
                        <option key={character.roleId} value={character.roleId}>{character.name}</option>
                      ))}
                    </select>
                  </label>
                ) : null}
                <button className="danger-button" type="button" disabled={draft.cues.length <= 1 || cueIsReferenced(draft, index)}
                  title={cueIsReferenced(draft, index)
                    ? 'Retarget the authored branch before removing this cue.'
                    : undefined}
                  onClick={() => removeCue(index)}>Remove</button>
              </div>

              <label>
                Text
                <textarea aria-label={`Cue ${index + 1} text`} rows={3} value={cue.text} onChange={(event) => updateCue(index, { text: event.target.value })} />
              </label>

              {isSpoken(cue.kind) ? (
                <div className="cue-spoken-meta">
                  <label>
                    Stage direction
                    <input aria-label={`Cue ${index + 1} direction`} value={cue.direction} onChange={(event) => updateCue(index, { direction: event.target.value })} placeholder="Optional" />
                  </label>
                  <fieldset className="recipient-fieldset">
                    <legend>Recipients</legend>
                    <div className="recipient-list">
                      {draft.characters.map((character) => (
                        <label className="recipient-option" key={character.roleId}>
                          <input
                            type="checkbox"
                            aria-label={`Cue ${index + 1} recipient ${character.name}`}
                            checked={cue.recipientRoles.includes(character.roleId)}
                            onChange={(event) => toggleRecipient(index, character.roleId, event.target.checked)}
                          />
                          <span>{character.name}</span>
                        </label>
                      ))}
                    </div>
                  </fieldset>
                </div>
              ) : null}

              {cue.branch ? (
                <div className="branch-editor" aria-label={`Cue ${index + 1} branch`}>
                  <div className="section-heading compact">
                    <div>
                      <p className="section-kicker">Authored branch</p>
                      <h3>Choose a path</h3>
                    </div>
                    <button type="button" className="danger-button" onClick={() => removeBranch(index)}>Remove branch</button>
                  </div>
                  <label>
                    Prompt
                    <input
                      aria-label={`Cue ${index + 1} branch prompt`}
                      value={cue.branch.prompt}
                      onChange={(event) => updateBranch(index, { ...cue.branch!, prompt: event.target.value })}
                    />
                  </label>
                  {cue.branch.options.map((option, optionIndex) => (
                    <div className="branch-option" key={option.id}>
                      <label>
                        Option {optionIndex + 1} label
                        <input
                          aria-label={`Cue ${index + 1} option ${optionIndex + 1} label`}
                          value={option.label}
                          onChange={(event) => {
                            const options = [...cue.branch!.options] as [typeof option, typeof option];
                            options[optionIndex] = { ...options[optionIndex], label: event.target.value };
                            updateBranch(index, { ...cue.branch!, options });
                          }}
                        />
                      </label>
                      <label>
                        Target
                        <select
                          aria-label={`Cue ${index + 1} option ${optionIndex + 1} target`}
                          value={option.target ?? ''}
                          onChange={(event) => {
                            const options = [...cue.branch!.options] as [typeof option, typeof option];
                            options[optionIndex] = { ...options[optionIndex], target: event.target.value || null };
                            updateBranch(index, { ...cue.branch!, options });
                          }}
                        >
                          <option value="">End</option>
                          {draft.cues.filter((target) => target.id !== cue.id).map((target) => (
                            <option key={target.id} value={target.id}>{target.id}</option>
                          ))}
                        </select>
                      </label>
                    </div>
                  ))}
                </div>
              ) : (
                <button type="button" className="branch-button" onClick={() => addBranch(index)}>
                  + Add authored branch
                </button>
              )}
            </article>
          ))}
        </div>
      </section>

      <section className="review-grid" aria-label="Review and export">
        <article className="editor-card">
          <div className="section-heading compact">
            <div>
              <p className="section-kicker">Revision</p>
              <h2>Changes</h2>
            </div>
            <button type="button" onClick={() => setBaseline(cloneDraft(draft))}>Set baseline</button>
          </div>
          {comparison.exceeded ? (
            <p className="validation-error" role="status">
              Revision comparison exceeded the Engine limit. Your draft is preserved;
              use a smaller review baseline or compare revisions separately.
            </p>
          ) : (
            <>
              <p className="metric">{changes.length} changed field{changes.length === 1 ? '' : 's'}</p>
              <ol className="change-list">
                {changes.slice(0, 12).map((change) => <li key={change.path}>{change.path}</li>)}
              </ol>
              {changes.length > 12 ? <p>+ {changes.length - 12} more</p> : null}
            </>
          )}
        </article>

        <article className="editor-card">
          <p className="section-kicker">Engine</p>
          <h2>Validation</h2>
          <p className={validation?.ok ? 'validation-ok' : 'validation-error'}>
            {validating ? 'Checking…' : validation?.ok ? 'Character and composition source are valid.' : 'Fix the Engine validation errors before export.'}
          </p>
          <p>Preview requires every cast character and the composition to be explicitly marked Approved.</p>
          <p className={readyForPreview ? 'validation-ok' : 'muted'}>
            {readyForPreview
              ? 'Approved for preview.'
              : fullyApproved
                ? validating
                  ? 'Approved selections; checking Engine validation…'
                  : 'Approved selections; resolve Engine validation errors before preview.'
                : 'Still in draft workflow.'}
          </p>
          {hasBranch ? (
            <div className="path-review" aria-label="Authored preview path">
              <p>Review each reached authored decision. An early ending never demands a choice from an unreachable branch.</p>
              {pathInspection === null ? <p className="muted">Inspecting authored path…</p> : null}
              {pathInspection && !pathInspection.ok ? (
                <p className="validation-error">Authored path is invalid: {pathInspection.code}</p>
              ) : null}
              {reachedDecisions.map((step, index) => (
                <label className="path-step" key={`${step.visit}-${step.cueId}`}>
                  {index === 0 ? 'Preview branch option' : `Preview branch option ${index + 1}`}
                  <span className="muted">Cue {step.cueId}, visit {step.visit + 1}: {step.prompt}</span>
                  <select
                    aria-label={index === 0 ? 'Preview branch option' : `Preview branch option ${index + 1}`}
                    value={step.selectedOptionId ?? ''}
                    onChange={(event) => {
                      previewRequestId.current += 1;
                      setPreviewRequest(null);
                      setPreviewReceipt(null);
                      setWarningReview(null);
                      setPathDecisions([
                        ...pathDecisions.slice(0, index),
                        ...(event.target.value ? [{ cueId: step.cueId, optionId: event.target.value }] : []),
                      ]);
                    }}
                  >
                    <option value="">Choose an option</option>
                    {step.options.map((option) => (
                      <option key={option.id} value={option.id}>
                        {option.label}
                      </option>
                    ))}
                  </select>
                  {step.selectedOptionId ? (
                    <span className="muted">
                      Selected target: {step.options.find((option) => option.id === step.selectedOptionId)?.target ?? 'End'}
                    </span>
                  ) : null}
                </label>
              ))}
              {pathReady ? <p className="validation-ok">Selected authored path is complete.</p> : null}
            </div>
          ) : null}
        </article>

        <article className="editor-card export-card">
          <p className="section-kicker">Export</p>
          <h2>Preview</h2>
          <div className="button-row">
            {(['manuscript', 'screenplay', 'performance'] as const).map((mode) => (
              <button
                key={mode}
                type="button"
                disabled={previewing || !readyForPreview || !pathReady}
                onClick={() => void createPreview(mode)}
              >
                {mode[0].toUpperCase() + mode.slice(1)}
              </button>
            ))}
          </div>
          {previewing ? <p>Preparing Engine preview…</p> : null}
          {preview && !preview.ok ? <p className="validation-error">Preview stopped safely: {preview.code}</p> : null}
          {previewWarnings.length > 0 ? (
            <div aria-label="Composition compatibility warnings" className="compatibility-warnings">
              <p>The Engine reported optional capability or adaptation warnings. Review before previewing.</p>
              <ul>{previewWarnings.map((warning) => <li key={warning}>{warning}</li>)}</ul>
              <label className="warning-review-choice">
                <input
                  type="checkbox"
                  aria-label="Acknowledge composition warnings"
                  checked={warningsAcknowledged}
                  onChange={(event) => setWarningReview(event.target.checked
                    ? { draft, branchSelection, warnings: [...previewWarnings] }
                    : null)}
                />
                I reviewed these warnings for this exact draft and selected path.
              </label>
              <p>After acknowledging, select the preview format again.</p>
            </div>
          ) : null}
          {preview?.ok && previewMode !== 'performance' ? (
            <pre aria-label={`${previewMode} preview`}>{previewMode === 'manuscript' ? preview.manuscript : preview.screenplay}</pre>
          ) : null}
          {preview?.ok && previewMode === 'performance' ? (
            <div aria-label="performance preview">
              <p>readyForSynthesis: <strong>{String(preview.performance.readyForSynthesis)}</strong></p>
              <ol className="change-list">
                {preview.performance.segments.map((segment) => <li key={segment.segmentId}>{segment.speaker.name}: {segment.spokenText}</li>)}
              </ol>
            </div>
          ) : null}

          <div className="release-tools">
            <button
              type="button"
              disabled={!validation?.ok}
              onClick={() => void prepareReleases()}
            >
              Prepare candidate releases
            </button>
            {releaseMessage ? <p className="workspace-message" aria-live="polite">{releaseMessage}</p> : null}
            {releaseBundle ? (
              <textarea
                aria-label="Candidate release bundle"
                className="workspace-json"
                rows={10}
                readOnly
                value={releaseBundle}
              />
            ) : null}
          </div>
        </article>
      </section>

      <aside className="boundary-note" aria-label="Product boundary">
        <strong>Narrative first.</strong>
        <span>No game, renderer, asset generator, or speech engine is required to author here.</span>
      </aside>
    </main>
  );
}
