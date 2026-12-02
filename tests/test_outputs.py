import json
import subprocess
from pathlib import Path
from types import SimpleNamespace
import pytest
from reshoot import chapters, release, storage, review
from reshoot.artifacts import digest
from test_comparison import recording, rebind
from test_playback import rendered, segment


def output_run(folder, number, colour):
    run = recording(folder, number, colour=colour)
    video = rendered(run, [segment(run, 0, 2)], duration=2)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', f'color=c={colour}:s=320x180:r=30:d=2', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', str(video)], check=True)
    path = run[0] / 'takes/demo.captions.json'
    path.write_text(json.dumps({'captions': [{'beat': 'result', 'text': 'Synthetic <saved> note', 'sub': 'A checked outcome'}]}))
    run[1]['files'].append({'path': str(path.relative_to(run[0])), 'sha256': digest(path)})
    rebind(run)
    return run


def test_chapters_and_release_keep_exact_sources_and_register_retention_references(tmp_path):
    old, new = output_run(tmp_path, 1, 'blue'), output_run(tmp_path, 2, 'red')
    before = [review.binding(*run) for run in (old, new)]
    docs, clip = tmp_path / 'documentation', tmp_path / 'release'
    manifest = chapters.build(new[0], docs)
    assert manifest['chapters'][0]['start'] == 0
    assert manifest['chapters'][0]['text'] == 'Synthetic <saved> note\nA checked outcome'
    assert 'Synthetic &lt;saved&gt;' in (docs / 'index.html').read_text()
    assert manifest['review_status'] == 'pending'
    result = release.build(old[0], new[0], 'notes/result', clip)
    assert [row['run_id'] for row in result['sources']] == [old[1]['id'], new[1]['id']]
    probe = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'stream=width,height,codec_type', '-of', 'json', str(clip / 'comparison.mp4')], capture_output=True, text=True, check=True)
    streams = json.loads(probe.stdout)['streams']
    assert streams == [{'codec_type': 'video', 'width': 1280, 'height': 400}]
    assert result['review_status'] == 'pending' and result['scan_status'] == 'not_run'
    assert [review.binding(*run) for run in (old, new)] == before
    # Even outside the project, explicit derivative exports protect their sources.
    recording(tmp_path, 3)
    plan = storage.inspect(tmp_path, keep=1)
    assert all(row['protected'] for row in plan['runs'])
    assert list((tmp_path / 'takes/references').glob('*.json'))
    with pytest.raises(ValueError, match='new documentation folder'): chapters.build(new[0], docs)
    with pytest.raises(ValueError, match='same checked'): release.build(old[0], new[0], 'notes/missing', tmp_path / 'missing')


def test_storage_plan_is_read_only_stale_guarded_and_preserves_referenced_history(tmp_path):
    runs = [recording(tmp_path, index, accepted=index == 1) for index in range(1, 7)]
    # A recut depends on run 2; failed history keeps its own newest entry.
    runs[4][1]['recut_from'] = runs[1][1]['id']; rebind(runs[4])
    runs[2][1]['ok'] = False; rebind(runs[2])
    before = {path: path.read_bytes() for path in tmp_path.rglob('*') if path.is_file()}
    plan = storage.inspect(tmp_path, keep=1)
    assert plan['candidates'] == [runs[4][1]['id'], runs[3][1]['id']]
    assert {path: path.read_bytes() for path in tmp_path.rglob('*') if path.is_file()} == before
    file = tmp_path / 'plan.json'; file.write_text(json.dumps(plan))
    storage.reference(runs[4][0], {'run_ids': [runs[4][1]['id']]})
    with pytest.raises(ValueError, match='changed since'): storage.prune(tmp_path, file)
    plan = storage.inspect(tmp_path, keep=1); file.write_text(json.dumps(plan))
    assert plan['candidates'] == [runs[3][1]['id']]
    storage.prune(tmp_path, file)
    assert not runs[3][0].exists()
    assert all(run[0].exists() for index, run in enumerate(runs) if index != 3)


def test_storage_keeps_the_latest_run_when_partial_previews_are_newer(tmp_path):
    full = recording(tmp_path, 1, mode='final')
    recording(tmp_path, 2, mode='partial-preview')
    latest = review.resolve(tmp_path / 'takes/runs/latest')
    assert latest == full[0]
    plan = storage.inspect(tmp_path, keep=1)
    assert full[1]['id'] not in plan['candidates']
    assert {row['id']: row['reason'] for row in plan['runs']}[full[1]['id']] == 'The latest run'


@pytest.mark.browser
def test_offline_chapters_search_and_seek_without_network_or_page_errors(tmp_path):
    from playwright.sync_api import sync_playwright, expect
    from reshoot import web
    run = output_run(tmp_path, 1, 'blue')
    destination = tmp_path / 'documentation'; chapters.build(run[0], destination)
    errors, remote = [], []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=web.find_chrome(), headless=True)
        page = browser.new_page(viewport={'width': 390, 'height': 844})
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.on('request', lambda request: remote.append(request.url) if request.url.startswith('http') else None)
        page.goto((destination / 'index.html').as_uri())
        page.get_by_label('Search transcript').fill('missing')
        expect(page.locator('article:visible')).to_have_count(0)
        page.get_by_label('Search transcript').fill('saved')
        expect(page.locator('article:visible')).to_have_count(1)
        page.locator('article button').click()
        assert page.locator('video').evaluate('video => video.currentTime') == 0
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        page.screenshot(path=str(tmp_path / 'chapters-mobile.png'))
        assert not errors and not remote
        browser.close()


def test_standard_local_export_registers_a_source_and_detects_copy_changes(tmp_path, monkeypatch):
    from reshoot import project
    old = output_run(tmp_path, 1, 'blue')
    args = SimpleNamespace(run_path=str(old[0]), directory=str(tmp_path / 'copied'), file=None, record=None, replace=False)
    assert project.export(args) == 0
    recording(tmp_path, 2)
    assert not storage.inspect(tmp_path, keep=1)['candidates']
    args.directory = str(tmp_path / 'changed-copy')
    original = project.shutil.copyfile
    def changed(source, target):
        original(source, target)
        Path(target).write_bytes(b'Different synthetic bytes during copy')
    monkeypatch.setattr(project.shutil, 'copyfile', changed)
    with pytest.raises(ValueError, match='changed during copying'):
        project.export(args)
    assert not list((tmp_path / 'changed-copy').iterdir())


def test_exporting_the_same_files_to_the_same_place_releases_the_earlier_source(tmp_path):
    from reshoot import project
    old, new = output_run(tmp_path, 1, 'blue'), output_run(tmp_path, 2, 'red')
    args = SimpleNamespace(run_path=str(old[0]), directory=str(tmp_path / 'docs'), file=None, record=None, replace=True)
    assert project.export(args) == 0
    assert old[1]['id'] not in storage.inspect(tmp_path, keep=1)['candidates']
    args.run_path = str(new[0])
    assert project.export(args) == 0
    assert storage.inspect(tmp_path, keep=1)['candidates'] == [old[1]['id']]
    # A different place keeps its own source.
    args.run_path, args.directory = str(old[0]), str(tmp_path / 'elsewhere')
    assert project.export(args) == 0
    assert not storage.inspect(tmp_path, keep=1)['candidates']


def test_a_failed_clip_encoding_explains_itself_and_leaves_no_output(tmp_path, monkeypatch):
    old, new = output_run(tmp_path, 1, 'blue'), output_run(tmp_path, 2, 'red')
    def broken(command, **_):
        raise subprocess.CalledProcessError(1, command, stderr='Synthetic encoder line\nUnknown encoder libx264\n')
    monkeypatch.setattr(release.subprocess, 'run', broken)
    with pytest.raises(ValueError, match='ffmpeg could not make the clip: Unknown encoder libx264'):
        release.build(old[0], new[0], 'notes/result', tmp_path / 'clip')
    assert not (tmp_path / 'clip').exists()
