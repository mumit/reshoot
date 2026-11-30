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
