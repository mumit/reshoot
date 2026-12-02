from pathlib import Path
import pytest
from reshoot import playwright as bridge, story


def test_explicit_shared_task_exports_checks_and_preserves_order(tmp_path):
    source = Path(__file__).parents[1] / 'examples/playwright/task.py'
    output = tmp_path / 'story.toml'
    bridge.export(source, output)
    board = story.load(output)
    assert [row['id'] for row in board['beat']] == ['save', 'search', 'end']
    assert board['beat'][1]['expect'][0]['count'] == 1
    assert 'Playwright task SHA-256:' in output.read_text()
    with pytest.raises(ValueError, match='existing files'):
        bridge.export(source, output)


@pytest.mark.parametrize('body', ["page.locator('#q').first.click()", "page.evaluate('42')", "expect(page.locator('#q')).to_have_text('x')", "expect(page.locator('#q')).to_be_visible(); page.locator('#q').click()", "page.get_by_role('button', name='Save').click(); expect(page.locator('#list')).to_contain_text('x')",
                                  "page.locator('#q').click(timeout=5000); expect(page.locator('#q')).to_be_visible()"])
def test_unsupported_code_leaves_no_partial_output(tmp_path, body):
    source = tmp_path / 'task.py'
    source.write_text("def demo(page, expect, step):\n page.goto('http://localhost/')\n with step('result', purpose='Synthetic outcome'):\n  " + body + '\n')
    output = tmp_path / 'out.toml'
    with pytest.raises(ValueError): bridge.export(source, output)
    assert not output.exists()


@pytest.mark.browser
def test_shared_task_passes_playwright_and_normal_reshoot_evidence(tmp_path):
    import runpy, shutil, threading
    from contextlib import contextmanager
    from functools import partial
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
    from playwright.sync_api import sync_playwright, expect
    from reshoot import web
    from reshoot.cli import main
    root = Path(__file__).parents[1]
    shutil.copy(root / 'examples/notes/index.html', tmp_path / 'index.html')
    server = ThreadingHTTPServer(('127.0.0.1', 0), partial(SimpleHTTPRequestHandler, directory=str(tmp_path)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    source = tmp_path / 'task.py'
    source.write_text((root / 'examples/playwright/task.py').read_text().replace('8765', str(server.server_port)))
    @contextmanager
    def named(*args, **kwargs): yield
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=web.find_chrome(), headless=True)
            runpy.run_path(str(source))['demo'](browser.new_page(), expect, named)
            browser.close()
        output = tmp_path / 'story.toml'; bridge.export(source, output)
        with pytest.raises(SystemExit) as result:
            main(['web', str(output), str(tmp_path / 'take.mp4')])
        assert result.value.code == 0
        import json
        take = json.loads((tmp_path / 'take.take.json').read_text())
        assert take['status'] == 'completed' and take['beats'][0]['status'] == 'passed'
        assert len(take['beats'][1]['checks']) == 2
        assert (tmp_path / 'take.evidence/search.png').is_file()
    finally: server.shutdown(); server.server_close()
