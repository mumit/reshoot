"""Build a local, ad-hoc signed Mac prototype. No publishing or notarization."""
import argparse
import hashlib
import json
import os
import platform
import plistlib
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def run(*command):
    return subprocess.run(list(map(str, command)), check=True, capture_output=True, text=True).stdout


def tools(resources):
    binaries, libraries = resources / 'bin', resources / 'lib'
    binaries.mkdir(); libraries.mkdir()
    queue, seen = [], {}
    for name in ('ffmpeg', 'ffprobe'):
        source = shutil.which(name)
        if not source: raise ValueError(f'{name} must be installed on the build Mac.')
        target = binaries / name; shutil.copy2(source, target)
        queue.append((Path(source).resolve(), target))
    while queue:
        source, target = queue.pop(0)
        for line in run('otool', '-L', source).splitlines()[1:]:
            dependency = line.strip().split(' (compatibility')[0]
            if dependency.startswith(('/System/', '/usr/lib/')): continue
            if not dependency.startswith('/'):
                raise ValueError(f'The prototype bundler needs an explicit dependency path: {dependency} in {source}')
            original = Path(dependency).resolve(); name = Path(dependency).name
            if name in seen and seen[name] != original: raise ValueError('Encoding library names collide: ' + name)
            if name not in seen:
                seen[name] = original; copied = libraries / name; shutil.copy2(original, copied)
                run('install_name_tool', '-id', '@loader_path/' + name, copied)
                queue.append((original, copied))
            replacement = '@loader_path/' + ('../lib/' if target.parent == binaries else '') + name
            run('install_name_tool', '-change', dependency, replacement, target)
    for target in [*libraries.iterdir(), *binaries.iterdir()]: run('codesign', '--force', '--sign', '-', target)
    return {name: str(path) for name, path in seen.items()}


def build(output):
    if platform.system() != 'Darwin': raise ValueError('Build the Mac prototype on macOS.')
    output = Path(output).resolve()
    if output.exists(): raise ValueError('Choose a new .app output. Existing builds are kept.')
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix='.mac-build-') as temporary:
        stage = Path(temporary) / 'Reshoot.app'
        contents, resources = stage / 'Contents', stage / 'Contents/Resources'
        macos = contents / 'MacOS'; macos.mkdir(parents=True); resources.mkdir()
        run('swiftc', ROOT / 'packaging/macos/App.swift', '-o', macos / 'Reshoot', '-framework', 'AppKit', '-framework', 'WebKit')
        # Copy the standalone runtime's interpreter and stdlib, not development
        # profiles, global site packages or a developer's virtual environment.
        base = Path(sys.base_prefix)
        runtime = resources / 'python'; (runtime / 'bin').mkdir(parents=True); (runtime / 'lib').mkdir()
        interpreter = base / 'bin' / f'python{sys.version_info.major}.{sys.version_info.minor}'
        shutil.copy2(interpreter, runtime / 'bin/python3')
        (runtime / 'bin' / f'python{sys.version_info.major}.{sys.version_info.minor}').symlink_to('python3')
        for library in (base / 'lib').glob('*.dylib'): shutil.copy2(library, runtime / 'lib' / library.name)
        stdlib = f'python{sys.version_info.major}.{sys.version_info.minor}'
        shutil.copytree(base / 'lib' / stdlib, runtime / 'lib' / stdlib, ignore=shutil.ignore_patterns('site-packages', '__pycache__', 'test', 'tests'))
        wheels = Path(temporary) / 'wheels'
        run('uv', 'build', '--wheel', '--out-dir', wheels, ROOT)
        wheel = next(wheels.glob('*.whl'))
        run('uv', 'pip', 'install', '--python', sys.executable, '--target', resources / 'site', str(wheel) + '[browser]')
        from reshoot.web import managed_chrome
        chromium = Path(managed_chrome())
        if not chromium.is_file(): raise ValueError('Install the pinned Chromium before building: python -m playwright install chromium')
        browser = resources / 'browser'; browser.mkdir()
        shutil.copytree(chromium.parents[2], browser / 'Chromium.app', symlinks=True)
        libraries = tools(resources)
        shutil.copy2(ROOT / 'LICENSE', resources / 'RESHOOT-LICENSE')
        plist = {'CFBundleIdentifier': 'dev.reshoot.prototype', 'CFBundleExecutable': 'Reshoot', 'CFBundleName': 'Reshoot',
                 'CFBundlePackageType': 'APPL', 'CFBundleShortVersionString': tomllib.loads((ROOT / 'pyproject.toml').read_text())['project']['version'], 'LSMinimumSystemVersion': platform.mac_ver()[0],
                 'NSHighResolutionCapable': True, 'NSAppTransportSecurity': {'NSAllowsLocalNetworking': True}}
        with (contents / 'Info.plist').open('wb') as file: plistlib.dump(plist, file)
        from email.parser import Parser
        dependencies = {}
        for file in (resources / 'site').glob('*.dist-info/METADATA'):
            package = Parser().parsestr(file.read_text())
            dependencies[package['Name']] = package['Version']
        from reshoot.run import repository_inputs
        metadata = {'kind': 'local-mac-prototype', 'architecture': platform.machine(), 'macos': platform.mac_ver()[0], 'python': sys.version,
                    'browser': chromium.parents[2].name, 'browser_executable': 'browser/Chromium.app/Contents/MacOS/' + chromium.name, 'encoding_libraries': libraries,
                    'wheel_sha256': hashlib.sha256(wheel.read_bytes()).hexdigest(),
                    'engine_source': repository_inputs(ROOT), 'dependencies': dependencies,
                    'scope': 'Local ad-hoc prototype. No clean-machine, signing identity, notarization or redistribution validation.'}
        (resources / 'build.json').write_text(json.dumps(metadata, indent=2))
        run('codesign', '--force', '--deep', '--sign', '-', stage)
        # Run from its bundled interpreter and site directory, with a Finder-like
        # PATH, before moving the artifact to prove it owns the basic tools.
        env = {**os.environ, 'PYTHONHOME': str(runtime), 'PYTHONPATH': str(resources / 'site'),
               'PATH': str(resources / 'bin') + ':' + str(runtime / 'bin') + ':/usr/bin:/bin',
               'RESHOOT_CHROME': str(browser / 'Chromium.app/Contents/MacOS' / chromium.name), 'RESHOOT_NO_GIT': '1'}
        doctor = subprocess.run([str(runtime / 'bin/python3'), '-m', 'reshoot.cli', 'doctor', '--probe', '--json'], env=env, capture_output=True, text=True)
        (resources / 'build-doctor.json').write_text(doctor.stdout)
        if doctor.returncode:
            raise RuntimeError('Bundled doctor failed:\n' + doctor.stderr + '\n' + doctor.stdout)
        stage.rename(output)
    print(output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, help='new local .app path')
    build(parser.parse_args().out)
