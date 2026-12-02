"""Private demo authentication state and environment references, never exported credentials."""
import json
import os
import re
from pathlib import Path
from urllib.parse import urlsplit


def variable(name):
    if not isinstance(name, str) or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', name):
        raise ValueError('A demo credential needs an environment variable name.')
    return name


def environment(name):
    variable(name)
    value = os.environ.get(name)
    if not value:
        raise ValueError(f'Demo authentication needs {name}. Set it for the demo account, then run again.')
    return value


def validate(spec):
    if not isinstance(spec, dict) or set(spec) - {'state', 'headers', 'local_storage'}:
        raise ValueError('auth takes state, headers and local_storage.')
    if 'state' in spec:
        name = spec['state']
        if not isinstance(name, str) or Path(name).is_absolute() or '..' in Path(name).parts or not name.startswith('.auth/'):
            raise ValueError('Demo login state must be a local file under .auth/, such as .auth/demo.json.')
    for key in ('headers', 'local_storage'):
        rows = spec.get(key, {})
        if not isinstance(rows, dict) or len(rows) > 32:
            raise ValueError(f'auth.{key} needs at most 32 named environment references.')
        for name, value in rows.items():
            if not isinstance(name, str) or not name or len(name) > 200:
                raise ValueError(f'auth.{key} needs nonempty names of at most 200 characters.')
            if key == 'headers' and not re.fullmatch(r'[A-Za-z0-9-]+', name):
                raise ValueError('Authentication header names use letters, digits and hyphens.')
            if not isinstance(value, dict) or set(value) != {'env'}:
                raise ValueError(f'auth.{key} values use {{env = "DEMO_VARIABLE"}}; do not save credentials in the story.')
            variable(value['env'])


def state_path(root, name):
    validate({'state': name})
    root = Path(root).resolve()
    target = (root / name).resolve()
    if not target.is_relative_to(root / '.auth'):
        raise ValueError('Demo authentication state must stay inside this project\'s .auth folder.')
    return target


def context_options(board, root):
    spec = board.get('auth', {})
    validate(spec)
    for ref in spec.get('local_storage', {}).values():
        environment(ref['env'])
    result = {}
    if 'state' in spec:
        path = state_path(root, spec['state'])
        if not path.is_file():
            raise ValueError('Demo login state is missing. Run reshoot auth login --project PROJECT, then try again.')
        if path.stat().st_size > 2 * 1024 * 1024:
            raise ValueError('Demo login state exceeds 2 MB. Save a fresh demo login.')
        try:
            data = json.loads(path.read_text())
            if not isinstance(data, dict) or not isinstance(data.get('cookies', []), list) or not isinstance(data.get('origins', []), list):
                raise ValueError()
        except (ValueError, OSError):
            raise ValueError('Demo login state is unreadable. Save a fresh demo login.') from None
        result['storage_state'] = data
    for ref in spec.get('headers', {}).values():
        environment(ref['env'])
    return result



def origin_for(url):
    parts = urlsplit(url)
    if parts.scheme not in ('http', 'https') or not parts.hostname:
        return None
    host = parts.hostname.lower()
    if ':' in host:
        import ipaddress
        host = '[' + ipaddress.ip_address(host).compressed + ']'
    else:
        host = host.encode('idna').decode()
    port = parts.port
    return parts.scheme + '://' + host + (':' + str(port) if port and port != {'http': 80, 'https': 443}[parts.scheme] else '')

async def initialize(context, board, url):
    values = {name: environment(ref['env']) for name, ref in board.get('auth', {}).get('local_storage', {}).items()}
    headers = {name: environment(ref['env']) for name, ref in board.get('auth', {}).get('headers', {}).items()}
    if values or headers:
        origin = origin_for(url)
        if origin is None:
            raise ValueError('Demo environment authentication needs an http:// or https:// app URL.')
    if headers:
        async def authorized(route):
            if origin_for(route.request.url) == origin:
                await route.continue_(headers={**route.request.headers, **headers})
            else:
                await route.continue_()
        await context.route('**/*', authorized)
    if values:
        await context.add_init_script('''(() => {
          const data = ''' + json.dumps({'origin': origin, 'values': values}) + ''';
          if (location.origin === data.origin) for (const [key, value] of Object.entries(data.values)) localStorage.setItem(key, value);
        })();''')


def references(board):
    names = {value['env'] for key in ('headers', 'local_storage')
             for value in board.get('auth', {}).get(key, {}).values()}
    names.update(action['text_env'] for beat in board.get('beat', []) for action in beat.get('action', []) if 'text_env' in action)
    names.update(action['text_env'] for action in board.get('setup', []) if 'text_env' in action)
    return names


def public_error(text, board):
    values = sorted({os.environ[name] for name in references(board) if os.environ.get(name)}, key=len, reverse=True)
    # A long value is hidden wherever it appears. A short one, such as "1" or "demo", only where it stands alone, so
    # ordinary words and numbers stay readable. One pass, so a value is never found inside the placeholder.
    patterns = [re.escape(value) if len(value) >= 8 else r'(?<![A-Za-z0-9])' + re.escape(value) + r'(?![A-Za-z0-9])' for value in values]
    return re.sub('|'.join(patterns), '[demo credential]', text) if patterns else text


def login(args):
    """Interactive fresh-profile login. No existing personal browser is reused."""
    import sys
    from playwright.sync_api import sync_playwright
    from reshoot import story, web, workflow
    from reshoot.workspace import block, put, read_lines, save_many
    if not sys.stdin.isatty():
        raise ValueError('Demo login waits for a person. Run reshoot auth login in an interactive terminal.')
    config, folder, take = workflow.project(args.project)
    path = (folder / take['web']).resolve()
    board = story.load(path)
    target = state_path(path.parent, args.state)
    original = path.read_bytes()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=web.find_chrome(), headless=False)
        try:
            context = browser.new_context()
            page = context.new_page()
            page.goto(board['url'], timeout=30000)
            input('Sign in with the synthetic demo account in the fresh browser. Press Enter here to save, or Ctrl-C to cancel: ')
            state = context.storage_state()
        finally:
            browser.close()
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    import tempfile
    with tempfile.NamedTemporaryFile(mode='w', dir=target.parent, prefix='.login-', delete=False) as output:
        json.dump(state, output)
        temp = Path(output.name)
    try:
        temp.replace(target)
    finally:
        temp.unlink(missing_ok=True)
    target.chmod(0o600)
    lines = read_lines(path)
    span = block(lines, '[auth]')
    if span is None:
        lines += ['\n[auth]\n']
        span = (len(lines), len(lines))
    put(lines, span, 'state', args.state)
    ignore = path.parent / '.gitignore'
    previous_ignore = ignore.read_bytes() if ignore.exists() else None
    text = previous_ignore.decode() if previous_ignore is not None else ''
    if '/.auth/' not in text.splitlines():
        text = text.rstrip('\n') + '\n/.auth/\n'
    save_many({path: (''.join(lines), story.load), ignore: (text, lambda _: None)},
              {path: original, ignore: previous_ignore})
    print('Saved private demo login under .auth/. Add an initial-state check, then run reshoot preflight.')
    return 0
