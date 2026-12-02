"""Demo-only credentials, explicit starting state and consecutive checked runs."""
import json
import threading
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

import pytest

from reshoot import auth, journey, preflight, project, review, story


@pytest.mark.parametrize('spec', [
    {'state': '../account.json'}, {'state': '/tmp/account.json'}, {'state': 'personal.json'},
    {'headers': {'Authorization': 'literal-secret'}}, {'local_storage': {'token': {'env': 'bad name'}}},
    {'unknown': True}, {'headers': {'Bad Header': {'env': 'DEMO_TOKEN'}}},
])
def test_auth_requires_private_state_and_environment_references(spec):
    with pytest.raises(ValueError):
        auth.validate(spec)


def test_auth_resolves_without_leaking_values(tmp_path, monkeypatch):
    monkeypatch.setenv('DEMO_TOKEN', 'synthetic-test-secret')
    board = {'auth': {'headers': {'Authorization': {'env': 'DEMO_TOKEN'}}},
             'setup': [{'type': 'type', 'target': {'css': '#password'}, 'text_env': 'DEMO_PASSWORD'}]}
    assert auth.context_options(board, tmp_path) == {}  # headers are scoped by routing
    assert auth.public_error('failed: synthetic-test-secret', board) == 'failed: [demo credential]'
    monkeypatch.setenv('DEMO_PASSWORD', 'demo')
    assert auth.public_error('demonstration failed: password demo was refused', board) == 'demonstration failed: password [demo credential] was refused'
    assert auth.public_error('failed: xsynthetic-test-secretx', board) == 'failed: x[demo credential]x'
    monkeypatch.delenv('DEMO_PASSWORD')
    with pytest.raises(ValueError, match='DEMO_PASSWORD'):
        auth.environment('DEMO_PASSWORD')
    private = tmp_path / '.auth'; private.mkdir()
    (private / 'escape.json').symlink_to(tmp_path / 'outside.json')
    with pytest.raises(ValueError, match='stay inside'):
        auth.state_path(tmp_path, '.auth/escape.json')


def test_login_saves_private_state_and_a_source_reference(tmp_path, monkeypatch):
    project.init(SimpleNamespace(directory=str(tmp_path), url='http://127.0.0.1:9999/', quiet=True))
    state = {'cookies': [], 'origins': [{'origin': 'http://127.0.0.1:9999', 'localStorage': [{'name': 'demo', 'value': 'synthetic-secret'}]}]}
    context = SimpleNamespace(new_page=lambda: SimpleNamespace(goto=lambda *a, **k: None), storage_state=lambda: state)
    browser = SimpleNamespace(new_context=lambda: context, close=lambda: None)
    @contextmanager
    def playwright():
        yield SimpleNamespace(chromium=SimpleNamespace(launch=lambda **_: browser))
    monkeypatch.setattr('playwright.sync_api.sync_playwright', playwright)
    monkeypatch.setattr('sys.stdin', SimpleNamespace(isatty=lambda: True))
    monkeypatch.setattr('builtins.input', lambda _: '')
    assert auth.login(SimpleNamespace(project=str(tmp_path), state='.auth/demo.json')) == 0
    path = tmp_path / '.auth/demo.json'
    assert json.loads(path.read_text()) == state and path.stat().st_mode & 0o077 == 0
    assert story.load(tmp_path / 'storyboard.toml')['auth'] == {'state': '.auth/demo.json'}
    assert 'synthetic-secret' not in (tmp_path / 'storyboard.toml').read_text()
    before = journey.snapshot(tmp_path / 'reshoot.toml')
    path.write_text(json.dumps({'cookies': [], 'origins': []}))
    assert 'auth' in journey.changed(before, journey.snapshot(tmp_path / 'reshoot.toml'))


def test_preflight_requires_declared_reset_and_starting_proof(tmp_path):
    project.init(SimpleNamespace(directory=str(tmp_path), url='http://127.0.0.1:9999/', quiet=True))
    path = tmp_path / 'reshoot.toml'
    with pytest.raises(ValueError, match='environment'):
        preflight.check(tmp_path)
    path.write_text(path.read_text() + '\n[demo]\nenvironment="Synthetic test"\n')
    with pytest.raises(ValueError, match='reset'):
        preflight.check(tmp_path)
    path.write_text(path.read_text() + '\n[app]\nreset="true"\n')
    with pytest.raises(ValueError, match='initial'):
        preflight.check(tmp_path)


def test_reset_without_start_does_not_own_existing_server(tmp_path, monkeypatch):
    from reshoot import run
    monkeypatch.setattr(run, 'answers', lambda *a, **k: True)
    assert run.start_app({'url': 'http://127.0.0.1:9999/', 'reset': 'true', 'cwd': str(tmp_path)}) is None
    with pytest.raises(RuntimeError, match='exit 3'):
        run.start_app({'reset': 'exit 3', 'cwd': str(tmp_path)})


@pytest.mark.browser
def test_demo_auth_scope_and_expired_login_stop_before_story(tmp_path, monkeypatch):
    from reshoot.cli import main
    seen = []
    class Foreign(SimpleHTTPRequestHandler):
        def do_GET(self):
            seen.append(self.headers.get('Authorization'))
            self.send_response(204); self.end_headers()
        def log_message(self, *a):
            pass
    foreign = ThreadingHTTPServer(('127.0.0.1', 0), Foreign)
    threading.Thread(target=foreign.serve_forever, daemon=True).start()
    (tmp_path / 'index.html').write_text(f'''<body><p id="signed">Logged out</p><input id="secret" type="password"><button id="go" onclick="document.querySelector('#result').textContent='Saved'">Save</button><p id="result">Ready</p>
<img src="http://localhost:{foreign.server_port}/asset.png"><script>
if(localStorage.getItem('token')==='synthetic-token' && document.cookie.includes('demo=synthetic-cookie')) document.querySelector('#signed').textContent='Demo signed in';
</script></body>''')
    primary = []
    class Authorized(SimpleHTTPRequestHandler):
        def do_GET(self):
            if self.path == '/':
                primary.append(self.headers.get('Authorization'))
                if self.headers.get('Authorization') != 'synthetic-authorization':
                    self.send_response(401); self.end_headers(); return
            super().do_GET()
    server = ThreadingHTTPServer(('127.0.0.1', 0), partial(Authorized, directory=str(tmp_path)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    private = tmp_path / '.auth'; private.mkdir()
    (private / 'demo.json').write_text(json.dumps({'cookies': [{'name':'demo','value':'synthetic-cookie','domain':'127.0.0.1','path':'/'}], 'origins':[]}))
    for name, value in [('DEMO_TOKEN', 'synthetic-token'), ('DEMO_HEADER', 'synthetic-authorization'), ('DEMO_PASSWORD', 'synthetic-password')]:
        monkeypatch.setenv(name, value)
    path = tmp_path / 'story.toml'
    path.write_text(f'''schema_version=1
url="http://127.0.0.1:{server.server_port}/"
size="640x360@1"
[auth]
state=".auth/demo.json"
[auth.local_storage]
token={{env="DEMO_TOKEN"}}
[auth.headers]
Authorization={{env="DEMO_HEADER"}}
[[setup]]
type="type"
target={{css="#secret"}}
text_env="DEMO_PASSWORD"
[[initial]]
type="text"
target={{css="#signed"}}
contains="Demo signed in"
timeout=300
[[beat]]
id="save"
hold=0.1
[[beat.action]]
type="click"
target={{css="#go"}}
[[beat.expect]]
type="text"
target={{css="#result"}}
contains="Saved"
''')
    try:
        with pytest.raises(SystemExit) as result:
            main(['web', str(path), str(tmp_path / 'take.mp4')])
        assert result.value.code == 0
        metadata = json.loads((tmp_path / 'take.take.json').read_text())
        assert metadata['initial'] == [{'index': 1, 'status': 'passed'}]
        assert seen and all(value is None for value in seen)
        assert primary and all(value == 'synthetic-authorization' for value in primary)
        text = (tmp_path / 'take.take.json').read_text()
        assert all(value not in text for value in ('synthetic-token', 'synthetic-authorization', 'synthetic-password'))
        monkeypatch.setenv('DEMO_TOKEN', 'expired-synthetic-token')
        with pytest.raises(SystemExit) as result:
            main(['web', str(path), str(tmp_path / 'expired.mp4')])
        assert result.value.code == 2
        metadata = json.loads((tmp_path / 'expired.take.json').read_text())
        assert metadata['failure_kind'] == 'initial-state' and metadata['beats'] == []
        assert 'expired-synthetic-token' not in json.dumps(metadata)
    finally:
        server.shutdown(); server.server_close(); foreign.shutdown(); foreign.server_close()


@pytest.mark.browser
def test_notes_preflight_runs_twice_and_retains_current_report(tmp_path):
    project.init(SimpleNamespace(directory=str(tmp_path), url=None, quiet=True))
    result = preflight.check(tmp_path)
    assert result['ok'] and len(result['runs']) == 2
    assert all(row['checks'] == 3 and row['status'] == 'passed' for row in result['runs'])
    assert preflight.latest(tmp_path)['stale'] is False
    assert all(report['review_status'] != 'completed' for _, report in review.runs(tmp_path))


@pytest.mark.parametrize('outcome, message', [
    ('exit', r'attempt 1 stopped before recording\. See takes/preflight/\w+/attempt-1\.log'),
    ('timeout', r'took longer than 630 s\. Raise timeout in reshoot\.toml'),
])
def test_preflight_explains_a_preview_that_never_recorded(tmp_path, outcome, message):
    import re, subprocess
    project.init(SimpleNamespace(directory=str(tmp_path), url=None, quiet=True))
    def execute(command, timeout, **_):
        if outcome == 'timeout': raise subprocess.TimeoutExpired(command, timeout)
        return SimpleNamespace(returncode=2)
    result = preflight.check(tmp_path, execute=execute)
    assert not result['ok'] and re.search(message, result['errors'][0]), result['errors']


@pytest.mark.browser
def test_authenticated_persistent_preflight_requires_reset_for_second_run(tmp_path, monkeypatch):
    import shutil
    from pathlib import Path
    project.init(SimpleNamespace(directory=str(tmp_path), url=None, quiet=True))
    path = tmp_path / 'reshoot.toml'
    port = __import__('tomllib').loads(path.read_text())['app']['url'].split(':')[-1].rstrip('/')
    shutil.copyfile(Path(__file__).parents[1] / 'examples/stateful-notes/app.py', tmp_path / 'app.py')
    path.write_text(f'''schema_version=1
inputs=["app.py"]
[demo]
environment="Synthetic persistent authenticated notes"
[app]
run="python3 app.py {port}"
reset="python3 app.py reset"
url="http://127.0.0.1:{port}/"
[[take]]
web="storyboard.toml"
out="takes/demo.mp4"
''')
    (tmp_path / 'storyboard.toml').write_text(f'''schema_version=1
url="http://127.0.0.1:{port}/"
size="640x360@1"
[auth.headers]
Authorization={{env="RESHOOT_DEMO_TOKEN"}}
[[initial]]
type="text"
target={{css="#ready"}}
contains="Ready"
timeout=1000
[[initial]]
type="count"
target={{css="#list li"}}
count=0
timeout=300
[[beat]]
id="save"
hold=0.1
[[beat.action]]
type="type"
target={{css="#name"}}
text="Bike"
[[beat.action]]
type="click"
target={{css="#save"}}
[[beat.expect]]
type="text"
target={{css="#status"}}
contains="Saved"
[[beat.expect]]
type="text"
target={{css="#list"}}
contains="Bike"
[[beat.expect]]
type="count"
target={{css="#list li"}}
count=1
''')
    monkeypatch.setenv('RESHOOT_DEMO_TOKEN', 'synthetic-example-token')
    result = preflight.check(tmp_path)
    assert result['ok'] and len(result['runs']) == 2
    assert json.loads((tmp_path / 'notes.json').read_text()) == ['Bike']
    path.write_text(path.read_text().replace('reset="python3 app.py reset"', 'reset="true"'))
    stopped = preflight.check(tmp_path)
    assert not stopped['ok'] and stopped['stage'] == 'initial-state' and len(stopped['runs']) == 1
    assert json.loads((tmp_path / 'notes.json').read_text()) == ['Bike']


def test_environment_credential_typing_stays_off_camera(tmp_path):
    from reshoot import story
    path = tmp_path / 'story.toml'
    path.write_text('schema_version=1\nurl="http://localhost/"\n[[beat]]\nid="login"\n[[beat.action]]\ntype="type"\ntarget={css="#password"}\ntext_env="DEMO_PASSWORD"\n')
    with pytest.raises(ValueError, match='off-camera'):
        story.load(path)


@pytest.mark.parametrize('url, expected', [
    ('http://EXAMPLE.test:80/path', 'http://example.test'),
    ('https://example.test:443/path', 'https://example.test'),
    ('https://example.test:8443/path', 'https://example.test:8443'),
    ('http://[0:0:0:0:0:0:0:1]:80/', 'http://[::1]'),
    ('file:///synthetic/index.html', None),
])
def test_authentication_uses_browser_origin_normalization(url, expected):
    assert auth.origin_for(url) == expected
