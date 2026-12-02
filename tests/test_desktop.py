import json
import pytest
import signal
import subprocess
import sys
import urllib.request
from types import SimpleNamespace
from reshoot import project


def test_desktop_backend_serves_one_project_and_stops_on_signal(tmp_path):
    project.init(SimpleNamespace(directory=str(tmp_path / 'demo'), url=None, quiet=True))
    process = subprocess.Popen([sys.executable, '-m', 'reshoot.desktop', '--project', str(tmp_path / 'demo')], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        endpoint = json.loads(process.stdout.readline())
        assert endpoint['schema_version'] == 1
        assert endpoint['url'].startswith('http://127.0.0.1:')
        assert b'reshoot studio' in urllib.request.urlopen(endpoint['url']).read()
    finally:
        process.send_signal(signal.SIGINT)
        process.wait(timeout=10)
    assert process.returncode == 0, process.stderr.read()


def test_desktop_backend_stops_when_the_app_closes_its_input(tmp_path):
    # A crashed or force-quit app sends no signal, but its end of the pipe closes.
    project.init(SimpleNamespace(directory=str(tmp_path / 'demo'), url=None, quiet=True))
    process = subprocess.Popen([sys.executable, '-m', 'reshoot.desktop', '--exit-with-stdin', '--project', str(tmp_path / 'demo')],
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        assert json.loads(process.stdout.readline())['url']
        process.stdin.close()
        process.wait(timeout=10)
    finally:
        if process.poll() is None: process.kill()
    assert process.returncode == 0, process.stderr.read()


def test_desktop_requires_an_explicit_project_or_new_notes_folder():
    result = subprocess.run([sys.executable, '-m', 'reshoot.desktop'], capture_output=True, text=True)
    assert result.returncode == 2 and 'Choose --project or --notes' in result.stderr


@pytest.mark.browser
def test_desktop_exit_cancels_its_active_synthetic_recording(tmp_path):
    import html, re, time
    demo = tmp_path / 'demo'
    project.init(SimpleNamespace(directory=str(demo), url=None, quiet=True))
    config = demo / 'reshoot.toml'; config.write_text(config.read_text().replace('scan = true', 'scan = false'))
    process = subprocess.Popen([sys.executable, '-m', 'reshoot.desktop', '--project', str(demo)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        url = json.loads(process.stdout.readline())['url']
        page = urllib.request.urlopen(url).read().decode()
        revision = html.unescape(re.search(r'data-revision="([^"]+)"', page)[1])
        request = urllib.request.Request(url + 'job', data=json.dumps({'kind': 'preview', 'revision': revision}).encode(), headers={'Content-Type': 'application/json'})
        assert json.load(urllib.request.urlopen(request))['ok']
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            job = json.load(urllib.request.urlopen(url + 'job.json'))
            if job['running'] and job['lines']: break
            time.sleep(.1)
        assert job['running'] and job['lines']
    finally:
        process.send_signal(signal.SIGINT); process.wait(timeout=35)
    assert process.returncode == 0, process.stderr.read()
    # The owned notes server's port is released on exit, so another preview can start.
    import socket, tomllib
    from urllib.parse import urlsplit
    port = urlsplit(tomllib.loads(config.read_text())['app']['url']).port
    with socket.socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(('127.0.0.1', port))
