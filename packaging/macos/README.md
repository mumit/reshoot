# Mac application prototype

This local prototype embeds the existing Studio in WKWebView. It opens one
project per session, remembers it for reopening, provides an Open dialog and a
new synthetic notes example, and saves downloads through the Mac save dialog.
Closing the app interrupts its owned engine and cancels its Studio job. The
project, CLI and CI formats stay the same.

Build on an Apple Silicon Mac with Xcode command-line tools, uv, the source
browser extra, a standalone Python 3.12 runtime and ffmpeg/ffprobe:

```bash
uv sync --locked --inexact --extra browser
uv run python -m playwright install chromium
uv run python packaging/macos/build.py --out takes/Reshoot.app
open takes/Reshoot.app
```

The build targets the current architecture and macOS version.
The output contains the Python interpreter and standard library, installed engine
and browser dependencies, the pinned recording Chromium, ffmpeg/ffprobe and their
non-system dynamic libraries. Python/encoding tools are resolved inside the app.
Voice model downloads and VHS are outside this prototype. It does not start a
personal browser profile. The engine uses loopback with Studio's per-session
address. External links open in the default browser. Local Git metadata is
skipped to avoid invoking a developer-tools installer on a Mac without Git.

The build refuses existing outputs and unresolved encoding-library references,
runs the bundled synthetic doctor probes, and records dependency details in
`Contents/Resources/build.json`, including the engine wheel hash, source revision
and installed dependency versions. It uses ad-hoc signing for local evaluation.
There is no publishing, signed release, notarization or DMG creation in this
script. Redistribution and clean-machine installation are unvalidated.

Validate the prototype by moving the `.app` to another directory, launching with
a Finder-like PATH and isolated HOME, opening the notes project, editing a
caption, updating the preview, playing the MP4/GIF, downloading the exact output,
quitting and reopening. Check that no managed browser, app server or rendering
job survives exit, including Force Quit during an update. Then repeat on a separate Mac without development tools.
The local relocation test is useful evidence but does not replace that final
clean-machine check.

For a scripted synthetic smoke launch:

```bash
takes/Reshoot.app/Contents/MacOS/Reshoot --project /absolute/path/to/notes-demo
```
