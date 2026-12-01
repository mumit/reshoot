"""reshoot: demo videos of software, made from scripts so you can shoot them again when the app changes."""
import argparse, sys, textwrap


class Examples(argparse.HelpFormatter):
    """Wraps a description's prose and keeps its indented examples as they are."""
    def _fill_text(self, text, width, indent):
        return '\n\n'.join(part if part.startswith('    ') else textwrap.fill(part, min(width, 110))
                             for part in text.split('\n\n'))


# The order a newcomer meets the commands in; reshoot --help lists them this way.
GROUPS = [('Start here', ['create', 'studio', 'inventory', 'storage', 'status', 'doctor', 'auth', 'preflight', 'upgrade']),
          ('Record and review', ['preview', 'run', 'recut', 'runs', 'review', 'accept', 'export', 'compare', 'proof', 'repair', 'playwright']),
          ('Shape the video', ['step', 'recipe', 'style', 'frame', 'audio', 'sequence', 'screenshot', 'tour', 'chapters', 'release']),
          ('Lower level', ['init', 'rec', 'web', 'window', 'edit', 'check', 'gif', 'last-change', 'skills'])]


def grouped(sub):
    helps = {action.dest: action.help for action in sub._choices_actions}
    sub._choices_actions = []  # the epilog lists them by group instead
    width = max(map(len, helps)) + 2
    return '\n\n'.join(title + ':\n' + '\n'.join(textwrap.fill(helps.pop(name), 100, initial_indent='  ' + name.ljust(width),
                                                                 subsequent_indent=' ' * (width + 2)) for name in names)
                       for title, names in GROUPS) + ('\n\nOther:\n  ' + ', '.join(helps) if helps else '') + \
        '\n\nEach command has its own --help.'


def main(argv=None):
    ap = argparse.ArgumentParser(prog="reshoot", usage="reshoot [-h] [--version] COMMAND ...", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    from importlib.metadata import version
    ap.add_argument("--version", action="version", version=version("reshoot"))
    sub = ap.add_subparsers(dest="cmd", required=True, metavar='COMMAND', help=argparse.SUPPRESS)

    from reshoot import web, window, check, story
    p = sub.add_parser("web", help="record a web page acting out a storyboard, in headless Chrome",
                       description=story.__doc__ + "\nLegacy Python storyboards\n\n" + web.__doc__,
                       formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("storyboard", help="a storyboard.toml, or a legacy Python storyboard")
    p.add_argument("out", help="the video to write, such as takes/web.mp4")
    p.add_argument("--url", help="the page to open (default: the storyboard's URL)")
    p.add_argument("--size", help="CSS width x height @ device pixel ratio, such as 390x844@3 (default 1280x720@1.5)")
    p.add_argument("--theme", choices=["dark", "light"])
    p.add_argument("--mobile", action="store_true", help="a phone: touch and a mobile viewport")
    p.add_argument("--from-beat", help="replay earlier beats without recording them")
    p.add_argument("--zoom", nargs="?", type=float, const=True, metavar="SCALE",
                   help="zoom in on clicks and typing, enlarging up to SCALE (default 1.8)")
    p.set_defaults(run=web.main)

    p = sub.add_parser("window", help="record one app window on macOS, never the whole screen",
                       description=window.__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("app", nargs="?", help="the app's name, as `--list` shows it")
    p.add_argument("out", nargs="?", help="the .mov to write")
    p.add_argument("-s", "--seconds", type=int, default=8, help="how long to record (default 8)")
    p.add_argument("--title", help="only a window whose title contains this")
    p.add_argument("--id", type=int, help="a window id from --list, if the app has several windows")
    p.add_argument("--list", action="store_true", help="list the windows on screen")
    p.set_defaults(run=window.main)

    p = sub.add_parser("check", help="put everything a take could show on sheets, to check by eye",
                       description=check.__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("sources", nargs="*", help="images, folders, URLs, .assets.json lists or videos")
    p.add_argument("--review", default="review", help="the folder for sheets and the list of what passed")
    p.add_argument("--every", type=float, default=3, help="seconds between frames taken from a video")
    p.add_argument("--full", action="store_true", help="inspect every decoded video or GIF frame")
    p.add_argument("--fail", nargs="+", metavar="LABEL", help="these failed")
    p.add_argument("--ok", action="store_true", help="every other image on the sheets passed")
    p.add_argument("--watch-for", action="append", metavar="WORDS",
                   help="words to flag wherever they appear, comma-separated, or @FILE with one per line")
    p.add_argument("--text-file", action="append", default=[], help="scan exact .srt, .voice.json, screenshots.json or tours.json text")
    p.add_argument("--ocr", choices=["auto", "vision", "tesseract"], help="explicit OCR backend; failures never silently fall back")
    p.add_argument("--no-scan", dest="scan", action="store_false", help="don't scan for likely problems")
    p.set_defaults(run=check.main)

    from reshoot import cut
    p = sub.add_parser("gif", help="a GIF of part of a take, between two steps or times",
                       description="Make a GIF of part of a take, with its own palette.\n\n"
                       "    reshoot gif takes/web.mp4 takes/loop.gif search end\n"
                       "    reshoot gif takes/web.mp4 takes/loop.gif 2.5 9\n\n"
                       "Beat names come from TAKE.beats.json, which `reshoot web` writes beside the video. For a "
                       "project's exports, use an [[export]] with format = \"gif\" in edit.toml instead.", formatter_class=Examples)
    p.add_argument("take", help="the video, such as takes/web.mp4"); p.add_argument("out", help="the GIF to write")
    p.add_argument("start", help="a beat name from TAKE.beats.json, or seconds")
    p.add_argument("end", nargs="?", help="a beat name or seconds (default: the end of the take)")
    p.add_argument("--fps", type=int, default=15, help="frames a second (default 15)")
    p.add_argument("--width", type=int, default=800, help="width in pixels (default 800)")
    p.set_defaults(run=cut.gifs_main)

    p = sub.add_parser("last-change", help="when a take last changed, such as when a command in a terminal finished",
                       description="Print the time in seconds of the last visible change in a video. For a terminal "
                       "take recorded with a long fixed Sleep, that is about when the command finished, so an edit "
                       "can cut there: reshoot last-change takes/cli.mp4", formatter_class=Examples)
    p.add_argument("take", help="the video to look at")
    p.set_defaults(run=lambda a: print(f"{cut.last_change(a.take):.2f}"))

    from reshoot import rec
    p = sub.add_parser("rec", help="write a storyboard by clicking and typing through the app in Chrome",
                       description=rec.__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("url", help="the page to start on, such as http://127.0.0.1:3000/")
    p.add_argument("out", help="the storyboard to write: demo/draft.toml, or a .py file for the legacy format")
    p.add_argument("--size", default="1280x720@1.5", help="the page size the storyboard is for (default 1280x720@1.5)")
    p.add_argument("--headless", action="store_true", help=argparse.SUPPRESS)
    p.set_defaults(run=rec.main)

    from reshoot import repair
    p = sub.add_parser('repair', help='inspect a missing control and explicitly choose its replacement',
                       description='Inspect a failed browser run. --apply rechecks a suggested control in the current '
                       'app before changing the target; --pick replays to the broken step and opens a fresh browser '
                       'where you select and confirm the replacement. The app action is not activated by selection. '
                       'Operation types and expected result values stay unchanged. Record a new preview afterwards.\n\n'
                       '    reshoot repair demo/takes/runs/ID\n'
                       '    reshoot repair demo/takes/runs/ID --apply\n'
                       '    reshoot repair demo/takes/runs/ID --pick', formatter_class=Examples)
    p.add_argument('run_path', help='the failed run printed by preview or run')
    p.add_argument('--config', help='the project reshoot.toml (default: beside the run folder)')
    choice = p.add_mutually_exclusive_group()
    choice.add_argument('--apply', action='store_true', help='revalidate and apply the suggested control')
    choice.add_argument('--pick', action='store_true', help='select and confirm the replacement in the app')
    p.add_argument('--headless', action='store_true', help=argparse.SUPPRESS)
    p.set_defaults(run=repair.main)

    from reshoot import run
    p = sub.add_parser("run", help="run a whole shoot from a reshoot.toml: the app, every take, the cut and the check",
                       description=run.__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("config", nargs="?", default="reshoot.toml", help="the project's reshoot.toml (default: here)")
    p.add_argument("--full", action="store_true",
                   help="scan every frame of the exports this time, as full = true in [check] does")
    p.set_defaults(run=run.main)

    p = sub.add_parser("recut", help="edit an earlier run's takes again, with the captions as they are now, without recording",
                       description="Edit and scan an earlier run's takes again, into a new run, without starting "
                       "the app or recording: for a change to edit.toml, such as title cards, music, a frame or the "
                       "exports, or to a caption's words or the storyboard's [caption] look, which are drawn again. The "
                       "new run keeps that recording's result checks and names the run it came from.\n\n"
                       "    reshoot recut demo/latest\n"
                       "    reshoot recut demo/takes/runs/ID --full", formatter_class=Examples)
    p.add_argument("run_path", metavar="RUN", help="the run whose takes to use, such as demo/latest")
    p.add_argument("--config", help="the project's reshoot.toml (default: the one beside the run's takes folder)")
    p.add_argument("--full", action="store_true", help="scan every frame of the exports this time")
    p.set_defaults(run=run.recut)

    p = sub.add_parser("edit", help="cut takes into the final video and its exports, from an edit.toml or a Python script",
                       description="Cut takes into a final video and its exports. A run does this itself from "
                       "[edit] in reshoot.toml; use this to edit takes you recorded separately.\n\n"
                       "    reshoot edit edit.toml takes/web.mp4              # take 0 is takes/web.mp4\n"
                       "    reshoot edit edit.py takes/web.mp4 takes/cli.mp4  # a script using reshoot.cut\n\n"
                       "An edit.toml lists [[part]] ranges by take index and beat name, title cards, music, and "
                       "[[export]] profiles; guide/projects.md has every field. A .py script gets the other "
                       "arguments in sys.argv.", formatter_class=Examples)
    p.add_argument("script", help="an edit.toml, or a Python script that uses reshoot.cut")
    p.add_argument("args", nargs=argparse.REMAINDER, help="the takes, in the order the edit numbers them")
    p.set_defaults(run=run_script)

    from reshoot import project
    from reshoot import create
    p = sub.add_parser('create', help='make a demo by showing a task, then shape its preview in the studio',
                       description='Create a project, check the tools, open a fresh browser to record your task, '
                       'then make a preview and open the studio. Use the recording toolbar to add captions and '
                       'result checks, pause, hide an element and finish. Use demo data. Without a URL, try the '
                       'bundled notes app. Missing tools keep the project and show fixes. Use --resume after setup '
                       'or a failed preview. Nothing is accepted or published.\n\n'
                       '    reshoot create\n'
                       '    reshoot create http://127.0.0.1:3000/ --directory demo', formatter_class=Examples)
    p.add_argument('url', nargs='?', help='your demo app URL; omit to try the bundled notes app')
    p.add_argument('--directory', default='demo', help='project folder (default: demo); existing projects open without replacing their story')
    p.add_argument('--size', help='recording viewport (default: 960x540@1.5; saved size when resuming)')
    p.add_argument('--recipe', choices=['feature', 'walkthrough', 'release'], help='starting pace, look and exports for a new project')
    p.add_argument('--title', help='title for a recipe\'s new cards; requires --recipe')
    p.add_argument('--resume', action='store_true', help='continue this create project after setup or a failed preview, preserving its saved story')
    p.add_argument('--no-open', action='store_true', help='print the studio address instead of opening its page')
    p.add_argument('--no-studio', action='store_true', help='finish after the preview; open the studio later')
    p.set_defaults(run=create.main)
    p = sub.add_parser('doctor', help='check that the tools a project needs are installed, without recording',
                       description='Check that ffmpeg, Chrome, Playwright, VHS and the scan detectors a project needs '
                       'are installed, offer fixes, and say whether a newer reshoot is out. --probe tests tiny synthetic '
                       'video encoding, headless browser capture and configured text recognition. It does not operate '
                       'your app or approve media. Exits 0 when checks pass and 2 when something needs attention.'
                       '\n\n    reshoot doctor --config demo/reshoot.toml', formatter_class=Examples)
    p.add_argument('--config', help='the project to check for; without it, the tools for a browser take')
    p.add_argument('--json', action='store_true', help='print paths, versions and detectors as JSON')
    p.add_argument('--probe', action='store_true', help='also test capture/encoding/text recognition using only temporary synthetic data')
    p.set_defaults(run=project.doctor)
    from reshoot import auth, preflight
    p = sub.add_parser('auth', help='save a demo login in a fresh browser profile',
                       description='Save only synthetic demo-account authentication. Login opens a fresh browser and waits for you in an interactive terminal. State stays private under .auth/ and is not exported.\n\n    reshoot auth login --project demo')
    actions = p.add_subparsers(dest='operation', required=True)
    login = actions.add_parser('login', help='sign in, press Enter and save private demo state')
    login.add_argument('--project', default='demo')
    login.add_argument('--state', default='.auth/demo.json', help='private state file under the storyboard\'s .auth/ folder')
    login.set_defaults(run=auth.login)
    p = sub.add_parser('preflight', help='check a declared demo starting state across two complete previews',
                       description='Record the complete task twice with its result and initial-state checks. Declare [demo] environment and [app] reset, or stateless = true for a task restored by loading the page. Keeps reports under takes/preflight/. Does not accept media.\n\n    reshoot preflight demo --json')
    p.add_argument('project', nargs='?', default='demo')
    p.add_argument('--json', action='store_true')
    p.set_defaults(run=preflight.main)
    p = sub.add_parser('upgrade', help='install the newest reshoot, or a chosen version, the way this one was installed',
                       description='Install the newest reshoot from PyPI, keeping the extras you installed, such as '
                       'browser or kokoro. It says what it will run and asks first. It runs uv or pipx for those '
                       'installs, and only says what to do for a source checkout or pip. Projects and their skills '
                       'are left as they are.\n\n'
                       '    reshoot upgrade\n'
                       '    reshoot upgrade 0.3.11 --yes   # an exact version, such as to go back', formatter_class=Examples)
    p.add_argument('version', nargs='?', help='an exact version to install instead of the newest')
    p.add_argument('--yes', action='store_true', help="upgrade without asking, such as in a script")
    p.set_defaults(run=project.upgrade)
    p = sub.add_parser('init', help='create a demo project: the made-up notes example, or a draft for your app',
                       description='Create a demo project: BRIEF.md, storyboard.toml, edit.toml, reshoot.toml and a '
                       '.gitignore that keeps recordings out of git.\n\n'
                       '    reshoot init demo                                 # the notes example, ready to record\n'
                       '    reshoot init demo --url http://127.0.0.1:3000/    # a draft story for your app\n\n'
                       'The notes example includes its own small app on a free port. A --url draft has one '
                       'placeholder beat to replace with your app\'s task. It refuses to overwrite existing files.',
                       formatter_class=Examples)
    p.add_argument('directory', nargs='?', default='.', help='the folder to create, such as demo (default: here)')
    p.add_argument('--url', help='your demo app; omit to use the made-up notes example')
    p.set_defaults(run=project.init)
    p = sub.add_parser('preview', help='record a quick, smaller run with the same actions, to look at before a final',
                       description='Record a preview: the same actions and result checks as a final, at a smaller '
                       'size with faster encoding and a sampled scan. It gets its own run folder and cannot be '
                       'accepted without --preview, so record a final with `reshoot run` once it looks right.\n\n'
                       '    reshoot preview demo/reshoot.toml\n'
                       '    reshoot preview demo/reshoot.toml --from search   # record from the search beat on',
                       formatter_class=Examples)
    p.add_argument('config', nargs='?', default='reshoot.toml', help="the project's reshoot.toml (default: here)")
    p.add_argument('--from', dest='from_beat', metavar='BEAT',
                   help='replay setup and earlier beats without recording them, then record from BEAT; skips the edit '
                   'and scan')
    p.add_argument('--view-size', metavar='SIZE', help='try a recording viewport without changing the project or latest run; this separate preview cannot be accepted')
    p.set_defaults(run=run.preview)
    from reshoot import skills
    p = sub.add_parser('skills', help='install the reshoot-demo, reshoot-refresh and reshoot-review skills in a project',
                       description='Copy the three main skills, reshoot-demo, reshoot-refresh and reshoot-review, '
                       'into a project: .agents/skills for Codex or .claude/skills for Claude Code. They match this '
                       'version of reshoot, so after an upgrade run it again with --replace. The Claude Code plugin '
                       'has these and seven supporting skills.\n\n    reshoot skills claude --directory .',
                       formatter_class=Examples)
    p.add_argument('harness', choices=['codex', 'claude'], help='the agent that will use them')
    p.add_argument('--directory', default='.', help='project root receiving the skill bundle')
    p.add_argument('--replace', action='store_true',
                   help='replace skills already there, such as after an upgrade; changes made to them are lost')
    p.set_defaults(run=skills.install)
    from reshoot import chapters, release, storage
    p = sub.add_parser('chapters', help='build offline searchable video documentation from a checked run',
                       description='Copy one exact export, checked result frames and caption/narration transcript into a new offline folder. Chapter seeks use its saved export timeline. The new bundle needs review; no media is accepted or published.')
    p.add_argument('run_path', help='complete local run')
    p.add_argument('--directory', required=True, help='new output folder')
    p.add_argument('--export', help='video path inside the run; default: first exported video')
    p.set_defaults(run=chapters.main)
    p = sub.add_parser('release', help='export a labeled before-and-after clip of the same checked beat',
                       description='Make a new silent side-by-side MP4 from the first mapped export in two complete runs. The shorter side holds its last frame. Review and scan the new export before sharing. It does not inherit source acceptance.')
    p.add_argument('previous', help='earlier local run')
    p.add_argument('current', help='current local run')
    p.add_argument('beat', help='same checked story/beat ID in both runs')
    p.add_argument('--directory', required=True, help='new clip output folder')
    p.add_argument('--seconds', type=float, help='explicit clip duration, at most 30 seconds')
    p.set_defaults(run=release.main)
    p = sub.add_parser('storage', help='inspect recording storage and explicitly prune unreferenced history',
                       description='Usage and plans are read-only. Protect accepted runs, recent successes/failures and local references. Only an explicit prune with an unchanged saved plan deletes eligible takes/runs folders. Active recording holds a shared lock against pruning.')
    operations = p.add_subparsers(dest='operation', required=True)
    command = operations.add_parser('plan', help='inspect usage and optionally save a pruning plan')
    command.add_argument('project', help='project folder or reshoot.toml')
    command.add_argument('--keep', type=int, default=5, help='retain this many recent runs of each outcome, at least one')
    command.add_argument('--out', help='new plan JSON outside takes/ and accepted/')
    command.add_argument('--json', action='store_true', help='print structured usage, references and candidates')
    command.set_defaults(run=storage.main)
    command = operations.add_parser('prune', help='delete only eligible runs in an unchanged explicit plan')
    command.add_argument('project', help='project folder or reshoot.toml')
    command.add_argument('--plan', required=True, help='reviewed plan JSON from storage plan')
    command.set_defaults(run=storage.main)
    from reshoot import inventory
    p = sub.add_parser('inventory', help='inspect configured documentation demos without recording',
                       description='Read a schema-versioned inventory TOML with explicit [[demo]] project and documentation paths. Lists local source freshness, last successful/accepted runs and the next action. Remote state is unobserved. No probes, servers or source writes.')
    p.add_argument('manifest', help='inventory TOML, with projects relative to its folder')
    p.add_argument('--json', action='store_true', help='print structured inventory')
    p.set_defaults(run=inventory.main)
    from reshoot import workflow
    p = sub.add_parser('status', help='show saved project state and the next action, without recording',
                       description='Read a versioned browser project and show the next action, source freshness, '
                       'last successful run, latest failure and saved-history recovery. --json exposes the same '
                       'workflow capabilities as the studio. It starts no server, probes no tools and writes no files. '
                       'Live studio jobs and unsaved browser fields cannot be observed from disk.', formatter_class=Examples)
    p.add_argument('project', nargs='?', default='demo', help='project folder or reshoot.toml (default: demo)')
    p.add_argument('--json', action='store_true', help='print schema version 1 JSON; ok means inspection succeeded')
    p.set_defaults(run=workflow.main)
    from reshoot import review
    runs = ('A run is its folder, such as demo/takes/runs/ID. End the path with `latest` for the newest successful '
            'run or `accepted` for the newest accepted one, such as demo/latest.')
    p = sub.add_parser('runs', help='list a project\'s runs, newest first, with their result and review status',
                       description='List the runs of a versioned project, newest first. ' + runs)
    p.add_argument('project', nargs='?', default='.', help='the project folder or its reshoot.toml (default: here)')
    p.set_defaults(run=review.listing)
    p = sub.add_parser('compare', help='compare matching steps between two explicit runs',
                       description='Compare two runs beat by beat: which beat IDs match, and whether each beat\'s '
                       'definition, duration, evidence frame and results changed, and which result checks were added or '
                       'removed. A matched ID does not mean equal pixels. ' + runs)
    p.add_argument('previous', help='the earlier run, usually the accepted one')
    p.add_argument('current', help='the run to compare against it')
    p.add_argument('--out', help='write the comparison JSON here instead of printing it')
    p.add_argument('--markdown', metavar='FILE', help='also write a short Markdown summary, such as for a pull request')
    p.set_defaults(run=lambda a: (review.compare(a), 0)[1])
    from reshoot import playwright as bridge
    p = sub.add_parser('playwright', help='export an explicit synchronous Playwright task as a storyboard',
                       description='Execute a trusted Python task defining demo(page, expect, step). Supports exact CSS/test-id/role locators, native input and declared result checks inside named steps. This is a bounded adapter, not a trace importer. Export does not verify checks; record a normal preview afterwards. Unsupported calls keep the output unchanged.')
    p.add_argument('source', help='trusted Python task file')
    p.add_argument('--out', required=True, help='new TOML storyboard path; existing files are kept')
    p.add_argument('--size', default='960x540@1.5', help='recording view size')
    p.set_defaults(run=bridge.main)
    from reshoot import proof
    p = sub.add_parser('proof', help='require acknowledgement when result checks are removed',
                       description='Optional CI policy for two complete browser runs. Changed checks count as removed plus added. Older metadata needs a fresh baseline. Acknowledgement binds the baseline and exact check sets, survives a rerun with the same checks, and never accepts media.')
    actions = p.add_subparsers(dest='operation', required=True)
    for operation in ('check', 'acknowledge'):
        command = actions.add_parser(operation, help='verify proof policy' if operation == 'check' else 'explicitly acknowledge the listed removed checks')
        command.add_argument('previous', help='baseline run, usually the base branch accepted record')
        command.add_argument('current', help='complete current run')
        command.add_argument('--ack', required=True, metavar='FILE', help='reviewed acknowledgement JSON to read or write')
        command.add_argument('--json', action='store_true', help='print policy result as JSON when checking')
        command.set_defaults(run=proof.main)
    p = sub.add_parser('review', help='create a local review page or import owner decisions',
                       description='Write RUN/review.html: the exports, each beat\'s result and evidence, and the scan '
                       'items, with a comparison when --previous is given. Runs write this page themselves; use this to '
                       'add a comparison or rebuild it. ' + runs)
    p.add_argument('run_path', help='the run to review')
    p.add_argument('--previous', help='an earlier run to compare against, usually the accepted one')
    p.add_argument('--import-decisions', metavar='FILE',
                   help='record per-beat decisions downloaded from the page; `reshoot accept` is the one-step route')
    p.add_argument('--serve', action='store_true', help='serve the page on this computer and accept or reject the run '
                   'there, as `reshoot accept` does; stops once you decide')
    p.add_argument('--port', type=int, help='with --serve, the port (default: a free one)')
    p.add_argument('--no-open', action='store_true', help='with --serve, print the address without opening a browser')
    p.set_defaults(run=lambda a: review.serve(a) if a.serve else review.main(a))

    from reshoot import styles
    p = sub.add_parser('style', help='choose, save or reuse a visual style',
                       description='Apply caption placement and colours, title-card colours and browser framing '
                       'without changing the story, timing, fonts, audio or exports. Styles become ordinary '
                       'storyboard and edit settings. Update the preview afterwards.\n\n'
                       '    reshoot style list --project demo\n'
                       '    reshoot style apply midnight --project demo\n'
                       '    reshoot style save "Launch look" --project demo --out launch-style.toml', formatter_class=Examples)
    operations = p.add_subparsers(dest='operation', required=True)
    for operation, help_text in [('list', 'list starting looks and saved project styles'),
                                 ('apply', 'apply a listed style or portable style TOML file'),
                                 ('save', 'save the current look for reuse')]:
        command = operations.add_parser(operation, help=help_text)
        command.add_argument('--project', default='demo', help='project folder or reshoot.toml (default: demo)')
        if operation == 'apply':
            command.add_argument('style', help='a listed style name or path to a style TOML file')
        elif operation == 'save':
            command.add_argument('name', help='a name for the current look')
            command.add_argument('--out', help='export a portable style file instead of saving in the project library')
            command.add_argument('--replace', action='store_true', help='replace an existing saved style or export file')
        command.set_defaults(run=styles.main)

    from reshoot import demonstrate
    p = sub.add_parser('step', help='demonstrate and review an added or replaced story step',
                       description='Replay to a step in a fresh browser, then show new demo actions. Choose Done to save a separate draft. '
                       'Review before applying. Replacements keep existing checks, words and timing. TOML supports multi-select, Hover here and one identical synthetic file under demo-files/. A fresh preview verifies the whole task.')
    operations = p.add_subparsers(dest='operation', required=True)
    step_help = {'record':'replay to a step, then demonstrate actions; Done saves a separate draft',
                 'list':'show the newest pending demonstration', 'show':'review the proposed story changes',
                 'apply':'save reviewed actions and retain existing checks; then record a fresh preview',
                 'discard':'discard a draft and keep the current story'}
    for operation, description in step_help.items():
        command = operations.add_parser(operation, help=description, description=description.capitalize() + '.')
        command.add_argument('--project', default='demo')
        if operation == 'record':
            command.add_argument('beat', metavar='BEAT')
            command.add_argument('--mode', choices=['replace', 'before', 'after'], default='replace',
                                 help='replace actions, or insert before or after the chosen step (default: replace)')
            command.add_argument('--draft-id', help=argparse.SUPPRESS)
            command.add_argument('--expected-revision', help=argparse.SUPPRESS)
        elif operation != 'list':
            command.add_argument('draft')
        command.set_defaults(run=demonstrate.main)

    from reshoot import recipes
    p = sub.add_parser('recipe', help='start with a useful pace, look and export choice',
                       description='Starting recipes preserve task actions and result checks, set holds and appearance, '
                       'and replace export choices. Existing cut ranges and cards are kept; recipes with cards add '
                       'an opening and closing only when none exist. Durations are approximate.\n\n'
                       '    reshoot recipe list\n'
                       '    reshoot recipe apply feature --project demo\n'
                       '    reshoot recipe apply release --title "Find the new search" --project demo --dry-run',
                       formatter_class=Examples)
    operations = p.add_subparsers(dest='operation', required=True)
    command = operations.add_parser('list', help='list the three starting recipes')
    command.set_defaults(run=recipes.main)
    command = operations.add_parser('apply', help='apply a starting recipe to a versioned browser project')
    command.add_argument('recipe', choices=list(recipes.CATALOG))
    command.add_argument('--project', default='demo')
    command.add_argument('--title', help='words for new title cards; existing cards keep their words')
    command.add_argument('--dry-run', action='store_true', help='describe the result without changing files')
    command.set_defaults(run=recipes.main)

    from reshoot import framing
    p = sub.add_parser('frame', help='set destination framing or inspect measured readability',
                       description='Set Fit or Crop, a crop position and a viewing width for an export. '
                       'Update preview to render the choice and measure text sizes and clipping. Feedback is '
                       'an editing hint, not an automatic readability verdict.\n\n'
                       '    reshoot frame set 1 --fit crop --x 50 --y 50 --view-width 390 --project demo\n'
                       '    reshoot frame check demo/latest', formatter_class=Examples)
    operations = p.add_subparsers(dest='operation', required=True)
    command = operations.add_parser('set', help='change an export, numbered from 1')
    command.add_argument('export', type=int)
    command.add_argument('--project', default='demo')
    command.add_argument('--fit', choices=['contain', 'crop'])
    command.add_argument('--x', type=float, help='horizontal crop position: 0 left, 50 centre, 100 right')
    command.add_argument('--y', type=float, help='vertical crop position: 0 top, 50 centre, 100 bottom')
    command.add_argument('--view-width', dest='display_width', type=int, help='intended viewing width in pixels, 160 to 1920')
    command.set_defaults(run=framing.main)
    command = operations.add_parser('record', help='set the first browser take\'s view and record again on Update preview')
    command.add_argument('--project', default='demo')
    command.add_argument('--size', required=True, help='CSS width x height @ pixel ratio, such as 640x480@2')
    command.set_defaults(run=framing.main)
    command = operations.add_parser('check', help='read the measurements bound to a rendered run')
    command.add_argument('run_path')
    command.set_defaults(run=framing.main)

    from reshoot import tours
    p = sub.add_parser('tour', help='build an offline clickable walkthrough from checked steps',
                       description='A tour is one HTML file with its checked result images embedded. It works offline '
                       'and moves between captured screens. Create from checked beats, edit step words and optional '
                       'click markers, then Update preview or re-cut.\n\n'
                       '    reshoot tour create --title "Save and find a note" --project demo\n'
                       '    reshoot tour set 1 --text "The saved note appears in the list." --x 50 --y 40 --project demo\n'
                       '    reshoot recut demo/latest', formatter_class=Examples)
    operations = p.add_subparsers(dest='operation', required=True)
    for operation in ('create', 'title', 'set', 'add', 'move', 'remove', 'disable'):
        command = operations.add_parser(operation)
        command.add_argument('--project', default='demo')
        if operation in ('create', 'title'):
            command.add_argument('--name', help='safe output name; default demo-tour on creation')
            command.add_argument('--title')
        if operation in ('set', 'move', 'remove'):
            command.add_argument('step', type=int, help='step number starting at 1')
        if operation == 'move':
            command.add_argument('--to', type=int, required=True)
        if operation in ('set', 'add'):
            command.add_argument('--take', type=int, help='take number starting at 1')
            command.add_argument('--beat', required=operation == 'add')
            command.add_argument('--title')
            command.add_argument('--text')
            command.add_argument('--alt')
            command.add_argument('--width', type=int)
            command.add_argument('--crop', type=float, nargs=4, metavar=('LEFT', 'TOP', 'WIDTH', 'HEIGHT'))
            command.add_argument('--x', type=float, help='marker horizontal position, 0 to 100 percent')
            command.add_argument('--y', type=float, help='marker vertical position, 0 to 100 percent')
            command.add_argument('--no-marker', action='store_true')
        command.set_defaults(run=tours.main)

    from reshoot import screenshots
    p = sub.add_parser('screenshot', help='keep documentation PNGs current with checked steps',
                       description='Select result frames from TOML browser takes for documentation. Each selected '
                       'beat must have passing result checks. Update preview renders stable PNGs and includes '
                       'them in scanning and review; export copies them locally with the videos.\n\n'
                       '    reshoot screenshot set search-result --beat search --alt "Search shows the saved note" --project demo\n'
                       '    reshoot screenshot list --project demo', formatter_class=Examples)
    operations = p.add_subparsers(dest='operation', required=True)
    for operation in ('set', 'remove', 'list'):
        command = operations.add_parser(operation, help={'set': 'add or update a named screenshot',
            'remove': 'stop exporting a named screenshot', 'list': 'list configured documentation screenshots'}[operation])
        command.add_argument('--project', default='demo')
        if operation != 'list':
            command.add_argument('name')
        if operation == 'set':
            command.add_argument('--beat')
            command.add_argument('--alt', help='one-line description, up to 300 characters')
            command.add_argument('--take', type=int, help='browser take number, starting at 1 (default first)')
            width = command.add_mutually_exclusive_group()
            width.add_argument('--width', type=int, help='maximum image width; never enlarges the source')
            width.add_argument('--native', action='store_true', help='keep the captured pixel dimensions')
            crop = command.add_mutually_exclusive_group()
            crop.add_argument('--crop', type=float, nargs=4, metavar=('LEFT', 'TOP', 'WIDTH', 'HEIGHT'),
                              help='crop fractions from 0 to 1 within the captured viewport')
            crop.add_argument('--full-frame', action='store_true', help='remove cropping and use the captured viewport')
        command.set_defaults(run=screenshots.main)

    from reshoot import audio
    p = sub.add_parser('audio', help='audition narration and balance voice and music',
                       description='Save narration for a beat, audition its saved voice before recording, or change '
                       'the final mix. Narration changes record a fresh preview; mix changes reuse the recording. '
                       'Volume values are linear gains, with 1 as the original level.\n\n'
                       '    reshoot audio set --beat search --text "Find the matching note." --project demo\n'
                       '    reshoot audio audition search --project demo\n'
                       '    reshoot audio set --music-volume 0.15 --voice-volume 1 --duck --project demo',
                       formatter_class=Examples)
    operations = p.add_subparsers(dest='operation', required=True)
    command = operations.add_parser('set', help='save a narration line, voice or mix settings')
    command.add_argument('--project', default='demo')
    command.add_argument('--beat', help='beat ID for --text')
    command.add_argument('--text', help='spoken words; empty text removes the line')
    command.add_argument('--engine', help='kokoro [--voice af_heart] [--speed 1], or a speech command; empty uses the system default')
    command.add_argument('--voice-volume', type=float, help='voice gain from 0 to 2 (default 1)')
    command.add_argument('--music-volume', type=float, help='music gain from 0 to 1 (default 0.25)')
    command.add_argument('--duck', action=argparse.BooleanOptionalAction, default=None,
                         help='lower music while narration speaks (default on)')
    command.set_defaults(run=audio.main)
    command = operations.add_parser('audition', help='speak and cache one saved line without recording the app')
    command.add_argument('beat')
    command.add_argument('--project', default='demo')
    command.add_argument('--expected-key', help=argparse.SUPPRESS)
    command.set_defaults(run=audio.main)

    from reshoot import sequence
    p = sub.add_parser('sequence', help='trim and arrange the video by recorded steps',
                       description='Choose inclusive beat ranges, move, duplicate, add or remove video parts. '
                       'The storyboard still runs in full, with its actions and checks unchanged. Numbers for '
                       'parts, positions and takes start at 1. Update preview after editing.\n\n'
                       '    reshoot sequence list --project demo\n'
                       '    reshoot sequence range 1 --from add --through search --project demo\n'
                       '    reshoot sequence duplicate 1 --project demo\n'
                       '    reshoot sequence move 2 --to 1 --project demo', formatter_class=Examples)
    operations = p.add_subparsers(dest='operation', required=True)
    for operation, label in [('list', 'show the cut and recorded beat names'), ('range', 'choose a part\'s inclusive beat range'),
                             ('move', 'move a part to a position'), ('duplicate', 'repeat a part'),
                             ('remove', 'remove a video part'), ('add', 'append a recorded beat range')]:
        command = operations.add_parser(operation, help=label)
        command.add_argument('--project', default='demo', help='project folder or reshoot.toml (default: demo)')
        command.add_argument('--run', dest='run_path', help='use this complete run from the project (default: latest)')
        if operation not in ('list', 'add'):
            command.add_argument('part', type=int, help='part number, starting at 1')
        if operation in ('range', 'add'):
            command.add_argument('--from', dest='start', required=True, help='first beat to include')
            command.add_argument('--through', required=True, help='last beat to include, with its result hold')
        if operation == 'move':
            command.add_argument('--to', type=int, required=True, help='new position, starting at 1')
        if operation == 'add':
            command.add_argument('--take', type=int, default=1, help='recorded take number (default: 1)')
        command.set_defaults(run=sequence.main)

    from reshoot import studio
    p = sub.add_parser('studio', help='shape a demo in a browser: captions, holds, undo, preview, final and review',
                       description='Open a page on this computer for shaping a demo: the latest run\'s video with its '
                       'beats on a timeline, each beat\'s frame, result checks and caption, and what the scan found. '
                       'Captions and holds save as you leave a field. Undo and Redo restore studio edits; source '
                       'changes in another editor require a reload. Update preview chooses a re-cut for caption '
                       'or edit changes and a recording for timing, actions or settings. Make final records the '
                       'full-size run. Inspect scan sheets and accept the exact run shown. Updates can be cancelled. '
                       'Style and exports offers starting looks, saved styles, portable import/export, cards, '
                       'frame, music and export presets. Applying a style is one undoable change. '
                       'Your cut chooses beat ranges and moves, repeats or removes video parts without changing the task. '
                       'It serves on 127.0.0.1 behind a random address until Ctrl-C.\n\n'
                       '    reshoot studio\n'
                       '    reshoot studio app/demo --port 8800 --no-open', formatter_class=Examples)
    p.add_argument('project', nargs='?', default='demo', help='the project folder or its reshoot.toml (default: demo)')
    p.add_argument('--port', type=int, help='the port (default: a free one)')
    p.add_argument('--no-open', action='store_true', help='print the address without opening a browser')
    p.set_defaults(run=studio.serve)
    p = sub.add_parser('accept', help='accept a run after watching it: exports, steps and scan items at once',
                       description='Accept a run after watching its exports and looking at its scan sheets. Unflagged '
                       'items are accepted together; each flagged item must be named with --flagged or --reject. The '
                       'verdict is bound to the run\'s exact files and scan policy.')
    p.add_argument('run_path', help='the run folder, such as demo/takes/runs/ID or demo/latest')
    p.add_argument('--flagged', nargs='+', metavar='LABEL', help='flagged items you inspected and accept')
    p.add_argument('--reject', nargs='+', metavar='LABEL', help='items that must not be shared; marks the run failed')
    p.add_argument('--yes', action='store_true', help='skip the confirmation; only for the owner\'s own scripts')
    p.add_argument('--preview', action='store_true', help='accept a preview, which is otherwise refused')
    p.add_argument('--export', metavar='DIRECTORY', help='then copy its videos and GIFs there, such as docs/demo, '
                   'replacing the ones already there')
    p.set_defaults(run=review.accept)
    p = sub.add_parser('export', help='copy a run\'s videos and GIFs to a local directory', description=runs)
    p.add_argument('run_path', help='the run to copy from, such as demo/latest')
    p.add_argument('--directory', help='where to copy the media, such as docs/demo')
    p.add_argument('--file', action='append', help='copy only this file listed in run.json, such as '
                   'takes/demo-final.mp4; without it, the run\'s videos, GIFs, subtitles, documentation PNGs and offline tour HTML')
    p.add_argument('--replace', action='store_true', help='overwrite media already in --directory, such as the repo\'s demo')
    p.add_argument('--record', metavar='DIR', help='also write the run\'s small record (report, beat results, evidence '
                   'frames) to DIR, such as demo/accepted, for later comparisons')
    p.add_argument('--markdown', metavar='FILE', help='write Markdown showing the copied GIF and video and each scan '
                   'finding, with its frame when --record is given, such as for a pull request')
    p.add_argument('--link', metavar='URL', help='with --markdown, the URL that repository paths are added to, such as '
                   'https://github.com/OWNER/REPO/blob/BRANCH/')
    p.set_defaults(run=project.export)
    ap.epilog = grouped(sub)
    a = ap.parse_args(argv)
    try:
        sys.exit(a.run(a) or 0)
    except (ValueError, OSError) as e:
        from reshoot.safety import redact
        ap.exit(2, redact(str(e)) + '\n')


def run_script(a):
    from pathlib import Path
    if Path(a.script).suffix == '.toml':
        from reshoot.timeline import edit
        return edit(a)
    import runpy
    sys.argv = [a.script, *a.args]
    runpy.run_path(a.script, run_name="__main__")


if __name__ == "__main__":
    main()
