import json
import os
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


def test_desktop_requires_an_explicit_project_or_new_notes_folder():
    result = subprocess.run([sys.executable, '-m', 'reshoot.desktop'], capture_output=True, text=True)
    assert result.returncode == 2 and 'Choose --project or --notes' in result.stderr
