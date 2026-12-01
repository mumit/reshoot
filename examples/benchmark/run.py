"""Local synthetic update exercise. Machine times do not measure human effort."""
import argparse
import hashlib
import json
import shlex
import subprocess
import sys
import time
import tomllib
from urllib.parse import urlsplit
from pathlib import Path
from types import SimpleNamespace
from reshoot import project, review

ROOT = Path(__file__).resolve().parents[2]


def run(output, demotale=None):
    output = Path(output).resolve()
    if output.exists(): raise ValueError('Choose a new benchmark output folder.')
    output.mkdir(parents=True)
    demo = output / 'reshoot'
    project.init(SimpleNamespace(directory=str(demo), url=None, quiet=True))
    config, board = demo / 'reshoot.toml', demo / 'storyboard.toml'
    # Use equivalent accessible handles in both tools, and keep exact checks.
    board.write_text(board.read_text().replace('target = {css = "#q"}', 'target = {css = \'input[placeholder="Search notes"]\'}'))
    config.write_text(config.read_text().replace('scan = true', 'scan = false'))
    original_board = board.read_text()
    app_url = tomllib.loads(config.read_text())['app']['url']
    port = str(urlsplit(app_url).port)
    original = (demo / 'index.html').read_text()
    results = {'schema_version':1, 'protocol': 'Baseline delivery, changed control and full refresh, search control delayed 4 seconds after save, wrong saved content', 'methods':{}, 'runs':[],
               'scope':'Synthetic automated exercise on one development Mac. No manual capture timing, independent-user result, human effort, agent cost or quality rating. Check-only and recording times have different work scopes. Media remains local and unaccepted.'}
    results['methods']['reshoot'] = {'revision': subprocess.check_output(['git','-C',str(ROOT),'rev-parse','HEAD'],text=True).strip(), 'workflow':'complete checked preview with MP4/GIF; privacy scan deliberately excluded from this timing', 'tracked_diff_sha256':hashlib.sha256(subprocess.check_output(['git','-C',str(ROOT),'diff','HEAD','--binary'])).hexdigest(), 'dependency_setup_seconds':None}
    cli = [sys.executable, '-m', 'reshoot.cli']
    def measure(method, scenario, operation, command, cwd):
        started=time.monotonic()
        with (output / f'{method}-{scenario}-{operation}.log').open('w') as log:
            done=subprocess.run(command,cwd=cwd,stdout=log,stderr=subprocess.STDOUT,timeout=240)
        row={'method':method,'scenario':scenario,'operation':operation,'seconds':round(time.monotonic()-started,2),'exit_code':done.returncode,'human_seconds':None,'agent_cost':None,'review_usefulness':None}
        if method=='reshoot' and operation.endswith('preview'):
            root,report=review.runs(demo)[0]
            row.update(run_id=report['id'],checks=report.get('expectations_status'),check_count=report.get('expectations_count'),ok=report.get('ok'))
        if method=='demotale':
            payload=json.loads((output / f'{method}-{scenario}-{operation}.log').read_text())
            row.update(ok=payload.get('ok', False), problem_codes=[item['code'] for item in payload.get('problems', [])])
        results['runs'].append(row); (output / 'results.json').write_text(json.dumps(results,indent=2))
        return row
    contender=None
    if demotale:
        contender=Path(demotale).resolve()
        home=output / 'demotale';(home / 'demo').mkdir(parents=True)
        (home / 'package.json').write_text(json.dumps({'private': True, 'type': 'module'}))
        (home / 'node_modules').symlink_to(contender / 'node_modules',target_is_directory=True)
        entry=(contender / 'dist/index.js').as_posix()
        (home / 'demotale.config.ts').write_text("import { defineConfig } from '"+entry+"';\nexport default defineConfig({baseUrl:"+json.dumps(app_url)+",scenarios:'./demo',output:'./output',viewport:{width:1280,height:720},slowMo:0,timeout:30000,webServer:{command:"+json.dumps(shlex.join([sys.executable,'-m','http.server',port,'--bind','127.0.0.1','--directory',str(demo)]))+",url:"+json.dumps(app_url)+",reuseExistingServer:false},video:{formats:['mp4','gif'],gifWidth:640,gifFps:8},captions:{vtt:true,transcript:true}});\n")
        (home / 'playwright.config.ts').write_text("import { definePlaywrightConfig } from '"+entry+"';import config from './demotale.config.ts';export default definePlaywrightConfig(config);\n")
        scenario="import {test,expect} from '"+entry+"';\ntest('Synthetic notes',async({page,demo})=>{await page.goto('/');await demo.step('Save a synthetic note',async()=>{await demo.type(page.getByPlaceholder('Write a note'),'Pick up the bikes');await page.getByPlaceholder('Write a note').press('Enter');await expect(page.locator('#list')).toContainText('Pick up the bikes');});await demo.step('Find the matching note',async()=>{await demo.type(page.getByPlaceholder('Search notes'),'bike');await expect(page.locator('#list li')).toHaveCount(1);await expect(page.locator('#list li')).toContainText('Pick up the bikes');});});\n"
        (home / 'demo/notes.demo.ts').write_text(scenario)
        results['methods']['demotale']={'revision':subprocess.check_output(['git','-C',str(contender),'rev-parse','HEAD'],text=True).strip(),'workflow':'native check, then record with configured MP4/GIF on the baseline; source repair is explicit'}
    variants={'baseline':original,'renamed-control':original.replace('placeholder="Search notes"','placeholder="Filter notes"'),
              'delayed-control':original.replace('</body>',"<script>document.querySelector('form').addEventListener('submit',()=>{const delayed=document.querySelector('#q'),holder=delayed.parentElement;delayed.remove();setTimeout(()=>holder.append(delayed),4000);},{once:true});</script></body>")}
    variants['wrong-result']=original.replace('text: t.value.trim()', 'text: \"Wrong synthetic result\"')
    if variants['wrong-result']==original: raise ValueError('Update the wrong-result mutation for this fixture before benchmarking.')
    for name, source in variants.items():
        (demo / 'index.html').write_text(source)
        measure('reshoot',name,'preview',cli+['preview',str(config)],ROOT)
        if contender:
            command=['node',str(contender / 'dist/cli/index.js')]
            measure('demotale',name,'check',command+['check','--json'],home)
            if name=='baseline':measure('demotale',name,'record',command+['record','--json'],home)
        if name=='renamed-control':
            failed=review.runs(demo)[0][0]
            repair=measure('reshoot',name,'repair',cli+['repair',str(failed),'--apply'],ROOT)
            if repair['exit_code']==0:
                repaired = measure('reshoot',name,'repaired-preview',cli+['preview',str(config)],ROOT)
                baseline = next(row for row in results['runs'] if row['method']=='reshoot' and row['scenario']=='baseline')
                before = review.beats(demo / 'takes/runs' / baseline['run_id'])
                after = review.beats(demo / 'takes/runs' / repaired['run_id'])
                repaired['retained_declared_checks'] = {key: value.get('checks') for key,value in before.items()} == {key: value.get('checks') for key,value in after.items()}

            if contender:
                path=home / 'demo/notes.demo.ts';path.write_text(path.read_text().replace('Search notes','Filter notes'))
                measure('demotale',name,'repaired-check',command+['check','--json'],home)
                measure('demotale',name,'repaired-record',command+['record','--json'],home)
            board.write_text(original_board)
            if contender:(home / 'demo/notes.demo.ts').write_text(scenario)
    (output / 'results.json').write_text(json.dumps(results,indent=2))
    print(output / 'results.json')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',required=True)
    parser.add_argument('--demotale',help='built local Demotale checkout with browser installed')
    args=parser.parse_args();run(args.out,args.demotale)
