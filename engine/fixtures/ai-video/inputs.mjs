/** Original synthetic conformance data; no private records or real-person portrayals. */
import { loadCharacter } from '../../dist/artifacts.js';
import { loadRelease, sha256Canonical } from '../../dist/releases.js';
import { loadStory, STORY_CORE_CAPABILITIES } from '../../dist/story-contracts.js';
import { compileStoryProduction } from '../../dist/story-runtime.js';

export async function makeInputs(path = 'reveal') {
  const snapshots = ['iona','tavi'].map(id => ({
    schema:'yayay.character/0.1',id,revision:'r1',status:'approved',name:id === 'iona' ? 'Iona' : 'Tavi',
    summary:'Original synthetic character for integration checks.',
    behavior:{background:'PRIVATE_BACKGROUND_NOT_FOR_EXPORT',values:['care'],priorities:[],wants:[],fears:[],
      obligations:[],loyalties:[],speech:{style:'Direct.',directives:[],examples:[]},constraints:[],
      knowledgeRefs:[],relationshipRefs:[]},capabilities:{required:[],optional:[]},
  }));
  const characters = await Promise.all(snapshots.map(async data => ({roleId:data.id,artifact:await loadCharacter(JSON.stringify(data))})));
  const cast = characters.map(({roleId,artifact}) => ({roleId,kind:'character',id:artifact.data.id,
    revision:artifact.data.revision,digest:artifact.digest}));
  const cond = (kind,roleId,factId,eventId) => ({kind,roleId,factId,eventId});
  const option = (id,targetBeatId,requires=[],reveals=[],events=[]) => ({id,label:id,targetBeatId,requires,reveals,events,effects:[]});
  const beat = (id,speaker,text,choices,direction=null,requires=[]) => ({id,speaker,text,choices,direction,requires,
    recipients:[speaker === 'iona' ? 'tavi' : 'iona'],intent:null});
  const storyData = {
    schema:'yayay.story-bundle/0.1',id:'video-proof-story',revision:'r1',status:'approved',
    capabilities:{required:[...STORY_CORE_CAPABILITIES],optional:['speech.delivery/1']},extensions:[],cast,
    facts:[{id:'hazard',text:'SECRET_NOT_SELECTED: the support is cracked.',provenance:{category:'authored',reference:null}}],
    arcs:[{id:'safe-crossing',parentId:null,question:'Will they reach safety?',participants:['iona','tavi'],plannedResolution:null},
      {id:'trust',parentId:'safe-crossing',question:'Will they work together?',participants:['iona','tavi'],plannedResolution:null},
      {id:'discovery',parentId:'safe-crossing',question:'Will Tavi learn about the support?',participants:['iona','tavi'],plannedResolution:null}],
    startSceneId:'bridge',
    scenes:[{
      id:'bridge',presentationOrder:0,chronologyOrder:0,participants:['iona','tavi'],arcIds:['safe-crossing','trust','discovery'],
      requires:[],initialKnowledge:[{roleId:'iona',factIds:['hazard']}],startBeatId:'opening',
      beats:[beat('opening','iona','There is a safer way across.',[
        option('reveal',null,[],[{factId:'hazard',to:['tavi']}],[{id:'shared',kind:'relationship',actorId:'iona',targetId:'tavi',key:'trust',value:'shared'}]),
        option('conceal',null),
      ],'Offers the inspection note.')],
    },{
      id:'workshop',presentationOrder:1,chronologyOrder:2,participants:['iona','tavi'],arcIds:['trust'],requires:[],initialKnowledge:[],startBeatId:'arrival',
      beats:[beat('arrival','tavi','We have enough tools. What comes next?',[
        option('repair','together',[cond('event-recorded',null,null,'shared')]),
        option('detour','apart',[cond('event-not-recorded',null,null,'shared')]),
      ]),beat('together','iona','We repair the support together.',[option('finish-together',null)]),
      beat('apart','iona','We take the longer road today.',[option('finish-apart',null)])],
    }],
    transitions:[{fromSceneId:'bridge',choiceId:'reveal',toSceneId:'workshop'},
      {fromSceneId:'bridge',choiceId:'conceal',toSceneId:'workshop'},
      {fromSceneId:'workshop',choiceId:'finish-together',toSceneId:null},
      {fromSceneId:'workshop',choiceId:'finish-apart',toSceneId:null}],
  };
  const story = await loadStory(JSON.stringify(storyData));
  const releaseData = {schema:'yayay.release/0.1',kind:'story',id:'video-proof-release',revision:'r1',status:'approved',
    content:{kind:'story',id:story.data.id,revision:'r1',digest:story.digest},contentDigest:story.digest,
    supersedes:null,capabilities:storyData.capabilities,label:'Original proof story',notes:'PRIVATE_RELEASE_NOTE'};
  const release = await loadRelease(JSON.stringify(releaseData));
  const choices = path === 'reveal' ? ['reveal','repair','finish-together'] : ['conceal','detour','finish-apart'];
  const request = compileStoryProduction(story, choices);
  const binding = {
    schema:'yayay.ai-video-binding/0.1',status:'approved',storyDigest:story.digest,releaseDigest:release.digest,
    requestDigest:await sha256Canonical(request),choices,title:path === 'reveal' ? 'Shared responsibility' : 'The longer road',
    canvas:{width:640,height:360,fps:12},palette:{background:'#142D3C',foreground:'#F5F4EE',accent:'#287D91'},
    characters:characters.map(({roleId}) => ({roleId,artifactPath:`characters/${roleId}.json`,representation:'text-card',image:null})),
    shots:request.lines.map(line => ({lineId:line.id,frames:36,direction:line.direction === null ? {mode:'none',reason:null} :
      {mode:'omit',reason:'Static storyboard: retain dialogue and deliberately omit the hand action.'}})),
    audio:{mode:'silent',track:null},acknowledgedWarnings:['UNSUPPORTED_OPTIONAL:speech.delivery/1'],
  };
  return {story,release,characters,binding,storyData,releaseData,snapshots};
}
