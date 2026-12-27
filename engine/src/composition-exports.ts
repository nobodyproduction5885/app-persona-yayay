/** Thin, pure projections. No book-layout engine, speech backend, timing, or renderer. */
import { freeze, requireThat } from './validation.js';
import { assertSelectedComposition } from './composition-model.js';
import type { SelectedComposition } from './composition-model.js';

export function exportCompositionText(selected: SelectedComposition, format: 'manuscript' | 'screenplay') {
  assertSelectedComposition(selected);
  requireThat(format === 'manuscript' || format === 'screenplay', 'UNSUPPORTED_TEXT_FORMAT');
  const blocks = selected.data.cues.map(cue => {
    const lines: string[] = [];
    if (cue.speaker) {
      if (format === 'screenplay') {
        lines.push(cue.speaker.name.toUpperCase() + (cue.kind === 'narration' ? ' (V.O.)' : ''));
        if (cue.direction !== null) lines.push(`[Stage direction: ${cue.direction}]`);
        lines.push(...cue.text.split('\n').map(line => `    ${line}`));
      } else {
        if (cue.direction !== null) lines.push(`[Stage direction: ${cue.direction}]`);
        lines.push(cue.kind === 'dialogue' ? `${cue.speaker.name}: ${cue.text}` : cue.text);
      }
    } else lines.push(cue.text);
    return { occurrenceId: cue.occurrenceId, cueId: cue.cueId, kind: cue.kind, speakerRoleId: cue.speaker?.roleId ?? null,
      recipients: [...cue.recipients], text: lines.join('\n') };
  });
  return freeze({ schema: 'yayay.composition-text/0.1', status: 'candidate', format,
    source: selected.data.source, selectionDigest: selected.digest, cast: selected.data.cast,
    text: [selected.data.title, ...blocks.map(b => b.text)].join('\n\n') + '\n', blocks,
    warnings: [...selected.data.warnings],
    limitations: ['Speaker-labelled manuscript or plain screenplay text; not publication layout.',
      'Authored text is not rewritten; stage directions remain explicit annotations.'] });
}

/** The receiver must cast, adapt directions, synthesize and measure audio outside YAYAY. */
export function exportPerformanceDraft(selected: SelectedComposition) {
  assertSelectedComposition(selected);
  const segments = selected.data.cues.filter(cue => cue.speaker !== null).map(cue => ({
    segmentId: cue.occurrenceId, sourceCueId: cue.cueId, kind: cue.kind,
    speaker: cue.speaker!, recipients: [...cue.recipients], spokenText: cue.text,
    voiceProfileRef: null, language: null,
  }));
  return freeze({ schema: 'yayay.performance-draft/0.1', status: 'candidate', readyForSynthesis: false,
    source: selected.data.source, selectionDigest: selected.digest, cast: selected.data.cast, segments,
    notSpoken: selected.data.cues.filter(cue => cue.speaker === null).map(cue => ({
      occurrenceId: cue.occurrenceId, sourceCueId: cue.cueId, kind: cue.kind, text: cue.text,
    })),
    stageDirections: selected.data.cues.filter(cue => cue.direction !== null).map(cue => ({
      segmentId: cue.occurrenceId, text: cue.direction!, status: 'requires-consumer-adaptation',
    })),
    unresolved: segments.length ? ['external-voice-casting', 'language', 'performance-review'] : ['no-spoken-segments'],
    warnings: [...selected.data.warnings],
    limitations: ['No audio, measured duration, voice cloning, mixing, animation, or provider call is produced.'] });
}
