"""Two complete checked previews against an explicitly declared synthetic starting state."""
import json
import subprocess
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from reshoot import auth, config, journey, review, story, workflow


def execute_preview(command, *, cwd, stdout, stderr, timeout):
    """Give an interrupted preview time to stop its own browser and app groups."""
    from reshoot.jobs import Job
    process = subprocess.Popen(command, cwd=cwd, stdout=stdout, stderr=stderr, start_new_session=True)
    try:
        code = process.wait(timeout)
    except BaseException:
        Job._stop(process)
        try:
            process.wait(15)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        raise
    return subprocess.CompletedProcess(command, code)


def latest(project):
    path, folder, _ = workflow.project(project)
    current = journey.snapshot(path)
    for report in sorted((folder / 'takes' / 'preflight').glob('*/report.json'), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            data = json.loads(report.read_text())
            data['stale'] = bool(set(journey.changed(data.get('sources'), current)) - {'input', 'capture_asset'})
            return data
        except (ValueError, OSError):
            continue
    return None


def check(project, execute=None):
    path, folder, take = workflow.project(project)
    data, _ = config.read(path)
    board = story.load(folder / take['web'])
    declared = data.get('demo', {})
    if not declared.get('environment'):
        raise ValueError('Describe the synthetic demo environment in [demo] environment before running preflight.')
    if not data.get('app', {}).get('reset') and not declared.get('stateless'):
        raise ValueError('Configure [app] reset, or set [demo] stateless = true only when reloading restores the complete demo state.')
    if not declared.get('stateless') and not board.get('initial'):
        raise ValueError('Add [[initial]] checks of the reset starting state before running preflight.')
    auth.context_options(board, (folder / take['web']).parent)
    for name in auth.references(board):
        auth.environment(name)
    ident = uuid.uuid4().hex
    root = folder / 'takes' / 'preflight' / ident
    root.mkdir(parents=True)
    sources = journey.snapshot(path)
    result = {'schema_version': 1, 'id': ident, 'ok': False, 'environment': declared['environment'],
              'sources': sources, 'runs': [], 'stage': 'recording', 'errors': [],
              'started_at': datetime.now(timezone.utc).isoformat(),
              'scope': 'Two consecutive complete runs of the declared task and starting-state checks. This does not prove remote state or pixel determinism.'}
    started = time.monotonic()
    from reshoot.run import reshoot
    execute = execute or execute_preview
    try:
        for attempt in (1, 2):
            before = {report['id'] for _, report in review.runs(folder)}
            with (root / f'attempt-{attempt}.log').open('w') as output:
                done = execute(reshoot('preview', str(path)), cwd=folder,
                               stdout=output, stderr=subprocess.STDOUT, timeout=data.get('timeout', 600) + 30)
            fresh = [(run, report) for run, report in review.runs(folder) if report['id'] not in before]
            log = (root / f'attempt-{attempt}.log').relative_to(folder)
            if not fresh and done.returncode:
                raise ValueError(f'Preflight attempt {attempt} stopped before recording. See {log} for the error, fix it, then run preflight again.')
            if len(fresh) != 1:
                raise ValueError('Could not identify exactly one new preflight run. Avoid concurrent recordings and try again.')
            run, report = review.read(fresh[0][0])
            result['runs'].append({'id': report['id'], 'checks': report.get('expectations_count', 0),
                                   'status': report.get('expectations_status'), 'ok': report.get('ok', False)})
            if done.returncode or not report.get('ok') or report.get('expectations_status') != 'passed':
                result['stage'] = report.get('failure_kind', 'task')
                raise ValueError(f'Preflight attempt {attempt} stopped during {result["stage"]}. Inspect its run and repair that step; no recording was accepted.')
            if set(journey.changed(sources, journey.snapshot(path))) - {'input', 'capture_asset'}:
                raise ValueError('The demo source changed during preflight. Run both attempts again with the same source.')
        result.update(ok=True, stage='completed')
    except KeyboardInterrupt:
        result['stage'] = 'cancelled'
        raise
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        if isinstance(error, subprocess.TimeoutExpired):
            result['stage'] = 'timeout'
            error = f'A preview took longer than {error.timeout:g} s. Raise timeout in reshoot.toml if the task needs longer, or see the attempt log in {root.relative_to(folder)}.'
        result['errors'].append(auth.public_error(str(error), board))
    finally:
        result.update(seconds=round(time.monotonic() - started, 2), finished_at=datetime.now(timezone.utc).isoformat())
        review.write_json(root / 'report.json', result)
    return result


def main(args):
    try:
        result = check(args.project)
    except (ValueError, OSError) as error:
        from reshoot.safety import redact
        message = redact(str(error))
        result = {'schema_version': 1, 'ok': False, 'stage': 'authentication' if any(word in message.lower() for word in ('authentication', 'login', 'credential')) else 'setup', 'errors': [message]}
    if args.json:
        print(json.dumps(result, indent=2))
    elif result['ok']:
        print(f'Both complete previews passed in {result["environment"]}. No recording is accepted.\n' + result['scope'])
    else:
        print('\n'.join(result['errors']))
    return 0 if result['ok'] else 2
