"""Optional CI acknowledgement of removed proof, bound to the compared check sets."""
import json
from pathlib import Path
from reshoot import differences, review


def checks(root):
    result = {}
    for path in sorted(root.rglob('*.take.json')):
        data = json.loads(path.read_text())
        name = data.get('story_id', path.stem)
        if 'initial_checks' not in data:
            raise ValueError('This recording predates complete proof metadata. Record a new baseline before enabling the policy.')
        rows = [('@initial', data['initial_checks']), *[(beat['id'], beat.get('checks')) for beat in data.get('beats', [])]]
        for beat, entries in rows:
            key = name + '/' + beat
            if key in result or entries is None:
                raise ValueError('Proof metadata is missing or has duplicate step IDs. Record a complete new baseline.')
            result[key] = entries
    if not result:
        raise ValueError('This policy needs browser recordings with declared proof metadata.')
    return result


def inspect(previous, current):
    old_root, old = review.read(previous)
    new_root, new = review.read(current)
    for report in (old, new):
        if not report.get('ok') or report.get('mode') in ('partial-preview', 'view-preview'):
            raise ValueError('Proof policy requires two complete successful recordings.')
    before, after = checks(old_root), checks(new_root)
    changes = {key: review.check_changes({'checks': before.get(key, [])}, {'checks': after.get(key, [])})
               for key in before.keys() | after.keys()}
    removed = {key: row['removed'] for key, row in changes.items() if row['removed']}
    token = differences.fingerprint({'baseline': old['id'], 'before': before, 'after': after})
    return {'schema_version': 1, 'baseline': old['id'], 'current': new['id'], 'token': token, 'removed': removed}


def main(args):
    result = inspect(args.previous, args.current)
    path = Path(args.ack)
    if args.operation == 'acknowledge':
        if not result['removed']:
            raise ValueError('No result checks were removed; no acknowledgement is needed.')
        path.parent.mkdir(parents=True, exist_ok=True)
        review.write_json(path, {**result, 'acknowledged': True})
        print('Acknowledged these removed checks:')
        for beat, words in result['removed'].items():
            for text in words:
                print(f'  {beat}: {text}')
        print(f'Saved {path}. Review and commit it with the story change. No media is accepted.')
        return 0
    try:
        ack = json.loads(path.read_text())
    except (ValueError, OSError):
        ack = {}
    if not isinstance(ack, dict): ack = {}
    passed = not result['removed'] or (ack.get('acknowledged') is True and ack.get('token') == result['token'])
    result.update(ok=passed, acknowledged=bool(result['removed'] and passed))
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print('Proof policy passed.' if passed else 'Result checks were removed. Review them, then run reshoot proof acknowledge with these runs and --ack FILE if the removal is intended.')
    return 0 if passed else 2
