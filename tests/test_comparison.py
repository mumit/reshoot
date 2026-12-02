"""Read-only, exact-run studio comparisons with synthetic evidence and notes."""
import hashlib
import json
import threading
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image
from reshoot import comparison, project, review, studio
from reshoot.artifacts import digest


def recording(project, number, beats=('result',), colour='blue', accepted=False, mode='preview'):
    root = project / 'takes/runs' / (f'{number:032x}')
    evidence = root / 'takes/demo.evidence'
    evidence.mkdir(parents=True)
    rows = []
    for name in beats:
        Image.new('RGB', (160, 100), colour).save(evidence / (name + '.png'))
        rows.append({'id': name, 'purpose': 'Synthetic result ' + name, 'status': 'passed', 'start': 0, 'end': 2,
                     'screenshot': f'demo.evidence/{name}.png', 'definition_sha256': hashlib.sha256(name.encode()).hexdigest(),
                     'expectations': [{'type': 'text', 'status': 'passed', 'actual': 'A saved note', 'at': 1}]})
    (root / 'takes/demo.take.json').write_text(json.dumps({'status': 'completed', 'mode': 'preview',
                                                         'story_id': 'notes', 'video': 'demo.mp4', 'beats': rows}))
    (root / 'takes/demo.mp4').write_bytes(b'synthetic video placeholder')
    (root / 'review.html').write_text('<h1>Review evidence</h1><img src="takes/demo.evidence/result.png">')
    report = {'id': root.name, 'ok': True, 'mode': mode, 'review_status': 'completed' if accepted else 'pending',
              'finished_at': f'2026-10-25T12:{number:02}:00+00:00', 'expectations_status': 'passed', 'expectations_count': len(rows),
              'files': [{'path': str(path.relative_to(root)), 'sha256': digest(path)} for path in sorted(root.rglob('*'))
                        if path.is_file() and path.name != 'review.html']}
    (root / 'run.json').write_text(json.dumps(report))
    return root, report


def rebind(run):
    root, report = run
    for item in report['files']:
        item['sha256'] = digest(root / item['path'])
    (root / 'run.json').write_text(json.dumps(report))


def model(folder, old, new):
    return comparison.model(folder, new[1]['id'], review.binding(*new), old[1]['id'], review.binding(*old))


def test_default_prefers_an_earlier_accepted_run_and_excludes_partial_or_future_runs(tmp_path):
    old = recording(tmp_path, 1, accepted=True)
    recent = recording(tmp_path, 2)
    recording(tmp_path, 3, mode='partial-preview')
    current = recording(tmp_path, 4)
    recording(tmp_path, 5)
    choices = comparison.choices(tmp_path, current)
    assert choices['default'] == old[1]['id']
    assert [row['id'] for row in choices['choices']] == [recent[1]['id'], old[1]['id']]


def test_comparison_matches_ids_and_exposes_added_removed_and_changed_frames_without_writing(tmp_path):
    old = recording(tmp_path, 1, ('removed', 'result'))
    new = recording(tmp_path, 2, ('result', 'added'), colour='orange')
    before = {path: path.read_bytes() for path in tmp_path.rglob('*') if path.is_file()}
    result = model(tmp_path, old, new)
    assert [(row['beat'], row['change']) for row in result['beats']] == [
        ('notes/removed', 'removed'), ('notes/result', 'matched'), ('notes/added', 'added')]
    row = result['beats'][1]
    assert row['frame_changed'] and not row['definition_changed'] and not row['results_changed']
    for side, run in [('previous', old), ('current', new)]:
        frame = row[side]['frame']
        raw = comparison.frame(tmp_path, run[1]['id'], review.binding(*run), frame['sha256'])
        assert hashlib.sha256(raw).hexdigest() == frame['sha256']
        assert run[1]['id'] in frame['src'] and review.binding(*run) in frame['src']
    assert {path: path.read_bytes() for path in tmp_path.rglob('*') if path.is_file()} == before


def test_comparison_lists_a_removed_result_check_in_words(tmp_path):
    old, new = recording(tmp_path, 1), recording(tmp_path, 2)
    for run, checks in [(old, [{'type': 'text', 'target': {'css': '#list li'}, 'contains': 'A saved note'}]), (new, [])]:
        path = run[0] / 'takes/demo.take.json'
        take = json.loads(path.read_text())
        take['beats'][0]['checks'] = checks
        path.write_text(json.dumps(take))
        rebind(run)
    assert model(tmp_path, old, new)['beats'][0]['checks_changed'] == {'removed': ['`#list li` contains "A saved note"'], 'added': []}


@pytest.mark.parametrize('kind', ['unchecked', 'outside', 'unbound', 'partial'])
def test_only_bound_complete_checked_frames_can_be_shown(tmp_path, kind):
    old, new = recording(tmp_path, 1), recording(tmp_path, 2)
    path = new[0] / 'takes/demo.take.json'
    data = json.loads(path.read_text())
    if kind == 'unchecked':
        data['beats'][0]['status'] = 'unverified'
    elif kind == 'outside':
        data['beats'][0]['screenshot'] = '../../../outside.png'
        Image.new('RGB', (10, 10)).save(tmp_path / 'outside.png')
    elif kind == 'unbound':
        new[1]['files'] = [item for item in new[1]['files'] if not item['path'].endswith('.png')]
    else:
        data['mode'] = 'partial'
    path.write_text(json.dumps(data)); rebind(new)
    result = model(tmp_path, old, new)
    assert result['beats'][0]['current']['frame'] is None
    sha = digest(new[0] / 'takes/demo.evidence/result.png')
    with pytest.raises(ValueError, match='No checked frame'):
        comparison.frame(tmp_path, new[1]['id'], review.binding(*new), sha)


def test_tampered_artifacts_and_scan_bindings_invalidate_cached_comparisons(tmp_path):
    old, new = recording(tmp_path, 1), recording(tmp_path, 2)
    result = model(tmp_path, old, new)
    token = review.binding(*old)
    frame = result['beats'][0]['previous']['frame']
    (old[0] / frame['path']).write_bytes(b'tampered')
    with pytest.raises(ValueError, match='changed'):
        comparison.frame(tmp_path, old[1]['id'], token, frame['sha256'])
    root, _ = new
    (root / 'review').mkdir()
    (root / 'review/report.json').write_text('{"policy":"changed scan"}')
    with pytest.raises(ValueError, match='scan changed'):
        comparison.read(tmp_path, new[1]['id'], result['current']['binding'])


def test_duplicate_stable_ids_are_not_arbitrarily_paired(tmp_path):
    old, new = recording(tmp_path, 1), recording(tmp_path, 2)
    original = new[0] / 'takes/demo.take.json'
    duplicate = new[0] / 'takes/duplicate.take.json'
    duplicate.write_bytes(original.read_bytes())
    new[1]['files'].append({'path': 'takes/duplicate.take.json', 'sha256': digest(duplicate)})
    rebind(new)
    with pytest.raises(ValueError, match='share a story/beat ID'):
        model(tmp_path, old, new)


def test_http_comparison_and_review_assets_remain_bound_to_the_displayed_pair(tmp_path, monkeypatch):
    project.init(SimpleNamespace(directory=str(tmp_path), url=None, quiet=True))
    old, current = recording(tmp_path, 1), recording(tmp_path, 2)
    httpd, url, _ = studio.server(SimpleNamespace(project=str(tmp_path), port=None))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        query = urllib.parse.urlencode({'run_id': current[1]['id'], 'binding': review.binding(*current),
                                       'previous_id': old[1]['id'], 'previous_binding': review.binding(*old)})
        result = json.load(urllib.request.urlopen(url + 'comparison.json?' + query))
        recording(tmp_path, 3)
        same = json.load(urllib.request.urlopen(url + 'comparison.json?' + query))
        assert same == result and same['current']['id'] == current[1]['id']
        frame = result['beats'][0]['previous']['frame']
        with urllib.request.urlopen(url + frame['src']) as response:
            assert hashlib.sha256(response.read()).hexdigest() == frame['sha256']
        review_url = url + result['previous']['review']
        assert b'Review evidence' in urllib.request.urlopen(review_url).read()
        assert urllib.request.urlopen(review_url.replace('review.html', frame['path'])).read() == (old[0] / frame['path']).read_bytes()
        with pytest.raises(urllib.error.HTTPError, match='409'):
            urllib.request.urlopen(url + 'comparison.json?' + query.replace(review.binding(*old), '0' * 64))
        assert (old[0] / 'run.json').read_text() and current[1]['review_status'] == 'pending'
        verified_read = comparison.read
        def change_after_verification(*args):
            run = verified_read(*args)
            (run[0] / 'takes/demo.mp4').write_bytes(b'changed during request')
            return run
        monkeypatch.setattr(comparison, 'read', change_after_verification)
        with pytest.raises(urllib.error.HTTPError, match='409'):
            urllib.request.urlopen(review_url.replace('review.html', 'takes/demo.mp4'))
    finally:
        httpd.shutdown(); httpd.server_close()


@pytest.mark.browser
def test_studio_compares_two_captures_with_mobile_layout_and_pinned_current_run(tmp_path):
    from playwright.sync_api import sync_playwright, expect
    from reshoot import web
    from reshoot.cli import main
    from test_reshoot import free_port
    import shutil
    project.init(SimpleNamespace(directory=str(tmp_path), url=None, quiet=True))
    config = tmp_path / 'reshoot.toml'
    port = free_port()
    config.write_text(config.read_text().replace('8765', str(port)).replace('scan = true', 'scan = false'))
    board = tmp_path / 'storyboard.toml'
    board.write_text(board.read_text().replace('8765', str(port)))
    def preview():
        with pytest.raises(SystemExit) as result:
            main(['preview', str(config)])
        assert result.value.code == 0
        return review.read(tmp_path / 'latest')
    old = preview()
    page_source = tmp_path / 'index.html'
    page_source.write_text(page_source.read_text().replace('#0e0d0c', '#123852'))
    current = preview()
    source_hashes = {path: digest(path) for path in (config, tmp_path / 'storyboard.toml', tmp_path / 'edit.toml')}
    old_report, new_report = (old[0] / 'run.json').read_bytes(), (current[0] / 'run.json').read_bytes()
    httpd, url, _ = studio.server(SimpleNamespace(project=str(tmp_path), port=None))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    errors = []
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=web.find_chrome(), headless=True)
            page = browser.new_page(viewport={'width': 1280, 'height': 900})
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(url)
            expect(page.locator('#next-action')).to_have_text('Make final')
            expect(page.locator('.actions > .primary')).to_have_count(1)
            expect(page.locator('.recording-options')).not_to_have_attribute('open', '')
            page.locator('.more-tools > summary').click()
            page.locator('.section-nav [data-jump=compare-panel]').click()
            expect(page.locator('#comparison-status')).to_have_text('Compared 2 result-check steps.')
            expect(page.locator('.compare-pair img')).to_have_count(4)
            page.get_by_text('Wipe between checked frames', exact=True).first.click()
            names = page.locator('input[type=range][aria-label^="Current frame revealed"]').evaluate_all('ranges => ranges.map(range => range.ariaLabel)')
            assert len(names) == 2 and len(set(names)) == 2, names  # each step's slider has its own name
            wipe = page.get_by_label(names[0], exact=True)
            wipe.fill('75')
            assert page.locator('.frame-wipe img').nth(1).evaluate('image => image.style.clipPath') == 'inset(0px 25% 0px 0px)'
            assert model(tmp_path, old, current)['beats'][0]['actions_changed'] is False
            players = page.locator('.compare-playback video')
            expect(players).to_have_count(2)
            expect(page.get_by_role('button', name='Play both', exact=True)).to_be_enabled()
            page.get_by_role('button', name='Play both', exact=True).click()
            page.wait_for_function('[...document.querySelectorAll(".compare-playback video")].every(video => !video.paused)')
            page.get_by_role('button', name='Pause both', exact=True).click()
            assert players.evaluate_all('videos => videos.every(video => video.paused)')
            page.get_by_label('Listen to', exact=True).select_option('previous')
            assert players.evaluate_all('videos => !videos[0].muted && videos[1].muted')
            page.locator('.playback-step').select_option(label='notes/add')
            pair = model(tmp_path, old, current)
            starts = [pair[side]['videos'][0]['beats']['notes/add'][0][0] for side in ('previous', 'current')]
            page.wait_for_function('starts => [...document.querySelectorAll(".compare-playback video")].every((video, i) => Math.abs(video.currentTime - starts[i]) < .1)', arg=starts)
            page.get_by_role('button', name='Play step', exact=True).click()
            page.wait_for_function('[...document.querySelectorAll(".compare-playback video")].every(video => video.paused)', timeout=15000)
            ends = [pair[side]['videos'][0]['beats']['notes/add'][0][1] for side in ('previous', 'current')]
            assert players.evaluate_all('(videos, ends) => videos.every((video, i) => video.currentTime >= ends[i] - .1 && video.currentTime <= ends[i] + .5)', ends)
            assert players.evaluate_all('videos => videos.every(video => !video.ended && video.currentTime < video.duration - 1)')
            assert page.locator('#comparison-source').input_value() == old[1]['id']
            assert all(old[1]['id'] in src or current[1]['id'] in src for src in page.locator('.compare-pair img').evaluate_all('els => els.map(el => el.src)'))
            # A new successful run must not change the two revisions on this page.
            later = tmp_path / 'takes/runs' / ('f' * 32)
            shutil.copytree(current[0], later)
            data = json.loads((later / 'run.json').read_text())
            data.update(id=later.name, finished_at='2099-01-01T00:00:00+00:00')
            (later / 'run.json').write_text(json.dumps(data))
            page.locator('#compare-refresh').click()
            expect(page.locator('#comparison-results')).to_have_attribute('aria-busy', 'false')
            assert page.locator('body').get_attribute('data-run') == current[1]['id']
            assert later.name not in page.locator('#comparison-results').inner_text()
            assert all(later.name not in src for src in players.evaluate_all('videos => videos.map(video => video.src)'))
            expect(page.get_by_role('button', name='Play both', exact=True)).to_be_enabled()
            page.get_by_role('button', name='Play both', exact=True).click()
            page.locator('#compare-panel > summary').click()
            page.wait_for_function('[...document.querySelectorAll(".compare-playback video")].every(video => video.paused)', timeout=3000)
            page.set_viewport_size({'width': 390, 'height': 844})
            page.locator('.more-tools > summary').click()
            page.locator('.section-nav [data-jump=compare-panel]').click()
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            page.screenshot(path=str(tmp_path / 'comparison-mobile.png'))
            assert not errors
            browser.close()
    finally:
        httpd.shutdown(); httpd.server_close()
    assert all(digest(path) == sha for path, sha in source_hashes.items())
    assert (old[0] / 'run.json').read_bytes() == old_report and (current[0] / 'run.json').read_bytes() == new_report


def test_advisory_visual_corpus_preserves_originals_and_separates_dimensions(tmp_path):
    from PIL import ImageDraw
    from reshoot import differences
    old = tmp_path / 'original.png'
    Image.new('RGB', (320, 200), 'white').save(old)
    original = old.read_bytes()
    assert differences.visual(old, old)['changed_fraction'] == 0
    small, broad, resize = (tmp_path / name for name in ('cursor.png', 'redesign.png', 'resize.png'))
    with Image.open(old) as image:
        ImageDraw.Draw(image).rectangle((10, 10, 14, 18), fill='black'); image.save(small)
    Image.new('RGB', (320, 200), 'blue').save(broad)
    Image.new('RGB', (640, 200), 'white').save(resize)
    assert 0 < differences.visual(old, small)['changed_fraction'] < .01
    assert differences.visual(old, broad)['changed_fraction'] == 1
    assert not differences.visual(old, resize)['comparable']
    assert old.read_bytes() == original
    caption = {'action': [{'type': 'click', 'target': {'css': '#save'}}], 'caption': 'Save', 'purpose': 'Saved note'}
    before = differences.signatures(caption)
    after = differences.signatures({**caption, 'caption': 'Save the note'})
    assert differences.classified(before, after) == {'actions_changed': False, 'presentation_changed': True, 'purpose_changed': False}
    assert differences.classified({}, after)['actions_changed'] is None


def test_proof_policy_binds_baseline_and_check_sets_including_initial_state(tmp_path, capsys):
    from reshoot import proof
    old, new = recording(tmp_path, 1), recording(tmp_path, 2)
    expected = {'type': 'count', 'target': {'css': '#list li'}, 'count': 1}
    def change(run, initial, checks):
        path = run[0] / 'takes/demo.take.json'
        data = json.loads(path.read_text())
        data['initial_checks'] = initial
        data['beats'][0]['checks'] = checks
        path.write_text(json.dumps(data)); rebind(run)
    change(old, [expected], [expected]); change(new, [expected], [expected])
    ack = tmp_path / 'proof-ack.json'
    args = SimpleNamespace(previous=old[0], current=new[0], ack=str(ack), operation='check', json=True)
    assert proof.main(args) == 0 and not ack.exists()
    change(new, [], [expected])
    assert proof.main(args) == 2
    result = proof.inspect(old[0], new[0])
    assert result['removed'] == {'notes/@initial': ['1 matching `#list li`']}
    args.operation = 'acknowledge'; assert proof.main(args) == 0
    args.operation = 'check'; assert proof.main(args) == 0
    # A new run ID with the same declared proof retains the acknowledgement.
    newer = recording(tmp_path, 3); change(newer, [], [expected]); args.current = newer[0]
    assert proof.main(args) == 0
    change(newer, [], [])
    assert proof.main(args) == 2
    args.previous = new[0]
    assert proof.main(args) == 2
    assert all(run[1]['review_status'] == 'pending' for run in (old, new, newer))


def test_proof_acknowledgement_needs_its_own_baseline_and_an_untouched_file(tmp_path, capsys):
    from reshoot import proof
    expected = {'type': 'count', 'target': {'css': '#list li'}, 'count': 1}
    def made(number, checks):
        run = recording(tmp_path, number)
        path = run[0] / 'takes/demo.take.json'
        data = json.loads(path.read_text()); data['initial_checks'] = []; data['beats'][0]['checks'] = checks
        path.write_text(json.dumps(data)); rebind(run)
        return run
    old, twin, new = made(1, [expected]), made(2, [expected]), made(3, [])
    ack = tmp_path / 'proof-ack.json'
    args = SimpleNamespace(previous=old[0], current=new[0], ack=str(ack), operation='acknowledge', json=True)
    assert proof.main(args) == 0
    args.operation = 'check'; assert proof.main(args) == 0
    # The same removal against another baseline with identical checks is not acknowledged.
    args.previous = twin[0]; assert proof.main(args) == 2
    args.previous = old[0]
    data = json.loads(ack.read_text())
    ack.write_text(json.dumps({**data, 'token': data['token'][::-1]})); assert proof.main(args) == 2
    ack.write_text(json.dumps([data])); assert proof.main(args) == 2
    ack.unlink(); assert proof.main(args) == 2


def test_explicit_proof_policy_does_not_guess_legacy_metadata(tmp_path):
    from reshoot import proof
    old, new = recording(tmp_path, 1), recording(tmp_path, 2)
    with pytest.raises(ValueError, match='predates'):
        proof.inspect(old[0], new[0])


def test_input_categories_do_not_infer_app_changes_from_recording_view():
    from reshoot import differences
    old = {'inputs': {'recording_config_sha256': 'old-view', 'fixtures': [{'sha256': 'same-demo'}]}}
    new = {'inputs': {'recording_config_sha256': 'new-view', 'fixtures': [{'sha256': 'same-demo'}]}}
    assert differences.inputs(old, new) == ['Recording configuration']



def test_demo_data_from_another_machine_with_the_same_bytes_is_unchanged():
    from reshoot import differences
    old = {'inputs': {'fixtures': [{'source': 'local source 769992a09111', 'sha256': 'same'}]}}
    new = {'inputs': {'fixtures': [{'source': 'local source 7a6dac367232', 'sha256': 'same'}]}}
    assert differences.inputs(old, new) == ['Recording metadata']
    new['inputs']['fixtures'][0]['sha256'] = 'different'
    assert differences.inputs(old, new) == ['Demo data']


def test_cli_comparison_never_reads_unbound_frames_or_claims_legacy_definitions_match(tmp_path, monkeypatch):
    from reshoot import differences
    old, new = recording(tmp_path, 1), recording(tmp_path, 2)
    external = tmp_path / 'outside.png'; Image.new('RGB', (10, 10), 'red').save(external)
    path = old[0] / 'takes/demo.take.json'; take = json.loads(path.read_text())
    take['beats'][0]['screenshot'] = str(external)
    take['beats'][0].pop('definition_sha256')
    path.write_text(json.dumps(take)); rebind(old)
    def visual(before, after):
        assert before is None and after.is_relative_to(new[0])
        return None
    monkeypatch.setattr(differences, 'visual', visual)
    result = review.compare(SimpleNamespace(previous=old[0], current=new[0], out=str(tmp_path / 'compare.json'), markdown=None, quiet=True))
    assert result['beats'][0]['definition_changed'] is None
    assert result['beats'][0]['evidence_changed'] is None


def test_the_pull_request_table_leaves_added_and_removed_steps_blank(tmp_path):
    from types import SimpleNamespace
    old = recording(tmp_path, 1, ('removed', 'result'))
    new = recording(tmp_path, 2, ('result', 'added'), colour='orange')
    out = tmp_path / 'summary.md'
    review.compare(SimpleNamespace(previous=str(old[0]), current=str(new[0]), out=str(tmp_path / 'c.json'), markdown=str(out)))
    rows = {line.split(' | ')[1]: line for line in out.read_text().splitlines() if line.startswith('| ') and ' | ' in line}
    assert 'unavailable' not in rows['added'] + rows['removed']
    assert rows['added'].endswith('|  |  |  |  |'), rows['added']


def test_the_pull_request_comment_warns_only_about_removed_checks(tmp_path):
    from types import SimpleNamespace
    check = {'type': 'visible', 'target': {'css': '#list li'}}
    old, new = recording(tmp_path, 1), recording(tmp_path, 2)
    def text(previous, current):
        for run, checks in ((old, previous), (new, current)):
            path = run[0] / 'takes/demo.take.json'
            data = json.loads(path.read_text()); data['beats'][0]['checks'] = checks
            path.write_text(json.dumps(data)); rebind(run)
        out = tmp_path / 'summary.md'
        review.compare(SimpleNamespace(previous=str(old[0]), current=str(new[0]), out=str(tmp_path / 'c.json'), markdown=str(out)))
        return out.read_text()
    added = text([], [check])
    assert 'Added to' in added and 'no longer proves' not in added
    assert 'no longer proves' in text([check], [])
