"""Offline chaptered video documentation from one exact checked export."""
import html
import json
import shutil
import tempfile
from pathlib import Path
from reshoot import comparison, playback, review
from reshoot.artifacts import digest
from reshoot.storage import sources


@sources('run_path')
def build(run_path, destination, selected=None):
    root, report = review.read(run_path)
    if not report.get('ok') or report.get('record') or report.get('mode') in ('partial-preview', 'view-preview'):
        raise ValueError('Chaptered documentation needs a complete successful local run with media.')
    token = review.binding(root, report)
    evidence = comparison.evidence((root, report))
    videos = playback.exports((root, report), evidence)
    video = next((row for row in videos if row['name'] == selected), None) if selected else next(iter(videos), None)
    if not video or not video['beats']:
        raise ValueError('Choose an exported video with a saved step timeline.')
    rows = []
    named = {row['path']: row['sha256'] for row in report['files']}
    voices, captions = {}, {}
    for filename in named:
        if filename.endswith(('.voice.json', '.captions.json')):
            data = json.loads((root / filename).read_text())
            take = filename.removesuffix('.voice.json').removesuffix('.captions.json')
            for row in data if isinstance(data, list) else data['captions']:
                (voices if filename.endswith('.voice.json') else captions)[(take, row['beat'])] = row
    for key, ranges in video['beats'].items():
        beat = evidence[key]
        if not beat['frame']: continue
        source = str(Path(beat['source']).relative_to(root).with_suffix(''))
        caption = captions.get((source, beat['id']), {})
        voice = voices.get((source, beat['id']), {}).get('text', '')
        text = '\n'.join(value for value in (caption.get('text'), caption.get('sub'), voice) if value)
        for start, end in ranges:
            rows.append({'beat': key, 'title': beat['purpose'], 'start': start, 'end': end,
                         'text': text, 'frame': beat['frame']['path'], 'source_frame_sha256': beat['frame']['sha256'], 'checks': beat['frame']['checks']})
    rows.sort(key=lambda row: row['start'])
    if not rows: raise ValueError('No checked result frames appear in that export.')
    destination = Path(destination).resolve()
    if destination.exists() or destination.is_relative_to(root):
        raise ValueError('Choose a new documentation folder outside the source run.')
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix='.chapters-') as temporary:
        stage = Path(temporary) / 'output'; stage.mkdir()
        video_name = 'video' + Path(video['name']).suffix
        shutil.copyfile(root / video['name'], stage / video_name)
        e = lambda value: html.escape(str(value), quote=True)
        articles = []
        for index, row in enumerate(rows):
            image = f'result-{index + 1}.png'; shutil.copyfile(root / row['frame'], stage / image)
            row['image'] = image
            articles.append(f'<article data-search="{e(row["title"] + " " + row["text"])}"><h2><button data-start="{row["start"]}">{e(row["title"])}</button></h2><p>{e(row["text"])}</p><img src="{image}" alt="{e(row["title"])}" loading="lazy"><p>{row["checks"]} result checks passed at this captured frame.</p></article>')
        document = '''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Demo chapters</title>
<style>body{font:16px/1.5 system-ui;margin:24px auto;padding:0 16px;max-width:1000px}video,img{max-width:100%;height:auto}video{width:100%}input,button{font:inherit;padding:8px}article{border-top:1px solid #aaa;margin-top:24px}p{white-space:pre-wrap;overflow-wrap:anywhere}button{max-width:100%;text-align:left}article[hidden]{display:none}</style>
<h1>Demo chapters</h1><p>Checked result frames with a caption and narration transcript. This new documentation bundle needs review; creating it does not accept or publish it.</p>
<video controls preload="metadata" src="video.mp4"></video><p><label>Search transcript <input id="search" type="search"></label></p><p id="matches" role="status"></p>''' + ''.join(articles) + '''
<script>const video=document.querySelector('video'),articles=[...document.querySelectorAll('article')];document.querySelectorAll('[data-start]').forEach(button=>button.onclick=()=>{video.currentTime=+button.dataset.start;video.focus();});document.querySelector('#search').oninput=event=>{const query=event.target.value.toLowerCase();articles.forEach(article=>article.hidden=!article.dataset.search.toLowerCase().includes(query));document.querySelector('#matches').textContent=articles.filter(article=>!article.hidden).length+' matching chapters';};</script></html>'''
        document = document.replace('src="video.mp4"', 'src="' + video_name + '"')
        (stage / 'index.html').write_text(document)
        manifest = {'schema_version': 1, 'kind': 'chaptered-documentation', 'run_id': report['id'], 'binding': token,
                    'source_video': video['name'], 'source_sha256': video['sha256'], 'chapters': rows,
                    'review_status': 'pending', 'files': [{'path': path.name, 'sha256': digest(path)} for path in stage.iterdir()]}
        review.write_json(stage / 'manifest.json', manifest)
        if review.binding(*review.read(root)) != token: raise ValueError('The source run changed. Build documentation again.')
        stage.rename(destination)
    from reshoot.storage import reference
    reference(root, {'kind': 'chaptered-documentation', 'output': str(destination), 'run_ids': [report['id']]})
    return manifest


def main(args):
    result = build(args.run_path, args.directory, args.export)
    print(f'Wrote {len(result["chapters"])} checked chapters to {args.directory}. Review the new local bundle before sharing.')
    return 0
