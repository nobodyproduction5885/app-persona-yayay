/** Generates original synthetic proof inputs and two exports; does not render. */
import { createHash } from 'node:crypto';
import { mkdir, writeFile } from 'node:fs/promises';
import { join, resolve } from 'node:path';
import { makeInputs } from '../fixtures/ai-video/inputs.mjs';
import { exportAiVideo } from './export-ai-video.mjs';

const [destination,...extra] = process.argv.slice(2);
try {
  if (!destination || extra.length) throw new Error('Use one new output directory.');
  const root=resolve(destination);
  await mkdir(root); // Never replace an earlier demonstration or played/user data.
  // Deliberately a tiny synthetic color swatch, not finished character artwork.
  const png=Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAgAAAAICAIAAABLbSncAAAAFElEQVR4nGPUqpjBgA0wYRUdtBIA+XYBSqT7/9oAAAAASUVORK5CYII=','base64');
  for (const path of ['reveal','conceal']) {
    const input=await makeInputs(path);
    const dir=join(root,`${path}-input`);
    await mkdir(join(dir,'characters'),{recursive:true});
    for(const snapshot of input.snapshots) await writeFile(join(dir,'characters',`${snapshot.id}.json`),JSON.stringify(snapshot,null,2)+'\n',{flag:'wx'});
    if(path==='reveal') {
      await mkdir(join(dir,'assets'));
      await writeFile(join(dir,'assets','swatch.png'),png,{flag:'wx'});
      input.binding.characters[0].representation='image';
      input.binding.characters[0].image={path:'assets/swatch.png',sha256:createHash('sha256').update(png).digest('hex')};
    } else {
      input.binding.canvas={width:960,height:540,fps:24};
      input.binding.palette={background:'#F4F1E8',foreground:'#243643',accent:'#A6C4CA'};
      input.binding.shots.forEach(shot=>{shot.frames=48;});
    }
    for(const [name,data] of [['story',input.storyData],['release',input.releaseData],['binding',input.binding]]) {
      await writeFile(join(dir,`${name}.json`),JSON.stringify(data,null,2)+'\n',{flag:'wx'});
    }
    const result=await exportAiVideo(join(dir,'story.json'),join(dir,'release.json'),join(dir,'binding.json'),dir,join(root,`${path}-export`));
    console.log(JSON.stringify({example:path,...result}));
  }
} catch {
  console.error('DEMO_FAILED: requires a new directory and a built engine; incomplete inputs are retained.');
  process.exitCode=1;
}
