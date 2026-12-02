"""Export a bounded synchronous Playwright task as a normal checked storyboard."""
import hashlib
import runpy
from contextlib import contextmanager
from pathlib import Path
from reshoot import story
from reshoot.workspace import quote


class Locator:
    def __init__(self, demo, target):
        self.demo, self.target = demo, target

    def click(self): self.demo.action('click', self.target)
    def hover(self): self.demo.action('hover', self.target)
    def fill(self, text): self.demo.action('type', self.target, text=text, clear=True)
    def press(self, key): self.demo.action('key', self.target, key=key)
    def check(self): self.demo.action('check', self.target, checked=True)
    def uncheck(self): self.demo.action('check', self.target, checked=False)
    def set_input_files(self, file):
        if Path(file).is_absolute() or '..' in Path(file).parts:
            raise ValueError('Adapter uploads use portable demo files inside the storyboard folder.')
        self.demo.action('upload', self.target, file=str(file))

    def select_option(self, *, label):
        self.demo.action('select', self.target, **({'options': label} if isinstance(label, list) else {'option': label}))

    def __getattr__(self, name):
        raise ValueError(f'The Playwright adapter does not support locator.{name}. Use the supported explicit task subset; no output was replaced.')


class Assertions:
    def __init__(self, locator): self.locator = locator
    def check(self, kind, **values):
        self.locator.demo.add('expect', {'type': kind, 'target': self.locator.target, **values})
    def to_contain_text(self, text): self.check('text', contains=text)
    def to_have_count(self, count): self.check('count', count=count)
    def to_be_visible(self): self.check('visible')
    def to_have_value(self, value): self.check('value', value=value)
    def to_be_checked(self, *, checked=True): self.check('checked', checked=checked)

    def __getattr__(self, name):
        raise ValueError(f'The Playwright adapter does not support expect.{name}. Declare one of the supported result checks.')


class Task:
    def __init__(self): self.beats, self.active, self.url = [], None, None

    @contextmanager
    def step(self, ident, *, purpose, caption=None, hold=1):
        if self.active is not None or len(self.beats) >= 100:
            raise ValueError('Use at most 100 non-nested explicit steps.')
        beat = {'id': ident, 'purpose': purpose, 'hold': hold}
        if caption is not None: beat['caption'] = caption
        self.beats.append(beat); self.active = beat
        try: yield
        finally: self.active = None

    def add(self, section, entry):
        if self.active is None:
            raise ValueError('Put every action and result check inside a named step.')
        if section == 'action' and self.active.get('expect'):
            raise ValueError('A step checks its final result. Start another named step before the next action.')
        if sum(len(row.get(key, [])) for row in self.beats for key in ('action', 'expect')) >= 500:
            raise ValueError('The adapter supports at most 500 actions and checks.')
        self.active.setdefault(section, []).append(entry)

    def action(self, kind, target, **values): self.add('action', {'type': kind, 'target': target, **values})
    def locator(self, css): return Locator(self, {'css': css})
    def get_by_test_id(self, name): return Locator(self, {'test_id': name})
    def get_by_role(self, role, *, name=None, exact=None):
        # Playwright matches part of a name unless told otherwise; reshoot always matches the whole name.
        if name is not None and exact is not True: raise ValueError('Pass exact=True with a role name: reshoot matches the whole accessible name.')
        return Locator(self, {'role': role, **({'name': name} if name is not None else {})})
    def goto(self, url):
        if self.url is None and self.active is None: self.url = url
        else: self.add('action', {'type': 'navigate', 'url': url})
    def __getattr__(self, name):
        raise ValueError(f'The Playwright adapter does not support page.{name}. Keep this task explicit and synchronous.')


def export(source, destination, *, size='960x540@1.5'):
    source, destination = Path(source).resolve(), Path(destination).resolve()
    if source == destination or destination.exists():
        raise ValueError('Choose a new storyboard output; existing files are kept.')
    module = runpy.run_path(str(source))
    function = module.get('demo')
    if not callable(function): raise ValueError('Define demo(page, expect, step) in the trusted task file.')
    import inspect
    if inspect.iscoroutinefunction(function): raise ValueError('The first adapter supports synchronous tasks only.')
    task = Task()
    try:
        function(task, Assertions, task.step)
    except TypeError as error:  # an argument the adapter does not take, such as timeout= or a positional option
        raise ValueError(f'The Playwright adapter does not support this call: {error}. Use only the documented arguments; no output was written.') from None
    if not task.url or not task.beats or not any(beat.get('expect') for beat in task.beats):
        raise ValueError('Start with page.goto(URL), name the steps and declare at least one result check.')
    lines = [f'# Playwright task SHA-256: {hashlib.sha256(source.read_bytes()).hexdigest()}',
             'schema_version = 1', 'url = ' + quote(task.url), 'size = ' + quote(size)]
    for beat in task.beats:
        lines += ['', '[[beat]]', *[key + ' = ' + quote(value) for key, value in beat.items() if key not in ('action', 'expect')]]
        for section in ('action', 'expect'):
            for entry in beat.get(section, []):
                lines += ['[[beat.' + section + ']]', *[key + ' = ' + quote(value) for key, value in entry.items()]]
    text = '\n'.join(lines) + '\n'
    # Validate before writing. No footage or assertions are claimed as verified by export.
    import tempfile
    with tempfile.TemporaryDirectory(prefix='reshoot-bridge-') as folder:
        trial = Path(folder) / 'story.toml'; trial.write_text(text); story.load(trial)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open('x') as output: output.write(text)
    return task.beats


def main(args):
    beats = export(args.source, args.out, size=args.size)
    print(f'Wrote {len(beats)} explicit steps to {args.out}. These checks have not run. Add this story to a project and record a fresh preview.')
    return 0
