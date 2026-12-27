/** Original synthetic story. Action bindings are separate from character/story content. */
import { loadCharacter } from '../../dist/artifacts.js';
import { loadRelease } from '../../dist/releases.js';
import { loadStory, STORY_CORE_CAPABILITIES } from '../../dist/story-contracts.js';
import { bindGame } from '../../dist/adapters/game-host.js';

export async function makeGameInputs({ actorId = 'community-1', entityIds = ['survivor-2', 'survivor-5'], instanceId = 'clinic-story' } = {}) {
  const character = (id, name) => ({
    schema: 'yayay.character/0.1', id, revision: 'r1', status: 'approved', name,
    summary: 'PRIVATE_AUTHOR_NOTES: synthetic characterization, never player context.',
    behavior: { background: null, values: ['care'], priorities: [], wants: [], fears: [], obligations: [], loyalties: [],
      speech: { style: 'Plain and deliberate.', directives: [], examples: [] }, constraints: [], knowledgeRefs: [], relationshipRefs: [] },
    capabilities: { required: [], optional: [] },
  });
  const characters = [character('iona', 'Iona'), character('tavi', 'Tavi')];
  const artifacts = await Promise.all(characters.map(c => loadCharacter(JSON.stringify(c))));
  const event = (id, value) => ({ id, kind: 'decision', actorId: 'iona', targetId: 'tavi', key: 'clinic-path', value });
  const condition = id => ({ kind: 'event-recorded', roleId: null, factId: null, eventId: id });
  const choice = (id, label, targetBeatId, extra = {}) => ({ id, label, targetBeatId, requires: [], reveals: [], events: [], effects: [], ...extra });
  const beat = (id, speaker, text, choices, requires = []) => ({
    id, speaker, recipients: [speaker === 'iona' ? 'tavi' : 'iona'], intent: 'coordinate', text,
    direction: null, requires, choices,
  });
  const scene = (id, order, beats) => ({
    id, presentationOrder: order, chronologyOrder: order, participants: ['iona', 'tavi'], arcIds: ['relief'],
    requires: [], initialKnowledge: [], startBeatId: beats[0].id, beats,
  });
  const source = {
    schema: 'yayay.story-bundle/0.1', id: 'clinic-relief', revision: 'r1', status: 'approved',
    capabilities: { required: [...STORY_CORE_CAPABILITIES], optional: [] }, extensions: [],
    cast: artifacts.map(a => ({ roleId: a.data.id, kind: 'character', id: a.data.id, revision: a.data.revision, digest: a.digest })),
    facts: [{ id: 'relief-accepted', text: 'PRIVATE_FACT: the chosen relief approach was accepted.', provenance: { category: 'authored', reference: null } }],
    arcs: [{ id: 'relief', parentId: null, question: 'Can we bring the travelers to safety?', participants: ['iona', 'tavi'], plannedResolution: 'Help without fighting.' }],
    startSceneId: 'approach', scenes: [
      scene('approach', 0, [beat('offer', 'iona', 'We can offer medical aid or negotiate a safe passage.', [
        choice('care', 'Offer medical aid', null, { events: [event('care-accepted', 'care')], reveals: [{ factId: 'relief-accepted', to: ['tavi'] }] }),
        choice('talk', 'Negotiate safe passage', null, { events: [event('talk-accepted', 'talk')] }),
        choice('wait', 'Wait and prepare', null),
      ])]),
      scene('care-result', 1, [beat('relief', 'tavi', 'They accepted the medical aid. We can bring the travelers home.', [choice('finish-care', 'Finish', null)], [condition('care-accepted')])]),
      scene('talk-result', 2, [beat('relief', 'tavi', 'Safe passage is agreed. We can bring the travelers home.', [choice('finish-talk', 'Finish', null)], [condition('talk-accepted')])]),
    ],
    transitions: [
      { fromSceneId: 'approach', choiceId: 'care', toSceneId: 'care-result' },
      { fromSceneId: 'approach', choiceId: 'talk', toSceneId: 'talk-result' },
      { fromSceneId: 'approach', choiceId: 'wait', toSceneId: null },
      { fromSceneId: 'care-result', choiceId: 'finish-care', toSceneId: null },
      { fromSceneId: 'talk-result', choiceId: 'finish-talk', toSceneId: null },
    ],
  };
  const story = await loadStory(JSON.stringify(source));
  const releaseValue = { schema: 'yayay.release/0.1', kind: 'story', id: 'clinic-release', revision: 'r1', status: 'approved',
    content: { kind: 'story', id: story.data.id, revision: story.data.revision, digest: story.digest },
    contentDigest: story.digest, supersedes: null, capabilities: source.capabilities, label: 'Clinic relief', notes: 'PRIVATE_RELEASE_NOTES' };
  const release = await loadRelease(JSON.stringify(releaseValue));
  const binding = { schema: 'yayay.game-binding/0.1', id: 'open-gate-clinic', revision: 'r1', instanceId, hostId: 'open-gate', actorId,
    storyDigest: story.digest, releaseDigest: release.digest,
    roles: artifacts.map((a, i) => ({ roleId: a.data.id, entityId: entityIds[i] })),
    actions: [
      { sceneId: 'approach', beatId: 'offer', choiceId: 'care', actionId: 'clinic-care' },
      { sceneId: 'approach', beatId: 'offer', choiceId: 'talk', actionId: 'clinic-talk' },
    ],
    supportedCapabilities: [...STORY_CORE_CAPABILITIES], acknowledgedWarnings: [],
  };
  const definition = await bindGame(story, release, artifacts, JSON.stringify(binding));
  const actions = new Map([
    ['clinic-care', { type: 'mission', mission: 'clinic', choice: 'mercy' }],
    ['clinic-talk', { type: 'mission', mission: 'clinic', choice: 'talk' }],
  ]);
  return { definition, story, release, artifacts, actions, source, characters, releaseValue, binding };
}
export function gameRequest(view, choiceId, id = 'command-1') {
  return { id, instanceId: view.instanceId, sceneId: view.dialogue.sceneId, choiceId,
    expectedSequence: view.sequence, expectedHostRevision: view.hostRevision };
}
