"""Owned local Studio backend for the optional Mac packaging prototype."""
import argparse
import json
import signal
import threading
import time
from pathlib import Path
from types import SimpleNamespace


def serve(project, exit_with_stdin=False):
    from reshoot import studio
    server, url, _ = studio.server(SimpleNamespace(project=str(project), port=None))
    stopping = threading.Event()
    def stop(*_):
        if stopping.is_set(): return
        stopping.set()
        threading.Thread(target=server.shutdown, daemon=True).start()
    previous = {sig: signal.signal(sig, stop) for sig in (signal.SIGINT, signal.SIGTERM)}
    if exit_with_stdin:
        # The app holds the other end. If it crashes or is force-quit, the pipe closes and the backend stops its job.
        import sys
        threading.Thread(target=lambda: (sys.stdin.buffer.read(), stop()), daemon=True).start()
    print(json.dumps({'schema_version': 1, 'url': url}), flush=True)
    try:
        server.serve_forever(poll_interval=.1)
    finally:
        server.reshoot_job.cancel()
        deadline = time.monotonic() + 30
        while server.reshoot_job.running() and time.monotonic() < deadline: time.sleep(.1)
        if server.reshoot_job.running() and server.reshoot_job.proc:
            server.reshoot_job._stop(server.reshoot_job.proc)
        server.server_close()
        for sig, handler in previous.items(): signal.signal(sig, handler)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project', help='existing project folder or reshoot.toml')
    parser.add_argument('--notes', help='new synthetic notes project folder')
    parser.add_argument('--exit-with-stdin', action='store_true', help='stop when standard input closes, as when the app exits')
    args = parser.parse_args()
    if bool(args.project) == bool(args.notes): parser.error('Choose --project or --notes.')
    if args.notes:
        from reshoot.project import init
        init(SimpleNamespace(directory=args.notes, url=None, quiet=True))
    serve(Path(args.project or args.notes).resolve(), args.exit_with_stdin)


if __name__ == '__main__': main()
