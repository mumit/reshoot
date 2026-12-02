from types import SimpleNamespace
import pytest
from reshoot import inventory, project


def test_explicit_inventory_is_read_only_and_distinguishes_unknown_state(tmp_path):
    project.init(SimpleNamespace(directory=str(tmp_path / 'demo'), url=None, quiet=True))
    manifest = tmp_path / 'demos.toml'
    manifest.write_text('schema_version=1\n[[demo]]\nproject="demo"\ndocumentation=["README.md"]\n[[demo]]\nproject="missing"\n')
    before = {path: path.read_bytes() for path in tmp_path.rglob('*') if path.is_file()}
    result = inventory.inspect(manifest)
    assert not result['ok']
    assert result['demos'][0]['last_successful'] is None
    assert result['demos'][0]['last_accepted'] is None
    assert result['demos'][0]['documentation'] == [{'path': 'README.md', 'exists': False}]
    assert result['demos'][1]['freshness'] == 'unobserved'
    assert {path: path.read_bytes() for path in tmp_path.rglob('*') if path.is_file()} == before
    manifest.write_text('schema_version=1\n[[demo]]\nproject="../outside"\n')
    with pytest.raises(ValueError, match='inside'):
        inventory.inspect(manifest)
    manifest.write_text('schema_version=1\ndemo=[1]\n')
    with pytest.raises(ValueError, match='needs project'):
        inventory.inspect(manifest)


def test_inventory_tracks_fixture_freshness_and_a_saved_baseline_without_local_media(tmp_path):
    import json
    demo = tmp_path / 'demo'
    project.init(SimpleNamespace(directory=str(demo), url=None, quiet=True))
    accepted = demo / 'accepted'; accepted.mkdir()
    (accepted / 'run.json').write_text(json.dumps({'id': 'a' * 32, 'ok': True, 'record': True, 'files': [], 'review_status': 'completed'}))
    manifest = tmp_path / 'demos.toml'; manifest.write_text('schema_version=1\n[[demo]]\nproject="demo"\n')
    before = inventory.inspect(manifest)['demos'][0]
    assert before['last_successful'] is None and before['accepted_record']['id'] == 'a' * 32
    app = demo / 'index.html'; app.write_text(app.read_text() + '<!-- synthetic fixture change -->')
    after = inventory.inspect(manifest)['demos'][0]
    assert before['source_fingerprint'] != after['source_fingerprint']
    assert before['editing_revision'] == after['editing_revision']


def test_missing_git_does_not_hide_a_configured_project(tmp_path, monkeypatch):
    project.init(SimpleNamespace(directory=str(tmp_path / 'demo'), url=None, quiet=True))
    manifest = tmp_path / 'demos.toml'; manifest.write_text('schema_version=1\n[[demo]]\nproject="demo"\n')
    monkeypatch.setattr(inventory.shutil, 'which', lambda _: None)
    result = inventory.inspect(manifest)
    assert result['ok'] and result['demos'][0]['source_revision'] is None
