"""Read-only inventory of explicitly configured documentation demos."""
import json
import os
import subprocess
import tomllib
from pathlib import Path
from reshoot import review, workflow


def inspect(manifest):
    path = Path(manifest).resolve()
    data = tomllib.loads(path.read_text())
    if data.get('schema_version') != 1 or set(data) - {'schema_version', 'demo'} or not isinstance(data.get('demo'), list) or len(data['demo']) > 100:
        raise ValueError('Inventory needs schema_version = 1 and at most 100 [[demo]] entries.')
    result = []
    for item in data['demo']:
        if set(item) - {'project', 'documentation'} or not isinstance(item.get('project'), str):
            raise ValueError('Each inventory demo needs project and optional documentation paths.')
        docs = item.get('documentation', [])
        if not isinstance(docs, list) or any(not isinstance(name, str) for name in docs):
            raise ValueError('documentation is a list of local destination paths.')
        folder = (path.parent / item['project']).resolve()
        if not folder.is_relative_to(path.parent): raise ValueError('Inventory projects stay inside its folder.')
        if any(not (path.parent / name).resolve().is_relative_to(path.parent) for name in docs):
            raise ValueError('Inventory documentation stays inside its folder.')
        row = {'project': item['project'], 'documentation': [{'path': name, 'exists': (path.parent / name).exists()} for name in docs]}
        try:
            state = workflow.inspect(folder)
            accepted = next((report['id'] for _, report in review.runs(folder) if report.get('review_status') == 'completed'), None)
            revision = subprocess.run(['git', '-C', str(folder), 'rev-parse', 'HEAD'], capture_output=True, text=True, timeout=5) if not os.environ.get('RESHOOT_NO_GIT') else None
            row.update(ok=True, source_revision=revision.stdout.strip() if revision and revision.returncode == 0 else None,
                       source_fingerprint=state['revision'], last_successful=state['run'], last_accepted=accepted,
                       pending=state['workflow']['pending'], changes=state['workflow'].get('changes', []),
                       next=state['workflow']['action'], failure=state['failure'],
                       freshness='not recorded' if not state['run'] else 'known pending changes' if state['workflow']['pending'] else 'saved source matches' if state['workflow']['known'] else 'unobserved')
        except (ValueError, OSError) as error:
            row.update(ok=False, error=str(error), freshness='unobserved')
        result.append(row)
    return {'schema_version': 1, 'ok': all(row['ok'] for row in result), 'demos': result,
            'scope': 'Saved local browser projects only. Older recordings and remote app/database changes are not evidence of staleness by themselves. No recording, tool probes or updates were started.'}


def main(args):
    result = inspect(args.manifest)
    if args.json: print(json.dumps(result, indent=2))
    else:
        for row in result['demos']:
            print(f'{row["project"]}: {row["freshness"]}' + (f' · {row["next"]["label"]}' if row['ok'] else f' · {row["error"]}'))
        print(result['scope'])
    return 0 if result['ok'] else 2
