---
name: reshoot-demo
description: Create a repeatable software demo with reshoot from an app and demo data. Use for product demos, release videos, README clips, and launch recordings.
---

# Create a demo

For a versioned browser project, if `reshoot --help` lists `status`, read
`reshoot status PROJECT --json` first. Choose only an `enabled` action; `reason`
says why not. Do not start one with `waits_for_person` unless the owner asks.
`ok` means inspection succeeded, not that the demo passed. Tools, live studio
jobs and unsaved fields are not checked.

## Set up

Run `reshoot --version`. Requires reshoot CLI 0.3.14 or newer. Inspect `--help` before using unreleased commands. Upgrade with `reshoot upgrade --yes` when needed; follow the repository installation guide if missing.

Run `reshoot doctor --config CONFIG --probe`. Its synthetic encoding, browser
and text-scan probes do not validate the app, faces or final media. Fix failures
rather than disabling scans. `RESHOOT_CHROME` must name an executable browser;
restart after environment changes.

## Choose the story

Identify the target: app source, a running web URL, or an installed macOS app. Inspect source and fixtures when you have them, otherwise the page or window. Choose one useful task with a visible result, an audience and a destination. Ask only for missing details that change the story.

Use separate synthetic demo data. Document its reset and run it before each take. When an app keeps data and has no reset, ask for one, or check the item the take created rather than totals earlier takes change. Log in with an isolated demo account in a fresh profile.

Record only a headless browser page, a VHS terminal, or one macOS window by ID. Never capture the whole screen or reuse a person's browser profile.

## Write a browser project

1. `reshoot init DIR --url DEMO_URL` writes the project; without `--url` it writes the notes example. An external URL has no managed server unless you add `[app]`.
2. Fill in `BRIEF.md`.
3. Replace the placeholder storyboard with real actions and result checks, keeping an `end` beat if the edit uses it. Read the DOM, or run `reshoot rec URL DRAFT.toml` when there is no source. A recorder draft marks suggested checks `# suggested`: keep the ones that show the result, delete the rest, then add captions, purposes and clear beat IDs.
4. Read `reshoot web --help` for storyboard settings and `reshoot run --help` for the configuration.

If the owner wants to show the task themselves, offer `reshoot create URL --directory demo`. It records in a browser with a toolbar, makes a preview and opens the studio, and waits for a person: do not start it autonomously. `reshoot create --resume --directory demo` continues one after setup is fixed; do not give it another URL or size. If the storyboard changed meanwhile, keep and compare both versions; never overwrite them. Repair any `recording_issue` step it leaves; never delete one to make a recording pass.

`reshoot recipe list` describes the recipes. Use
`reshoot recipe apply feature --project demo` after writing the task, or offer
`create --recipe feature` for a new creation. Inspect `--dry-run` first when the
project has custom delivery settings. Recipes keep the task and checks; make a fresh preview. See [recipes](https://github.com/mumit/reshoot/blob/main/guide/studio.md#choose-a-starting-recipe).

Offer `reshoot step record BEAT --project demo` for an owner to demonstrate a
replacement; `--mode before|after` adds a step. It waits for a person: do not
start it autonomously. Review with `step show DRAFT --project demo`, then
explicitly apply or discard. Existing checks stay. Record a fresh preview
after applying. See [step demonstrations](https://github.com/mumit/reshoot/blob/main/guide/studio.md#show-a-changed-step).

For persistent browser apps, configure [demo login and starting checks](https://github.com/mumit/reshoot/blob/main/guide/projects.md#demo-login-and-initial-state), then run `reshoot preflight PROJECT`. `reshoot auth login --project PROJECT` waits for a person; never start it unattended. Use environment references for unattended demo credentials.

Inspect multiple demos with `reshoot inventory demos.toml --json`.

For shared tests, use the [explicit Playwright adapter](https://github.com/mumit/reshoot/blob/main/guide/playwright.md).

## Write a native macOS project

Save a brief, capture recipe and edit script in a demo folder. Check Screen Recording permission. Use `reshoot window --list`, then `reshoot window APP NEW_TAKE.mov --id ID -s SECONDS` with a fresh ID and output each take. Drive only the demo app with app-specific automation or the owner's hands. Native capture has no overlay or result checks; versioned projects support web/VHS only. Export with `reshoot edit EDIT.toml NEW_TAKE.mov`. See [native capture](https://github.com/mumit/reshoot/blob/main/guide/macos-window.md).

## Make it readable

- Keep captions short and explain the result, not the click. Leave time to read.
- Judge text in the README GIF, usually 800 px wide. When the content is a narrow column in a 1280x720 frame, set a narrower `size`, such as `"960x540"`, or `zoom = true`. A narrower viewport enlarges text; a higher pixel ratio does not.
- Small text: try `reshoot preview CONFIG --view-size 640x480@2`. Inspect, save with `reshoot frame record --size 640x480@2 --project PROJECT`, then record again. Trials leave `latest` unchanged and cannot be accepted/exported.
- TOML captions are drawn after recording, so `reshoot recut RUN` can change their words and look. Python captions are drawn in the page.
- Say when a response is mocked or a wait was shortened. Do not change the product claim to make a recording finish.

## Record and check

For browser and VHS projects, run `reshoot preview CONFIG`, inspect its frames and result checks, then record the final with `reshoot run CONFIG`. For a native app, inspect a test take, then capture and edit a fresh final in a new folder, and make check sheets with `reshoot check SOURCES --full --review NEW_REVIEW_DIR`.

Inspect the actual outputs. A run that completes has not passed its scan or been reviewed. Fix failing inputs and actions rather than weakening a check. If the owner wants a quicker refresh, follow the guide's `troubleshooting.md` and say which checks you reduced. Always read agent-written terminal text.

## Hand off

End the same way each time:

1. One sentence on the task and its result.
2. The MP4, GIF and review page paths, opened when possible, and the run's status line.
3. Anything the owner must look at: flagged items, reduced checks, mocked data.
4. "Reply accept, or ask for changes such as:" with two or three that fit, such as shorter captions or a longer hold on the result.
5. The `reshoot accept` command the run printed. Mention `reshoot review RUN --serve` for deciding on a page and `reshoot studio DIR` for shaping the demo by pointing. Both wait for the owner: do not start them or click their buttons.

Changes the owner makes in the studio are saved to the storyboard, `edit.toml` and `reshoot.toml`; read the files again before editing them. Run `reshoot accept RUN --yes` only when the owner replies accept or explicitly asks. Then offer `reshoot export demo/accepted --directory docs/demo` and the README Markdown it prints.

## Stay in bounds

Commit, push or publish only within the owner's existing authorization; creating local files is not publishing. Keep changes in the demo folder. Do not edit the app's README, `.gitignore` or other files unless asked: offer the Markdown that would add the GIF instead.

Optional CI proof policy: `reshoot proof check OLD NEW --ack demo/proof-ack.json`. Show removed checks to the owner. Run `proof acknowledge` only when the owner explicitly intends those removals; it does not accept media.

For chaptered docs, release clips and explicit storage plans, follow [local outputs](https://github.com/mumit/reshoot/blob/main/guide/projects.md#documentation-and-release-exports). Never prune history without an explicit cleanup request.
