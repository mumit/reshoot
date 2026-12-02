"""Describe recorded changes without inferring that repository edits changed an app."""
import hashlib
import json


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def signatures(beat):
    return {'actions_sha256': fingerprint(beat.get('action', [])),
            'presentation_sha256': fingerprint({k: beat[k] for k in ('caption', 'sub', 'hold', 'min_reading', 'trim_wait') if k in beat}),
            'purpose_sha256': fingerprint(beat.get('purpose'))}


def classified(previous, current):
    result = {}
    for name in ('actions', 'presentation', 'purpose'):
        key = name + '_sha256'
        result[name + '_changed'] = (previous[key] != current[key]
                                    if previous and current and key in previous and key in current else None)
    return result


def content(value):
    # Demo data and task sources name where each file was, which differs between machines; compare what they held.
    if isinstance(value, list) and all(isinstance(row, dict) and 'sha256' in row for row in value):
        return [row['sha256'] for row in value]
    return value


def inputs(previous, current):
    from reshoot import journey
    before, after = previous.get('inputs', {}), current.get('inputs', {})
    old, new = before.get('render_state'), after.get('render_state')
    categories = [journey.LABELS[kind] for kind in journey.changed(old, new)] if old and new else []
    for fields, label in [(('recording_config_sha256',), 'Recording configuration'),
                          (('fixtures',), 'Demo data'), (('stories',), 'Task source'),
                          (('edit_sha256',), 'Cut, look or audio'),
                          (('commit', 'tracked_diff_sha256', 'dirty_index_sha256'), 'Repository revision'),
                          (('reshoot',), 'Reshoot version')]:
        if any(content(before.get(key)) != content(after.get(key)) for key in fields):
            categories.append(label)
    if before != after and not categories:
        categories.append('Recording metadata')
    return list(dict.fromkeys(categories))


def visual(previous, current):
    """Bounded advisory thumbnail difference. Originals remain the reviewed evidence."""
    if not previous or not current:
        return None
    from PIL import Image, ImageChops, ImageStat
    with Image.open(previous) as old, Image.open(current) as new:
        if old.size != new.size:
            return {'comparable': False, 'reason': 'The recording views have different dimensions.'}
        scale = min(1, 320 / old.width, 320 / old.height)
        size = (max(1, round(old.width * scale)), max(1, round(old.height * scale)))
        difference = ImageChops.difference(old.convert('RGB').resize(size), new.convert('RGB').resize(size))
        channels = difference.tobytes()
        changed = sum(max(pixel) > 16 for pixel in zip(channels[0::3], channels[1::3], channels[2::3])) / (size[0] * size[1])
        return {'comparable': True, 'changed_fraction': round(changed, 4),
                'mean_channel_difference': round(sum(ImageStat.Stat(difference).mean) / 3 / 255, 4),
                'scope': 'Advisory RGB thumbnail difference, channel threshold 16/255. Cursor, animation and text rendering count; no regions are ignored. Never a result-check or acceptance decision.'}
