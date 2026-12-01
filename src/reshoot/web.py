"""Records a web page acting out a storyboard, in headless Chrome, so nothing but the page is ever captured.

A storyboard is a Python file with BEATS, a list of (name, JavaScript, seconds to hold afterwards). The JavaScript runs
in the page as the body of an async function, with __demo (overlay.js) for the cursor, typing and captions. A
storyboard may also set:

    URL     the page to open, if not given on the command line
    SIZE    "1280x720@1.5": CSS width x height @ device pixel ratio
    THEME   "dark" or "light", for prefers-color-scheme
    MOBILE  True for a phone layout (touch, mobile viewport)
    SETUP   beats to run before recording, in the same form as BEATS: logging in with a demo account, clearing
            what the last take left behind
    WARM    views (#hashes or URLs) to open before recording, so their data, map tiles and images are loaded
    SETTLE  seconds to wait after the page opens, for fonts and the first images (default 4)
    ASSETS  parts of URLs to list, such as ["/uploads/"]; by default every image and media file the page loads
    ZOOM    True to zoom in on clicks and typing (see zoom.py for the settings)
    BLUR    selectors to blur on every page for the whole take, such as [".avatar", "#account-email"]
    VOICE   a voiceover: {beat name: words to say as it starts}, with VOICE_ENGINE to choose the voice (voice.py)

Every frame Chrome paints is kept with its time, and ffmpeg turns them into a steady 60 fps video. Next to OUT.mp4 it
writes OUT.assets.json (every image and media URL the page loaded, to check before sharing), OUT.beats.json (when
each beat starts in the video) and OUT.events.json (each action and caption, with where and when).
"""
import asyncio, base64, functools, json, os, platform, runpy, shutil, socket, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
MAC_CHROMES = ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
               "/Applications/Chromium.app/Contents/MacOS/Chromium"]
OTHER_CHROMES = ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser"]


def find_chrome():
    """Chrome or Chromium: $RESHOOT_CHROME if set, or the usual places."""
    if os.environ.get("RESHOOT_CHROME"):
        return os.environ["RESHOOT_CHROME"]
    selection = os.environ.get('RESHOOT_BROWSER', 'system')
    if selection not in ('system', 'playwright'):
        raise SystemExit('RESHOOT_BROWSER must be system or playwright.')
    if selection == 'playwright':
        path = managed_chrome()
        if not Path(path).is_file():
            raise SystemExit('The pinned browser is missing. In this Python environment run python -m playwright install chromium, then restart reshoot.')
        return path
    for c in MAC_CHROMES if platform.system() == "Darwin" else []:
        if Path(c).exists():
            return c
    for c in OTHER_CHROMES:
        if shutil.which(c):
            return shutil.which(c)
    raise SystemExit("can't find Chrome or Chromium: install one, or set RESHOOT_CHROME to its path")


@functools.lru_cache(maxsize=1)
def managed_chrome():
    # Resolve through Playwright's public API in a short child process: callers
    # may already have an asyncio loop, where its sync context cannot be opened.
    code = 'from playwright.sync_api import sync_playwright\nwith sync_playwright() as p: print(p.chromium.executable_path)'
    try:
        result = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, timeout=15, check=True)
    except (OSError, subprocess.SubprocessError):
        raise SystemExit('Pinned browser support needs the browser extra. Install reshoot[browser], then python -m playwright install chromium in the same environment.') from None
    return result.stdout.strip()


def chrome_flags():
    """Extra flags: $RESHOOT_CHROME_FLAGS, and --no-sandbox as root (in a container), where Chrome won't start
    without it."""
    flags = os.environ.get("RESHOOT_CHROME_FLAGS", "").split()
    if hasattr(os, "geteuid") and os.geteuid() == 0 and "--no-sandbox" not in flags:
        flags.append("--no-sandbox")
    return flags


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Page:
    def __init__(self, ws, frames, assets=()):
        self.ws, self.n, self.waiting, self.frames, self.errors, self.assets = ws, 0, {}, frames, [], set()
        self.want = list(assets)
        self.beats = {}  # name: when the beat started (seconds since epoch, like the frames)
        self.events = []  # (when, what the page reported): actions and captions, for zooming afterwards
        self.calls = []  # (when, what) from other bindings, such as the recorder's
        self.clock = None  # this clock minus Chrome's, for frame times
        self.loaded = asyncio.Event()  # cleared when the tab starts loading a new page, set when it's loaded
        self.loaded.set()

    async def read(self):
        import websockets
        try:
            await self._read()
        except websockets.ConnectionClosed:
            pass
        finally:
            for pending in self.waiting.values():
                if not pending.done():
                    pending.set_exception(RuntimeError('browser connection closed'))
            self.waiting.clear()

    async def _read(self):
        async for raw in self.ws:
            m = json.loads(raw)
            if "id" in m and m["id"] in self.waiting:
                self.waiting.pop(m["id"]).set_result(m)
            elif m.get("method") == "Page.screencastFrame":
                p = m["params"]
                # Chrome's frame times are precise about the gaps between frames, but they're on its own clock. The
                # beats and the end of recording are timed here, so Chrome's times are moved onto this clock,
                # matched at the first frame. Both clocks stop while the computer sleeps (time.monotonic, not
                # time.time), so a take that spans a sleep doesn't gain the sleep as a frozen frame.
                if self.clock is None:
                    self.clock = time.monotonic() - p["metadata"]["timestamp"]
                self.frames.append((p["metadata"]["timestamp"] + self.clock, base64.b64decode(p["data"])))
                await self.ws.send(json.dumps(dict(id=0, method="Page.screencastFrameAck", params=dict(sessionId=p["sessionId"]))))
            elif m.get("method") == "Network.requestWillBeSent":  # what the video can show
                url, kind = m["params"]["request"]["url"], m["params"].get("type")
                if url.startswith("data:"):
                    continue
                if any(w in url for w in self.want) if self.want else kind in ("Image", "Media"):
                    self.assets.add(url)
            elif m.get("method") == "Page.frameStartedLoading" and "parentId" not in m["params"].get("frame", {}):
                self.loaded.clear()
            elif m.get("method") == "Page.frameStartedNavigating" and m["params"].get("navigationType") != "sameDocument":
                self.loaded.clear()
            elif m.get("method") == "Page.windowOpen":
                self.calls.append((time.monotonic(), {'kind': 'unsupported-tab',
                    'message': 'This action opens another tab or popup. Keep this draft and use a supported single-page task; popup ownership is not recorded.'}))
            elif m.get("method") == "Runtime.bindingCalled":
                p = m["params"]
                (self.events if p["name"] == "__reshoot" else self.calls).append((time.monotonic(), json.loads(p["payload"])))
            elif m.get("method") == "Page.loadEventFired":
                self.loaded.set()
            elif m.get("method") == "Runtime.exceptionThrown":
                d = m["params"]["exceptionDetails"]
                self.errors.append(d.get("exception", {}).get("description", d.get("text")))

    async def cmd(self, method, **params):
        self.n += 1
        request_id = self.n
        fut = asyncio.get_running_loop().create_future()
        self.waiting[request_id] = fut
        await self.ws.send(json.dumps(dict(id=self.n, method=method, params=params)))
        try:
            m = await asyncio.wait_for(fut, 30)
        finally:
            self.waiting.pop(request_id, None)
        if "error" in m:
            raise RuntimeError(f"{method}: {m['error']}")
        return m.get("result", {})

    async def run(self, js):
        try:
            r = await self.cmd("Runtime.evaluate", expression=f"(async () => {{ {js}\n }})()", awaitPromise=True,
                               returnByValue=True)
        except RuntimeError as e:  # the beat clicked a link and its page went away: that's fine
            if "destroyed" in str(e) or "navigated" in str(e):
                return None
            raise
        if "exceptionDetails" in r:
            d = r["exceptionDetails"]
            raise RuntimeError(d.get("exception", {}).get("description") or d.get("text", "the step failed"))
        return r.get("result", {}).get("value")

    async def go(self, view):
        """Opens a #hash in the same page, or a URL."""
        if view.startswith("#"):
            await self.cmd("Runtime.evaluate", expression=f"location.hash = {json.dumps(view)}")
        else:
            await self.cmd("Page.navigate", url=view)


async def play(page, beats, quiet=False, need=None):
    """Runs beats: each one's JavaScript, then a wait for any page it opened, then its hold. need is the least time a
    beat takes, {name: seconds}, such as how long its voiceover line lasts."""
    need = need or {}
    for name, js, hold in beats:
        t = page.beats[name] = time.monotonic()
        if js:
            try:
                await asyncio.wait_for(page.run(js), 60)
            except (RuntimeError, TimeoutError) as e:
                raise SystemExit(f"beat {name!r} failed: {e}") from None
            await asyncio.sleep(0.05)
            try:  # a beat that opened a new page: the hold starts once it's loaded
                await asyncio.wait_for(page.loaded.wait(), 20)
            except TimeoutError:
                raise RuntimeError(f"page opened by beat {name!r} did not load within 20 s")
        await asyncio.sleep(max(hold, need.get(name, 0) - (time.monotonic() - t)))
        if not quiet:
            print(f"  {name:22} {time.monotonic() - t:5.1f}s", flush=True)


def start_chrome(w, h, headless=True):
    """Starts Chrome with a fresh, empty profile; returns (process, profile folder, the tab's DevTools address)."""
    port, profile = free_port(), tempfile.mkdtemp(prefix="reshoot-")
    chrome = subprocess.Popen([find_chrome(), *(["--headless", "--hide-scrollbars"] if headless else []),
                               "--force-color-profile=srgb", "--mute-audio", "--no-first-run",
                               "--no-default-browser-check", *chrome_flags(), f"--remote-debugging-port={port}",
                               f"--user-data-dir={profile}", f"--window-size={w},{h}", "about:blank"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(150):
        try:
            tabs = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json"))
            if any(t["type"] == "page" for t in tabs):
                return chrome, profile, next(t for t in tabs if t["type"] == "page")["webSocketDebuggerUrl"]
        except OSError:
            pass
        time.sleep(0.1)
    stop_chrome(chrome, profile)
    raise SystemExit("Chrome didn't start (or has no tab to drive)")


def stop_chrome(chrome, profile):
    chrome.kill(); chrome.wait()
    shutil.rmtree(profile, ignore_errors=True)


async def record(beats, url, w, h, dpr, frames, theme="dark", warm=(), mobile=False, settle=4, assets=(), setup=(),
                 post_captions=False, blur=(), need=None, from_beat=None):
    import websockets
    chrome, profile, ws_url = start_chrome(w, h)
    try:
        async with websockets.connect(ws_url, max_size=200_000_000) as ws:
            page = Page(ws, frames, assets)
            reader = asyncio.create_task(page.read())
            await page.cmd("Page.enable"); await page.cmd("Runtime.enable"); await page.cmd("Network.enable")
            # The window can't go below 500 px wide; the device metrics can, so phone sizes come out right.
            await page.cmd("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=dpr, mobile=mobile)
            if mobile:
                await page.cmd("Emulation.setTouchEmulationEnabled", enabled=True, maxTouchPoints=5)
            await page.cmd("Emulation.setEmulatedMedia", features=[dict(name="prefers-color-scheme", value=theme)])
            # In every document the tab loads, so the overlay is there after a full page load too.
            await page.cmd("Runtime.addBinding", name="__reshoot")
            if post_captions:
                await page.cmd("Page.addScriptToEvaluateOnNewDocument", source="window.__reshootPostCaptions = true")
            if blur:
                await page.cmd("Page.addScriptToEvaluateOnNewDocument", source=f"window.__reshootBlur = {json.dumps(list(blur))}")
            await page.cmd("Page.addScriptToEvaluateOnNewDocument", source=(HERE / "overlay.js").read_text())
            await page.cmd("Page.navigate", url=url)
            await asyncio.sleep(settle)
            await page.run("await document.fonts.ready")
            if setup:
                print("  setup (not recorded)")
                await play(page, setup, quiet=True)
                page.beats.clear()
            for view in warm:
                await page.go(view)
                await asyncio.sleep(4)
            if setup or any(not v.startswith("#") for v in warm):  # back to the start page
                await page.go(url)
                await asyncio.sleep(settle)
            elif warm:
                await page.cmd("Runtime.evaluate", expression="location.hash = ''; scrollTo(0, 0)")
                await asyncio.sleep(2)
            got = await page.run("return [typeof __demo, innerWidth]")
            if got[0] != "object":
                raise RuntimeError("the overlay didn't load: " + ("; ".join(page.errors) or "no page errors"))
            if got[1] != w:
                print(f"  note: the page is {got[1]} px wide, not {w}")
            if from_beat:
                names = [name for name, _, _ in beats]
                if from_beat not in names:
                    raise ValueError('unknown starting beat')
                split = names.index(from_beat)
                await play(page, [(n, js, 0) for n, js, _ in beats[:split]], quiet=True)
                beats = beats[split:]
                page.beats.clear()
            page.events.clear()  # what SETUP and WARM did isn't in the take
            await page.cmd("Page.startScreencast", format="jpeg", quality=92, maxWidth=int(w * dpr), maxHeight=int(h * dpr))
            await play(page, beats, need=need)
            frames.append((time.monotonic(), None))  # when recording stopped: the last frame holds until here
            await page.cmd("Page.stopScreencast")
            await asyncio.sleep(0.3)
            reader.cancel()
            return page.errors, page.assets, page.beats, page.events
    finally:
        stop_chrome(chrome, profile)


def encode(frames, out, fps=60, size="1920:1080", master=False):
    """Shows each frame until the next was painted, then resamples to a steady fps. Chrome sends a frame only when
    something changes, so a still page sends none, and the frame rate goes up and down with the motion."""
    end = frames[-1][0] if frames and frames[-1][1] is None else None
    from reshoot import zoom
    from reshoot.artifacts import images
    frames = images(frames)
    tmp = Path(tempfile.mkdtemp(prefix="reshoot-frames-"))
    try:
        lines = []
        for i, (t, jpg) in enumerate(frames):
            (tmp / f"{i:06}.jpg").write_bytes(jpg)
            nxt = frames[i + 1][0] if i + 1 < len(frames) else max(end or 0, t + 1 / fps)
            lines += [f"file '{tmp / f'{i:06}.jpg'}'", f"duration {max(nxt - t, 1 / 240):.5f}"]
        lines.append(f"file '{tmp / f'{len(frames) - 1:06}.jpg'}'")
        (tmp / "list.txt").write_text("\n".join(lines))
        # The last file is listed twice so its duration counts, and the second copy adds time of its own: -t cuts it.
        total = max(end or 0, frames[-1][0] + 1 / fps) - frames[0][0]
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(tmp / "list.txt"), "-t", f"{total:.3f}",
                        "-vf", f"fps={fps},scale={size}:flags=lanczos:out_range=tv,format=yuv420p", "-color_range", "tv",
                        "-c:v", "libx264", *zoom.quality(master), "-movflags", "+faststart", str(out)], check=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def parse_size(s):
    wh, dpr = s.split("@") if "@" in s else (s, "1")
    w, h = map(int, wh.split("x"))
    dpr = float(dpr)
    import math
    if w < 2 or h < 2 or not math.isfinite(dpr) or dpr <= 0 or w*dpr < 2 or h*dpr < 2:
        raise ValueError('size and pixel ratio must produce at least 2x2 pixels')
    return w, h, dpr


def main(a):
    """`reshoot web STORYBOARD OUT.mp4`"""
    if Path(a.storyboard).suffix == '.toml':
        from reshoot import browser
        return browser.main(a)
    from reshoot import zoom
    board = runpy.run_path(a.storyboard)
    url = a.url or board.get("URL") or "http://localhost:8000/"
    w, h, dpr = parse_size(a.size or board.get("SIZE", "1280x720@1.5"))
    if os.environ.get('RESHOOT_PREVIEW') == '1':
        dpr = min(dpr, 720 / max(w, h))
    theme = a.theme or board.get("THEME", "dark")
    z = zoom.settings(a.zoom if a.zoom is not None else board.get("ZOOM"))
    # Zoomed parts are enlarged, so the page is recorded sharper to begin with (up to 2x, and 4 pixels per CSS pixel).
    cap_dpr = min(dpr * min(z["scale"], 2), 4) if z else dpr
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = board.get("VOICE") or {}
    if unknown := [b for b in lines if b not in {name for name, _, _ in board["BEATS"]}]:
        raise SystemExit(f"VOICE has lines for beats the storyboard doesn't have: {', '.join(unknown)}")
    spoken = {}
    if lines:  # spoken first, so each beat can wait for its line to finish
        from reshoot import voice
        spoken = voice.prepare(lines, os.environ.get("RESHOOT_VOICE_CACHE", out.with_suffix(".voice")), board.get("VOICE_ENGINE"))
    from reshoot.artifacts import Frames
    with Frames() as frames:
        errors, assets, starts, events = asyncio.run(asyncio.wait_for(record(
            board["BEATS"], url, w, h, cap_dpr, frames, theme, board.get("WARM", ()), a.mobile or board.get("MOBILE", False),
            board.get("SETTLE", 4), board.get("ASSETS", ()), board.get("SETUP", ()), post_captions=bool(z),
            blur=board.get("BLUR", ()), need={b: s + 0.3 for b, (_, s) in spoken.items()}, from_beat=getattr(a, "from_beat", None) or os.environ.get("RESHOOT_FROM_BEAT")), 600))
        if errors:
            from reshoot.safety import redact
            raise SystemExit("page errors: " + redact("; ".join(errors)))
        sidecars = {".assets.json": sorted(assets)}
        if not any(jpg for _, jpg in frames):  # a still page sends one frame, which is enough: it's held to the end
            raise SystemExit("no frames captured: did the page draw anything?")
        t0 = frames[0][0]
        sidecars[".beats.json"] = {n: max(0, round(t-t0, 3)) for n,t in starts.items()}
        sidecars[".events.json"] = [{"t": round(t-t0, 3), **ev} for t,ev in events]
        spoken = {b: line for b, line in spoken.items() if b in starts}
        if spoken:  # where each line goes in this take, for the cut (cut.voice_track) and subtitles
            sidecars[".voice.json"] = [{"beat": b, "t": max(0, round(starts[b]-t0, 3)), "text": lines[b], "file": f, "seconds": round(s, 3)} for b,(f,s) in spoken.items()]
        span = frames[-1][0] - frames[0][0]
        gaps = sorted(b[0] - a_[0] for a_, b in zip(frames[:-1], frames[1:-1])) or [span]
        print(f"{len(frames) - 1} frames over {span:.1f}s: {(len(frames) - 1) / max(span, 0.001):.0f} fps on average, "
              f"longest gap {gaps[-1] * 1000:.0f} ms, 95% of gaps under {gaps[int(len(gaps) * .95)] * 1000:.0f} ms")
        ow, oh = int(w * dpr) // 2 * 2, int(h * dpr) // 2 * 2
        pending_out = out.with_name(out.stem + ".partial.mp4")
        if z:
            print(f"zooming ({sum(1 for _, e in events if e.get('kind') == 'act') // 2} actions)", flush=True)
            zoom.render(frames, events, pending_out, w, h, ow, oh, z)
        else:
            encode(frames, pending_out, size=f"{ow}:{oh}")
        pending_out.replace(out)
        if not spoken:
            out.with_suffix('.voice.json').unlink(missing_ok=True)
        for suffix, content in sidecars.items():
            out.with_suffix(suffix).write_text(json.dumps(content, indent=2))
        from reshoot.artifacts import digest
        metadata = {'schema_version': 1, 'status': 'completed', 'driver': 'legacy-javascript', 'video': out.name,
                    'mode': 'partial' if getattr(a, 'from_beat', None) or os.environ.get('RESHOOT_FROM_BEAT') else 'final',
                    'sha256': digest(out), 'beats': [{'id': name, 'start': at, 'status': 'unverified'} for name,at in sidecars['.beats.json'].items()]}
        out.with_suffix('.take.json').write_text(json.dumps(metadata, indent=2))
        print("wrote", out, f"| {len(assets)} images and media loaded (listed in {out.with_suffix('.assets.json').name})",
              "| page errors:", errors or "none")
