"""Records a whole demo from a reshoot.toml: starts the app, records each take, edits, scans the exports, and
writes a review page. Each run gets its own folder, takes/runs/ID beside the reshoot.toml, so a failed run never
replaces an earlier one.

    reshoot run demo/reshoot.toml          # a final
    reshoot run demo/reshoot.toml --full   # a final that scans every frame
    reshoot preview demo/reshoot.toml      # the same actions, smaller and quicker

`reshoot init demo` writes a complete project. Its reshoot.toml (paths are relative to this file):

    schema_version = 1
    inputs = ["seed.json"]                 # optional: demo data files, hashed into the report

    [app]                                  # optional: started first, stopped at the end
    run = "npm run dev -- --port 3000"     # runs in this file's folder
    url = "http://127.0.0.1:3000/"         # recording waits until this answers
    timeout = 60                           # seconds to wait
    reset = "npm run demo:reset"           # optional: resets demo data before startup

    [[take]]
    web = "storyboard.toml"                # a browser take, or tape = "cli.tape" for a VHS terminal take
    out = "takes/demo.mp4"

    [edit]
    file = "edit.toml"                     # cuts, cards and exports
    args = ["takes/demo.mp4"]

    [check]                                # the privacy scan of the exports
    sources = ["takes/demo-final.mp4", "takes/demo-final-readme.gif"]
    review = "review"
    watch_for = ["Acme"]                   # optional: words to flag wherever they appear
    full = false                           # true scans every frame, as --full does

guide/projects.md has a table of every field. A run ends with its result checks, what the scan found, the paths of
the video, GIF and review page, and the `reshoot accept` command. It exits 0 when the run worked, even though it
still needs accepting, and nonzero with the failed step, run folder and failure image when it didn't.

Legacy shoot files, without schema_version, write into the project instead of a run folder. They can also have
`run = "COMMAND"` takes, `[edit] script = "edit.py"` and `[keep] "takes/final.mp4" = "docs/demo.mp4"` copies. In
GitHub Actions a run sets the step outputs ok, unchecked, flagged and report.
"""
import contextlib, json, os, re, shlex, shutil, signal, subprocess, sys, time, tomllib, urllib.error, urllib.request
from pathlib import Path
from reshoot.safety import describe, redact


class ResetError(RuntimeError):
    pass


def answers(url, ready=False):
    try:
        with urllib.request.urlopen(url, timeout=2) as response:
            return not ready or 200 <= response.status < 400
    except urllib.error.HTTPError:
        return not ready
    except OSError:
        return False


def tail(log, lines=15):
    """The end of the app's log, to show beside an error."""
    try:
        text = Path(log).read_text(errors='replace').splitlines()[-lines:]
    except (OSError, TypeError):
        return ''
    return ('\nThe app\'s last output, from ' + str(log) + ':\n  ' + '\n  '.join(text)) if text else ''


def start_app(app, log=None):
    url = app.get("url")
    if app.get('run') and url and answers(url):
        from urllib.parse import urlsplit
        parts = urlsplit(url)
        # A loopback address is safe to print; anything else stays redacted.
        where = (f"port {parts.port} on {parts.hostname}" if parts.hostname in ('127.0.0.1', 'localhost', '::1')
                 and parts.port else url)
        raise SystemExit(f"something is already answering at {where}: stop it, or change the port in [app] and the "
                         "storyboard's url, so the takes show the app this shoot starts")
    if app.get('reset'):
        try:
            code = execute(['sh', '-c', app['reset']], app.get('reset_timeout', 30), app.get('cwd'))
        except subprocess.TimeoutExpired:
            raise ResetError('demo data reset timed out; check [app] reset and reset_timeout before recording') from None
        if code:
            raise ResetError(f'demo data reset failed (exit {code}); repair [app] reset before recording')
    if not app.get('run'):
        if url and not answers(url, ready=True):
            raise RuntimeError('the demo app is not ready after reset; start it or check [app] url')
        return None
    print("starting the demo app", flush=True)
    # The app's own output, such as a server's request log, goes to a file in the run folder, not between reshoot's.
    out = open(log, 'ab') if log else None
    try:
        proc = subprocess.Popen(app["run"], shell=True, start_new_session=True, cwd=app.get("cwd"),
                                stdout=out, stderr=subprocess.STDOUT if out else None)
    finally:
        if out:
            out.close()
    if url:
        deadline = time.time() + app.get("timeout", 60)
        try:
            while not answers(url, ready=True):
                if proc.poll() is not None:
                    raise SystemExit(f"the app stopped before it answered at {url} (exit {proc.returncode})" + tail(log))
                if time.time() > deadline:
                    raise SystemExit(f"the app didn't answer at {url} within {app.get('timeout', 60)} s" + tail(log))
                time.sleep(0.5)
        except BaseException:
            # The caller never gets proc, so stop the app here, including on Ctrl-C: it runs in its own session.
            stop_app(proc)
            raise
    return proc


def stop_app(proc, leftovers=True):
    """Stop proc's process group. With leftovers, also what it started that is still running after it ended, such as
    a server a shell command started: the app runs in its own session, so nothing else would stop it. A step's
    command passes False, since a reset script may start a service on purpose."""
    if not proc or (proc.poll() is not None and not (leftovers and group_alive(proc.pid))):
        return
    try:
        os.killpg(proc.pid, signal.SIGTERM)
        proc.wait(10)
        deadline = time.monotonic() + 10
        while leftovers and group_alive(proc.pid):
            if time.monotonic() > deadline:
                raise subprocess.TimeoutExpired(proc.args, 10)
            time.sleep(.1)
    except (ProcessLookupError, subprocess.TimeoutExpired):
        try:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait(10)
        except ProcessLookupError:
            pass


def group_alive(pgid):
    """Whether any process is still in the group. Its id can't be reused while one is."""
    try:
        os.killpg(pgid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def reshoot(*args):
    """The same reshoot this is running in, as a command."""
    return [sys.executable, "-m", "reshoot.cli", *map(str, args)]


def steps(shoot):
    """(name, command) for each step of the shoot, in order."""
    for i, take in enumerate(shoot.get("take", []), 1):
        if "web" in take:
            if "out" not in take:
                raise SystemExit(f"take {i} ({take['web']}) needs an out, such as out = \"takes/web.mp4\"")
            extra = [a for k in ("url", "size", "theme") if k in take for a in (f"--{k}", take[k])]
            yield f"web {take['web']}", reshoot("web", take["web"], take["out"], *extra, *(["--mobile"] if take.get("mobile") else []))
        elif "tape" in take:
            yield f"tape {take['tape']}", ["vhs", take["tape"]]
        elif "run" in take:
            yield f"run {take['run']}", shlex.split(take["run"])
        else:
            raise SystemExit(f"take {i} needs one of web, tape or run")
    if edit := shoot.get("edit"):
        script = edit.get("file", edit.get("script"))
        if not script:
            raise ValueError("edit needs file or script")
        yield f"edit {script}", reshoot("edit", script, *edit.get("args", []))


class Interrupted(SystemExit):
    """A run stopped with Ctrl-C or a cancel: reported like any failed run, but a caller can tell it was asked to stop."""


def save(report, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(report, indent=2))
    temp.replace(path)
    if out := os.environ.get("GITHUB_OUTPUT"):
        with open(out, "a") as f:
            for name in ('ok', 'unchecked', 'flagged', 'scan_status', 'review_status', 'expectations_status'):
                value = report.get(name)
                if isinstance(value, bool):
                    value = str(value).lower()
                f.write(f"{name}={value if value is not None else 'unknown'}\n")
            f.write(f"report={path}\n")
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        # The job's summary page, so a failed beat is visible without reading the log. The same text is kept beside
        # run.json for a workflow to post on a pull request.
        text = job_summary(report, path.parent)
        with open(summary, "a") as f:
            f.write(text + '\n')
        (path.parent / 'summary.md').write_text(text)
        if out := os.environ.get("GITHUB_OUTPUT"):
            with open(out, "a") as f:
                f.write(f"summary={path.parent / 'summary.md'}\n")


def job_summary(report, root):
    """Markdown on what a run showed: its checks and scan, and for a stopped step why, with the suggested repair."""
    from reshoot import repair
    from reshoot.story import step_name
    status, count = report.get('expectations_status', 'unverified'), report.get('expectations_count', 0)
    repairs = [failure for failure in report.get('repairs', []) if failure.get('message')]
    checks = (f'{count} of {count} passed' if status == 'passed' else
              f'{count} passed before the run stopped' if status == 'unverified' and repairs else f'{status} ({count})')
    lines = [f"### reshoot: {'recorded' if report.get('ok') else 'failed'}", '', f"- Result checks: {checks}"]
    # A run that stopped scanned nothing and has nothing to review, so those lines would only look like a clean result.
    if report.get('scan_status') not in (None, 'skipped'):
        lines.append(f"- Scan: {report.get('scan_status')}, {report.get('unchecked') or 0} items to look at, "
                     f"{report.get('flagged') or 0} flagged")
    if report.get('ok'):
        lines.append(f"- Review: {report.get('review_status')}")
    # A stopped step is said once, in words; the generic "web ... failed" and the raw error repeat it.
    lines += [f"- {step_name(failure['beat'])} stopped: it {failure['message']}" for failure in repairs]
    if not repairs:
        lines += [f"- Error: {error}" for error in report.get('errors', [])]
    diff = repair.suggestion(root) if repairs else None
    if diff:
        lines += ['', 'The suggested repair changes only that control. Look at the failure frame in the run\'s files first, '
                  'then apply it with `git apply`, or with `reshoot repair` after recording the failure locally:', '',
                  '```diff', diff.rstrip('\n'), '```']
    else:
        for failure in report.get('repairs', []):
            for target in failure.get('candidates', []):
                lines.append(f'- Suggested control for {failure["beat"]}: `' + redact(json.dumps(target)) + '`; apply explicitly and record again.')
    return '\n'.join(lines) + '\n'


def earlier(shoot, config):
    """Where an earlier take of this project is: the newest good runs, then the accepted one, so a take whose control
    has gone can compare the page with what the control was."""
    from reshoot import review
    folders = [str(root) for root, report in review.runs(config)
               if report.get('ok') and report.get('mode') != 'partial-preview' and str(root) != shoot.get('_run_dir')][:5]
    accepted = Path(config).resolve().parent / 'accepted'
    return {'RESHOOT_RUN_DIR': shoot.get('_run_dir', ''),
            'RESHOOT_EARLIER': os.pathsep.join(folders + ([str(accepted)] if accepted.is_dir() else []))}


def execute(cmd, timeout, cwd=None, extra=None, out=None):
    env = {**os.environ, 'RESHOOT_IN_RUN': '1', **(extra or {})}
    if cwd:
        env['RESHOOT_VOICE_CACHE'] = str(Path(cwd) / 'takes' / 'voice-cache')
    proc = subprocess.Popen(cmd, start_new_session=True, cwd=cwd, env=env,
                            stdout=out, stderr=subprocess.STDOUT if out else None)
    try:
        return proc.wait(timeout)
    finally:
        stop_app(proc, leftovers=False)


def repository_inputs(root):
    import hashlib, shutil
    git = shutil.which('git')
    if os.environ.get('RESHOOT_NO_GIT') or not git:
        return {'repository_metadata': 'not_collected'}
    try:
        revision = subprocess.run([git, '-C', str(root), 'rev-parse', 'HEAD'], capture_output=True, text=True, timeout=10)
        if revision.returncode: return {'repository_metadata': 'not_a_repository'}
        dirty = subprocess.run([git, '-C', str(root), 'status', '--porcelain'], capture_output=True, timeout=10)
        diff = subprocess.run([git, '-C', str(root), 'diff', 'HEAD', '--binary'], capture_output=True, timeout=10)
        if dirty.returncode or diff.returncode: return {'repository_metadata': 'unavailable'}
        return {'repository_metadata': 'collected', 'commit': revision.stdout.strip(), 'dirty': bool(dirty.stdout),
                'dirty_index_sha256': hashlib.sha256(dirty.stdout).hexdigest(),
                'tracked_diff_sha256': hashlib.sha256(diff.stdout).hexdigest()}
    except (OSError, subprocess.TimeoutExpired):
        return {'repository_metadata': 'unavailable'}


from reshoot.storage import recording


@recording
def main(a):
    path = Path(a.config)
    if not path.exists():
        raise SystemExit(f"no {describe(path)}: see reshoot run --help")
    from reshoot.journey import snapshot
    render_state = snapshot(path)
    from reshoot.config import prepare
    view_size = getattr(a, 'view_size', None)
    if view_size:
        from reshoot.web import parse_size
        parse_size(view_size)
        if getattr(a, 'from_beat', None) or os.environ.get('RESHOOT_FROM_BEAT') or getattr(a, 'source', None):
            raise ValueError('Try a recording view with the complete task, without --from or a re-cut.')
        from reshoot.config import read
        draft, _ = read(path)
        if not draft.get('schema_version') or not any(str(t.get('web', '')).endswith('.toml') for t in draft.get('take', [])):
            raise ValueError('Trying a recording view needs a versioned TOML browser project.')
    shoot = prepare(path, view_preview=True) if view_size else prepare(path)
    if view_size:
        take = next((t for t in shoot.get('take', []) if str(t.get('web', '')).endswith('.toml')), None)
        if not take or not shoot.get('schema_version'):
            raise ValueError('Trying a recording view needs a versioned TOML browser project.')
        take['size'] = view_size
    if getattr(a, 'full', False):
        if 'check' not in shoot:
            raise SystemExit(f'--full scans the exports, but {describe(path)} has no [check]')
        shoot['check']['full'] = True
    if os.environ.get('RESHOOT_FROM_BEAT'):
        shoot.pop('edit', None)
        shoot.pop('check', None)
        shoot.pop('keep', None)
        shoot.pop('screenshot', None)
        shoot.pop('tour', None)
    source = getattr(a, 'source', None)  # a re-cut: the takes of that run, edited and scanned again
    if source:
        source_root, source_report = source
        for take in shoot.get('take', []):
            out = take.get('out') or (re.search(r'(?m)^Output\s+"([^"\n]+)"', Path(take['tape']).read_text()) or [None, None])[1]
            if not out:
                raise ValueError('a take without an out cannot be re-cut')
            relative = Path(out).relative_to(shoot['_run_dir'])
            found = [f for f in (source_root / relative.parent).glob(relative.stem + '.*')]
            if not (source_root / relative).is_file():
                raise ValueError(f'{relative} is not in run {source_report["id"]}: record a new run')
            for f in found:
                target = Path(shoot['_run_dir']) / relative.parent / f.name
                target.parent.mkdir(parents=True, exist_ok=True)
                (shutil.copytree if f.is_dir() else shutil.copyfile)(f, target)
            redraw(take)
        shoot.pop('app', None)
        shoot['take'] = []
        if source_report.get('mode', 'final') != 'final':
            os.environ['RESHOOT_PREVIEW'] = '1'  # a preview's takes stay a preview, scanned the quick way
    plan = list(steps(shoot))
    takes = [Path(t['out']) for t in shoot.get('take', []) if 'out' in t]
    report_path = Path(shoot.get('report', takes[0].parent / 'run.json' if takes else 'takes/run.json'))
    report = {'schema_version': 1, 'config': describe(path), 'steps': [], 'ok': False,
              'unchecked': None, 'flagged': None, 'kept': [], 'scan_status': 'skipped',
              'review_status': 'pending', 'errors': []}
    from reshoot.artifacts import digest
    from importlib.metadata import version
    report['inputs'] = {'config_sha256': digest(path), 'reshoot': version('reshoot'), 'stories': [],
                        'render_state': render_state, 'capture_state': render_state,
                        'fixtures': [{'source': describe(f), 'sha256': digest(f)} for f in shoot.get('inputs', [])]}
    raw_config = tomllib.loads(path.read_text())
    report['inputs']['recording_config_sha256'] = __import__('hashlib').sha256(json.dumps(
        {k: v for k, v in raw_config.items() if k in ('app', 'take', 'inputs')}, sort_keys=True).encode()).hexdigest()
    for take in shoot.get('take', []):
        story = take.get('web') or take.get('tape')
        if story and Path(story).is_file():
            report['inputs']['stories'].append({'sha256': digest(story), 'kind': 'web' if 'web' in take else 'tape'})
    if source:  # what was recorded is the earlier run's, so its stories and demo data are too
        report['inputs'].update(stories=source_report.get('inputs', {}).get('stories', []),
                                fixtures=source_report.get('inputs', {}).get('fixtures', []))
        report['inputs']['recording_config_sha256'] = source_report.get('inputs', {}).get('recording_config_sha256')
        report['inputs']['capture_state'] = source_report.get('inputs', {}).get('capture_state')
        report['recut_from'] = source_report['id']
    if edit := shoot.get('edit'):
        edit_path = edit.get('file', edit.get('script'))
        if edit_path and Path(edit_path).is_file():
            report['inputs']['edit_sha256'] = digest(edit_path)
    root = shoot.get('_root', str(Path.cwd()))
    report['inputs'].update(repository_inputs(root))
    app, t0, failure, interrupted = None, time.monotonic(), None, False
    timeout = shoot.get('timeout', 600)
    report.update(id=shoot.get('_run_id') or __import__('uuid').uuid4().hex, exports=shoot.get('_exports', {}),
                  mode='partial-preview' if os.environ.get('RESHOOT_FROM_BEAT') else 'preview' if os.environ.get('RESHOOT_PREVIEW') else 'final')
    if view_size:
        report.update(mode='view-preview', recording_view=view_size)
    if source:
        report['mode'] = source_report.get('mode', 'final')
    # Quiet runs keep each stage's output in the run folder and print only the result.
    quiet, log, muted = getattr(a, 'quiet', False), None, contextlib.ExitStack()
    try:
        if quiet:
            report_path.parent.mkdir(parents=True, exist_ok=True)
            log = muted.enter_context((report_path.parent / 'output.log').open('a'))
            muted.enter_context(contextlib.redirect_stdout(log))
        event_path = report_path.parent / 'events.jsonl'
        event_path.parent.mkdir(parents=True, exist_ok=True)
        def event(kind, **fields):
            with event_path.open('a') as f:
                f.write(json.dumps({'run': report['id'], 'kind': kind, 'at': time.monotonic()-t0, **fields})+'\n')
        event('start')
        if 'app' in shoot:
            app = start_app({**shoot['app'], 'timeout': min(shoot['app'].get('timeout',60), timeout)},
                            report_path.parent / 'app.log')
        if not source:
            from reshoot.journey import capture_inputs
            report['inputs']['render_state'] = capture_inputs(render_state, snapshot(path))
            report['inputs']['capture_state'] = report['inputs']['render_state']
            report['inputs']['fixtures'] = [{'source': describe(f), 'sha256': digest(f)} for f in shoot.get('inputs', [])]
        before = earlier(shoot, path)
        for name, cmd in plan:
            print('\n== ' + redact(name).replace(str(Path.cwd().resolve()) + os.sep, ''), flush=True)
            t = time.monotonic()
            event('step_start', index=len(report['steps']))
            remaining = timeout - (t - t0)
            if remaining <= 0:
                raise TimeoutError('run exceeded its timeout')
            try:
                code = execute(cmd, remaining, shoot.get('_root'), before, log)
            except subprocess.TimeoutExpired:
                report['steps'].append({'step': redact(name), 'ok': False, 'seconds': round(time.monotonic() - t, 1)})
                raise TimeoutError(f'{redact(name)} ran past the run\'s {timeout} s timeout') from None
            report['steps'].append({'step': redact(name), 'ok': code == 0,
                                    'seconds': round(time.monotonic() - t, 1)})
            event('step_end', index=len(report['steps'])-1, exit=code)
            if code:
                raise RuntimeError(f"{redact(name)} failed (exit {code})")
        if specs := shoot.get('screenshot'):
            from reshoot.screenshots import render
            rows = render(shoot['_run_dir'], specs, raw_config.get('take', []))
            event('screenshots', count=len(rows))
            if 'check' in shoot:
                shoot['check']['sources'] += [str(Path(shoot['_run_dir']) / row['path']) for row in rows
                                             if str(Path(shoot['_run_dir']) / row['path']) not in shoot['check']['sources']]
        if spec := shoot.get('tour'):
            from reshoot.tours import render
            tour = render(shoot['_run_dir'], spec, raw_config.get('take', []))
            event('tour', steps=len(tour['steps']))
            if 'check' in shoot:
                shoot['check']['sources'] += [str(Path(shoot['_run_dir']) / step['image']) for step in tour['steps']]
        if check := shoot.get('check'):
            print('\n== check', flush=True)
            review = Path(check.get('review', 'takes/review'))
            check_path = review / 'report.json'
            check_path.unlink(missing_ok=True)
            cmd = reshoot('check', *check.get('sources', []), *(['--ocr', check['ocr']] if 'ocr' in check else []), *(['--full'] if check.get('full') and not os.environ.get('RESHOOT_PREVIEW') else []), '--review', review, '--every', check.get('every', 3),
                          *[a for w in check.get('watch_for', []) for a in ('--watch-for', w)],
                          *([] if check.get('scan', True) else ['--no-scan']))
            text_paths = sorted({str(p) for p in report_path.parent.rglob('*') if p.suffix == '.srt' or p.name.endswith('.voice.json')})
            if (report_path.parent / 'screenshots.json').is_file():
                text_paths.append(str(report_path.parent / 'screenshots.json'))
            if (report_path.parent / 'tours.json').is_file():
                text_paths.append(str(report_path.parent / 'tours.json'))
            cmd += [arg for p in text_paths for arg in ('--text-file', p)]
            # Failed until the scan reports otherwise, so a scan cut off by the timeout never reads as skipped.
            report['scan_status'] = 'failed'
            try:
                code = execute(cmd, max(0.01, timeout - (time.monotonic() - t0)), shoot.get('_root'), out=log)
            except subprocess.TimeoutExpired:
                raise TimeoutError(f'the scan ran past the run\'s {timeout} s timeout') from None
            result = json.loads(check_path.read_text()) if check_path.exists() else {}
            report.update(review=str(review), scan_status=result.get('scan', {}).get('status', 'failed'),
                          review_status=result.get('review', 'pending'), unchecked=result.get('unchecked'),
                          flagged=result.get('flagged'))
            if code not in (0, 1) or result.get('status') != 'completed':
                raise RuntimeError(f'check failed (exit {code}); see its report')
        for src, dst in shoot.get('keep', {}).items():
            Path(dst).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
            report['kept'].append(describe(dst))
        report['ok'] = True
        event('completed')
    except (Exception, SystemExit, KeyboardInterrupt) as e:
        report['errors'].append(redact(str(e)) or type(e).__name__)
        report['failure_kind'] = 'reset' if isinstance(e, ResetError) else 'setup' if not report['steps'] else 'task'
        failure = 'run failed: ' + report['errors'][-1]
        interrupted = isinstance(e, KeyboardInterrupt)
    finally:
        muted.close()
        stop_app(app)
        report['seconds'] = round(time.monotonic() - t0, 1)
        from datetime import datetime, timezone
        report['finished_at'] = datetime.now(timezone.utc).isoformat(timespec='microseconds')
        from reshoot.artifacts import digest
        report['files'] = [{'path': str(f.relative_to(report_path.parent)), 'sha256': digest(f)}
                           for f in report_path.parent.rglob('*')
                           if f.is_file() and f.resolve().is_relative_to(report_path.parent.resolve())
                           and (f.suffix in ('.mp4', '.mov', '.gif', '.srt') or f.name.endswith(('.take.json', '.timeline.json', '.beats.json', '.events.json', '.voice.json', '.assets.json', '.captions.json', '.readability.json'))
                                or f.parent.name.endswith(('.evidence', '.resources')) or f.name.endswith(('.poster.png', '.failure.png'))
                                or f == report_path.parent / 'screenshots.json' or (f.parent == report_path.parent / 'screenshots' and f.suffix == '.png')
                                or f == report_path.parent / 'tours.json' or (f.is_relative_to(report_path.parent / 'tours') and f.suffix in ('.html', '.png')))]
        checks = []
        metadata_files = list(report_path.parent.rglob('*.take.json'))
        native_takes = sum(str(take.get('web', '')).endswith('.toml') for take in shoot.get('take', []))
        incomplete = len(metadata_files) < native_takes or any(
            not step['ok'] and step['step'].startswith('web ') for step in report['steps'])
        for metadata in metadata_files:
            try:
                result = json.loads(metadata.read_text())
                if result.get('status') == 'failed' and result.get('failure_kind'):
                    report['failure_kind'] = result['failure_kind']
                if result.get('failure'):
                    report.setdefault('repairs', []).append(result['failure'])
                incomplete = incomplete or result.get('status') != 'completed'
                if result.get('error') and result['error'] not in report['errors']:
                    report['errors'].append(result['error'])  # which beat failed, and why
                for beat in result.get('beats', []):
                    checks.extend(beat.get('expectations', []))
            except (OSError, ValueError, TypeError):
                report['errors'].append('unreadable take result metadata')
                report['ok'] = False
                checks.append({'status': 'failed'})
        report['expectations_status'] = 'failed' if any(x.get('status') == 'failed' for x in checks) else 'passed' if checks and not incomplete else 'unverified'
        report['expectations_count'] = len(checks)
        save(report, report_path)
    root = report_path.parent
    if failure or not report["ok"]:
        lines = [(failure or 'run failed').replace(str(Path.cwd().resolve()) + os.sep, ''), '  run folder     ' + shown(root)]
        lines += ['  failure image  ' + shown(p) for p in sorted(root.rglob('*.failure.png'))]
        for item in report.get('repairs', []):
            if item.get('candidates'):
                label = (item.get('candidate_labels') or [None])[0]
                lines.append('  suggested      ' + (redact(json.dumps(label)) + ' ' if label else '') + redact(json.dumps(item['candidates'][0])))
                lines.append('  use it         reshoot repair ' + shlex.quote(shown(root)) + ' --apply')
            lines.append('  choose control reshoot repair ' + shlex.quote(shown(root)) + ' --pick')
            lines.append('  or in studio   reshoot studio ' + shlex.quote(shown(path.parent)))
        if app is not None and (root / 'app.log').exists():
            lines.append('  app output     ' + shown(root / 'app.log'))
        if quiet:
            lines.append('  details        ' + shown(root / 'output.log'))
        raise (Interrupted if interrupted else SystemExit)('\n'.join(lines))
    from types import SimpleNamespace
    from reshoot import review
    preview = report.get('mode', 'final') != 'final'
    print(('' if quiet else '\n') + f"Done in {report['seconds']:.0f} s: {review.status(root, report)}.")
    for name in [] if quiet else review.exports(root, report):
        print(f"  {'tour' if name.endswith('.html') else 'PNG' if name.endswith('.png') else 'GIF' if name.endswith('.gif') else 'video':12} " + shown(root / name))
    if report['review_status'] == 'completed':
        return
    try:
        review.main(SimpleNamespace(run_path=str(root), previous=None, import_decisions=None, quiet=True))
    except Exception as e:  # the run has succeeded; a missing page must not fail it
        print('review page not written: ' + (redact(str(e)) or type(e).__name__))
        page = None
    else:
        page = root / 'review.html'
        if not quiet:
            print('  review page  ' + shown(page))
    if quiet:
        return
    if any(file['path'].endswith('.readability.json') for file in report['files']):
        print('  text sizes   reshoot frame check ' + shlex.quote(shown(root)))
    folder = shown(path.parent) or '.'
    finished = shlex.quote(shown(root))
    change = '  change it    reshoot studio ' + shlex.quote(folder)
    if view_size:
        print('\nRecording-view trial: the saved project and latest run are unchanged.\n'
              f'  use view     reshoot frame record --size {shlex.quote(view_size)} --project {shlex.quote(shown(path))}\n'
              f'  then         reshoot preview {shlex.quote(shown(path))}')
        return
    if preview:
        print(f'\nThis is a preview, smaller and quicker than a final. Watch it, then:\n'
              f'  record final reshoot run {shlex.quote(shown(a.config))}\n{change}')
        return
    from reshoot.check import load
    from reshoot.check import findings
    groups = findings(load(root / 'review' / 'flags.json', {}))
    print('\nNothing is accepted or shared yet. Watch it, then:')
    if groups:  # each finding is named when accepting, after looking at it
        print('  look first   reshoot review ' + finished + ' --serve, at what the scan flagged')
    print('  keep it      reshoot accept ' + finished + (' --flagged ' + ' '.join(groups) if groups else '') + ' --export docs/demo')
    print(change)


def redraw(take):
    """Draws a re-cut web take's captions again from its storyboard as it is now, and says which changed. A take
    recorded before reshoot drew captions afterwards keeps the ones it has."""
    from reshoot import captions, story
    if not str(take.get('web', '')).endswith('.toml'):
        return
    if not Path(take['out']).with_suffix('.captions.json').is_file():
        print(f'{Path(take["out"]).name} was recorded with its captions in the page, so they stay as they were; '
              'record a new run to change them.', flush=True)
        return
    changed = captions.draw(take['out'], story.load(take['web']), take['web'], quiet=True)
    print(f'Captions from the storyboard as it is now: {", ".join(changed)} changed.' if changed else
          'Captions from the storyboard as it is now; none changed.', flush=True)


def recut(a):
    """Edit and scan an earlier run's takes again, into a new run, without starting the app or recording: for a
    change to edit.toml, such as cards, music, a frame or the exports, or to a storyboard's caption words and
    [caption] look. The new run keeps that recording's result checks."""
    from reshoot.review import read
    source_root, source_report = read(a.run_path)
    if source_report.get('mode') == 'view-preview':
        raise ValueError('Save the tried recording view and record the project before re-cutting.')
    if source_report.get('record'):
        raise ValueError('this is a run record without its media; re-cut the run itself, under takes/runs/')
    if not source_report.get('ok'):
        raise ValueError(f'run {source_report["id"]} failed, so there is nothing to re-cut: record a new run')
    config = Path(a.config) if a.config else source_root.parent.parent.parent / 'reshoot.toml'
    if not config.is_file():
        raise ValueError(f'no {describe(config)}: name the project with --config')
    from reshoot.artifacts import digest
    stories = {s['sha256'] for s in source_report.get('inputs', {}).get('stories', [])}
    from reshoot.config import read as read_config
    shoot, folder = read_config(config)
    now = {digest(folder / t[k]) for t in shoot.get('take', []) for k in ('web', 'tape') if k in t and (folder / t[k]).is_file()}
    if stories and now != stories:
        print(f'The storyboard changed since run {source_report["id"]} was recorded. This re-cut uses that recording, '
              'with its actions, waits and holds as they were, and draws its captions again; record a new run to '
              'see any other change.', flush=True)
    print(f'Re-cutting the takes of run {source_report["id"]}; nothing is recorded.', flush=True)
    previous = os.environ.get('RESHOOT_PREVIEW')
    try:
        return main(type('Args', (), {'config': str(config), 'full': a.full, 'source': (source_root, source_report)})())
    finally:
        if previous is None:
            os.environ.pop('RESHOOT_PREVIEW', None)
        else:
            os.environ['RESHOOT_PREVIEW'] = previous


def shown(path):
    """A path as short as it can be from here."""
    path = Path(path)
    try:
        return str(path.resolve().relative_to(Path.cwd().resolve()))
    except ValueError:
        return str(path)


def preview(a):
    previous = os.environ.get('RESHOOT_PREVIEW')
    before = os.environ.get('RESHOOT_FROM_BEAT')
    if getattr(a, 'from_beat', None):
        os.environ['RESHOOT_FROM_BEAT'] = a.from_beat
    try:
        from reshoot.config import read
        shoot, _ = read(a.config)
        # VHS keeps its configured dimensions. Preserve matching web dimensions
        # for mixed takes while retaining the preview encoder and report mode.
        os.environ['RESHOOT_PREVIEW'] = 'native-size' if any('tape' in take for take in shoot.get('take', [])) else '1'
        return main(a)
    finally:
        if before is None:
            os.environ.pop('RESHOOT_FROM_BEAT', None)
        else:
            os.environ['RESHOOT_FROM_BEAT'] = before
        if previous is None:
            os.environ.pop('RESHOOT_PREVIEW', None)
        else:
            os.environ['RESHOOT_PREVIEW'] = previous
