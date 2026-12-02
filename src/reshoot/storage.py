"""Read-only storage plans and explicit pruning of unreferenced recording history."""
import contextlib
import functools
import json
import re
import shutil
from pathlib import Path
from reshoot import differences, review


def reference(run_root, data):
    """Retain source IDs for explicit derivative exports, including external destinations. A later export of the
    same files to the same place replaces the earlier one there, so it releases that earlier source."""
    import hashlib
    root = Path(run_root).resolve()
    if root.parent.name != 'runs': return
    key = json.dumps([data.get('kind'), data.get('output'), data.get('files')])
    target = root.parent.parent / 'references' / (hashlib.sha256(key.encode()).hexdigest() + '.json')
    target.parent.mkdir(parents=True, exist_ok=True)
    review.write_json(target, data)


@contextlib.contextmanager
def lock(project, exclusive=False):
    import fcntl
    path = Path(project).resolve()
    folder = path.parent if path.suffix == '.toml' else path
    target = folder / 'takes/.retention.lock'
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open('a+b') as stream:
        fcntl.flock(stream, fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH)
        yield



@contextlib.contextmanager
def run_lock(root):
    root = Path(root).resolve()
    if root.parent.name == 'runs':
        with lock(root.parent.parent.parent):
            if not root.is_dir(): raise ValueError('This recording was removed. Choose a retained run.')
            yield
    else:
        yield

def recording(function):
    @functools.wraps(function)
    def guarded(args):
        if not Path(args.config).exists(): return function(args)
        with lock(args.config): return function(args)
    return guarded



def sources(*names):
    def decorate(function):
        @functools.wraps(function)
        def guarded(*args, **kwargs):
            import inspect as signature
            bound = signature.signature(function).bind(*args, **kwargs)
            folders = set()
            for name in names:
                root, _ = review.read(bound.arguments[name])
                if root.parent.name == 'runs': folders.add(root.parent.parent.parent)
            with contextlib.ExitStack() as stack:
                for folder in sorted(folders): stack.enter_context(lock(folder))
                return function(*args, **kwargs)
        return guarded
    return decorate

def inspect(project, keep=5):
    if not isinstance(keep, int) or isinstance(keep, bool) or not 1 <= keep <= 10000:
        raise ValueError('Keep between 1 and 10000 recent runs of each outcome.')
    path = Path(project).resolve()
    folder = path.parent if path.suffix == '.toml' else path
    runs = review.runs(folder)
    protected, counts = {}, {True: 0, False: 0}
    identifiers = {root.name for root, _ in runs}
    for root, report in runs:
        if not re.fullmatch('[0-9a-f]{32}', root.name): continue
        success = bool(report.get('ok'))
        counts[success] += 1
        if counts[success] <= keep: protected[root.name] = 'Recent successful run' if success else 'Recent failed run'
        if report.get('review_status') == 'completed': protected[root.name] = 'Accepted recording'
    # Partial previews count as recent successes but never become latest, so keep each alias's run explicitly.
    for alias, matches in review.ALIASES.items():
        root = next((root for root, report in runs if matches(report)), None)
        if root is not None: protected.setdefault(root.name, f'The {alias} run')
    # Follow explicit metadata and source references, including recuts, review
    # bundles, comparison outputs, saved history and new derivative manifests.
    observations, total = [], 0
    for base in (folder / 'takes', folder / 'accepted'):
        if not base.exists(): continue
        for file in sorted(base.rglob('*')):
            if file.is_symlink():
                raise ValueError('Storage cleanup does not traverse symlinks. Move them outside takes/ before planning.')
            if not file.is_file() or file.name == '.retention.lock': continue
            stat = file.stat(); total += stat.st_size
            observations.append((str(file.relative_to(folder)), stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns))
            if file.suffix not in ('.json', '.toml', '.html'): continue
            if stat.st_size > 32 * 1024 * 1024:
                raise ValueError('Reference metadata exceeds 32 MB. Inspect it manually before pruning.')
            owner = next((part for part in file.relative_to(folder).parts if part in identifiers), None)
            for ident in set(re.findall(r'(?<![0-9a-f])[0-9a-f]{32}(?![0-9a-f])', file.read_text(errors='replace'))) & identifiers:
                if ident != owner: protected[ident] = 'Referenced by ' + str(file.relative_to(folder))
    rows = []
    for root, report in runs:
        if not re.fullmatch('[0-9a-f]{32}', root.name) or root.resolve().parent != (folder / 'takes/runs').resolve(): continue
        size = sum(row[1] for row in observations if row[0].startswith('takes/runs/' + root.name + '/'))
        rows.append({'id': root.name, 'bytes': size, 'protected': root.name in protected, 'reason': protected.get(root.name, '')})
    candidates = [row['id'] for row in rows if not row['protected']]
    return {'schema_version': 1, 'project': str(folder), 'keep': keep, 'bytes': total, 'runs': rows,
            'candidates': candidates, 'reclaimable_bytes': sum(row['bytes'] for row in rows if not row['protected']),
            'token': differences.fingerprint(observations),
            'scope': 'Only unreferenced takes/runs history is eligible. Accepted, recent success/failure, recut and locally registered export references are protected. Unknown external copies are not observable. No files were removed.'}


def prune(project, plan_path):
    plan = json.loads(Path(plan_path).read_text())
    with lock(project, exclusive=True):
        now = inspect(project, plan.get('keep'))
        if any(plan.get(key) != now[key] for key in ('project', 'token', 'candidates')):
            raise ValueError('Storage or references changed since the plan. Inspect a fresh plan before pruning.')
        folder = Path(now['project'])
        for ident in now['candidates']:
            shutil.rmtree(folder / 'takes/runs' / ident)
    return now


def main(args):
    if args.operation == 'prune':
        result = prune(args.project, args.plan)
        print(f'Removed {len(result["candidates"])} unreferenced runs ({result["reclaimable_bytes"]} bytes).')
        return 0
    result = inspect(args.project, args.keep)
    if args.out:
        output = Path(args.out).resolve()
        folder = Path(result['project'])
        if output.is_relative_to(folder / 'takes') or output.is_relative_to(folder / 'accepted'):
            raise ValueError('Save the plan outside takes/ and accepted/, such as demo/storage-plan.json.')
        if output.exists(): raise ValueError('Choose a new plan file; existing files are kept.')
        output.parent.mkdir(parents=True, exist_ok=True)
        review.write_json(output, result)
    if args.json: print(json.dumps(result, indent=2))
    else:
        print(f'{result["bytes"]} bytes in local recording storage; {result["reclaimable_bytes"]} bytes eligible in {len(result["candidates"])} runs.')
        for row in result['runs']: print(f'{row["id"]}: {row["reason"] or "Eligible for explicit pruning"}')
        print(result['scope'])
    return 0
