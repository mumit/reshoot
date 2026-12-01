# Reshoot product and open source competition review

Date: November 30, 2026. Checkout: `5967e92f0779b1e9d560f55b9d45daa385b4399e`.
Project version: 0.3.14, including unreleased workflow improvements.

Reshoot has a credible edge in maintaining and reviewing browser demos across
software changes. That edge depends on the complete workflow: preserve the task,
verify its result, explain a break, repair it deliberately, compare the new media,
and retain the owner's decision about the exact output. Recording from a script,
agent support, narration, local files, CI regeneration and even assertions are
already available in competing open source projects.

The next investment should make that maintenance workflow dependable and easy to
use. Fix delayed-control handling, make readable framing the easy choice, help
authors establish repeatable demo state, and make refresh review more informative.
Then add a bounded bridge to existing Playwright tests and a small inventory of
maintained demos. Expanding into general video editing or desktop capture would
spread effort across markets with stronger established alternatives.

This is a product and engineering review, with source inspection, local synthetic
checks and current primary-source competitor research. Competitor capabilities
below are documented capabilities, not results of an installation or comparative
benchmark. An undocumented capability is not assumed absent. Recommendations do
not change the roadmap or authorize implementation, feature removal or publication.

## Best audience and product promise

The strongest audience is developers and documentation engineers who maintain
browser workflows across releases, particularly when the same task supplies a
README GIF, documentation video and screenshots. A one-off launch video has less
opportunity to repay the cost of configuring a reproducible task.

| Audience | Fit | Product implication |
|---|---|---|
| Developer maintaining README and release demos | Strong | Optimize the second and third refresh as carefully as the first recording. |
| Documentation engineer maintaining several workflows | Strong potential | Add dependable setup, useful comparisons and a small asset inventory. |
| Developer advocate making recurring tutorials | Promising | Keep narration and pacing useful, with a clear link between explanation and visible proof. |
| QA engineer wanting test evidence | Adjacent | Integrate with tests rather than building a second testing framework. |
| Marketer making an occasional launch film | Weaker | Manual polishing tools may provide a shorter route to the desired output. |
| Nontechnical native-app recorder | Weak today | The macOS helper does not deliver the checked browser workflow. |

Recommended message: **Keep product demos current with checked workflows, guided
repairs and reviewable updates.** Keep the README's existing maintenance focus.
Explain the result check and repair with a concrete before-and-after example.
Avoid claiming that checks, CI, local processing or coding agents are unique.

## Current feature assessment

These judgments distinguish an existing capability from the next improvement.
They do not imply that every route received a new end-to-end trial today.

| Existing area | Assessment | Next investment |
|---|---|---|
| Agent creation and shared skills | A practical entry point, supported by recorded maintainer trials. Other products have agent skills too. | Make setup and repeatability easier to establish; preserve one primary first-demo path. |
| `create` and the demonstration toolbar | A useful way to author a task without writing all actions. | Close common interaction gaps and explain unsupported actions immediately. |
| TOML stories and result checks | Readable, versionable and central to the product. Stable step IDs support later comparison. | Fix asynchronous action readiness and explain what each check actually proves. |
| Guided locator repair | One of the strongest pieces of the maintenance workflow. It retains the intended checks and revalidates changes. | Distinguish a genuinely renamed control from a control that has not loaded yet. |
| Studio selected-step editing | A useful focused inspector with a filmstrip, keyboard navigation and representative stills. Desktop and narrow-page checks worked in the local trial. | Make the current job and next action more prominent than the full set of production controls. |
| Undo, saved sessions and external-edit handling | Valuable for people and agents working on the same project. | Preserve these guarantees while simplifying the interface; avoid another history system. |
| Re-cut and partial preview | Useful reductions in iteration work. Full task execution remains separate from selecting the visible cut. | Explain the expected work and keep the automatic choice of re-cut versus capture consistent. |
| Cursor, typing, zoom and title cards | Necessary presentation features, already widely available elsewhere. | Improve the finished default result and focused camera controls before adding more effects. |
| Framing and readability hints | Good machinery already exists, including destination-size inspection. The wide notes template still produces small app text. | Connect a hint to a visible correction and a fresh recording. Cover zoom geometry later. |
| Styles and portable looks | Sufficient starting choices for many short demos. | Maintain compatibility and good presets; defer deeper library management. |
| Beat sequencing and repeated clips | Useful for longer tutorials but adds authoring complexity. | Keep accessible under advanced controls; do not make it part of a first short demo. |
| Narration, auditions and audio mixing | Good support for explaining recurring workflows. Local and custom engines are useful. | Improve a clear default and synchronization feedback; defer a broad audio-production suite. |
| MP4, GIF, subtitles and local export | Ordinary files work well with repository and documentation workflows. | Keep outputs readable, appropriately sized and easy to locate. |
| Documentation screenshots | A particularly strong extension because it reuses checked task evidence. | Add stable links from source tasks to their documentation destinations. |
| Offline tours | Useful portable output, already implemented. | Maintain simple export; defer another elaborate interactive-tour editor. |
| Comparison and paired playback | Strong foundation: exact runs, stable steps, check differences and per-cut seeking. | Explain relevant differences and reduce incidental visual noise. |
| Privacy scanning and review | Useful review assistance, with explicit sampled/full modes and backend limits. | Make coverage understandable and masking easy; preserve human review. |
| PR demo checks and refresh PRs | A substantial part of the product's advantage. Check removals are visible against the base branch. | Add concise change classification and optional team policy for weakened checks. |
| Structured status and job lifecycle | Good recent improvement for CLI, studio and agents sharing the same rules. | Extend this contract for future integrations instead of adding separate workflow logic. |
| Terminal and native capture | VHS is a sensible terminal dependency. One-window macOS capture is a useful helper. | Keep these routes clearly distinct from checked browser projects. |
| Setup, packaging and platform support | Tool checks, probes and wheel CI exist; macOS and Linux have recorded evidence. | Improve reproducible dependencies and installation diagnostics before promising more platforms. |

Relevant implementation and user references:
[story execution](../../src/reshoot/browser.py),
[recording](../../src/reshoot/rec.js),
[repair](../../src/reshoot/repair.py),
[studio](../../src/reshoot/studio.py),
[shared workflow](../../src/reshoot/workflow.py),
[lifecycle ownership](../architecture/state-machines.md),
[studio guide](../../guide/studio.md) and
[project fields](../../guide/projects.md).

## Findings in priority order

### F01 High priority confirmed defect in delayed-control handling

In [browser.py](../../src/reshoot/browser.py), `action()` calls `item.count()` and
rejects any count other than one before its timed Playwright action runs. The
explicit `wait` action waits, but an ordinary click on a not-yet-mounted control
fails immediately. This can turn normal loading into an apparent locator break.

A local synthetic page inserted `#delayed` after 600 ms. A click with a 2,500 ms
timeout failed after **12 ms**, reporting zero matches. The same locator became
visible within the configured timeout. The reproduction invokes the production
action helper directly; no app account or remote service is involved.

Wait for the intended control using one bounded timeout budget before final
uniqueness diagnosis and input. Keep ambiguity failures explicit. Do not solve
this by silently choosing the first match, adding a blanket sleep, or changing
the locator. Verify delayed appearance, a permanently missing control, ambiguity
and replacement during a render. Record the visible wait honestly if it belongs
in the task. Until this is fixed, an explicit `wait` action before the affected
click can handle a control that appears late.

### F02 High priority readable output still requires author diagnosis

The fresh `init` notes final passed three checks and generated a clean sampled
scan. Its README GIF report estimated small app-text samples at **7.0 px at a
640 px viewing width**. Extracted encoded frames showed a small task area and
considerable unused space. Captions were substantially easier to read than the
app content.

This is the `init` template at `1280x720@1`, not every creation route: `create`
uses `960x540@1.5`. A second final at that narrower size also passed all three
checks; its small-text estimate improved to **9.3 px at 640 px**, while retaining
the small-text hint. This supports improving framing guidance rather than merely
increasing pixel density.
The estimate is an editing hint, not a universal readability or accessibility
verdict. See [readability.py](../../src/reshoot/readability.py),
[framing.py](../../src/reshoot/framing.py) and
[the visual guide](../../guide/look.md).

Put a specific correction beside the hint: inspect this export at its destination
width, preview a narrower recording view, show what changes, then record again.
Keep the task and checked result in view. High pixel density improves sharpness;
it does not by itself enlarge text at the final viewing width. Do not introduce
silent cropping as the default correction.

App text and checked-result bounds are currently skipped when camera zoom is
enabled. After the correction workflow works, map bounded result geometry through
zoom or clearly offer the corresponding frame for inspection.

### F03 High priority repeatable state is still a project prerequisite

The existing `[app] reset`, startup readiness and hashed `inputs` are useful.
They do not establish that a login is valid, a reset restores the intended
database, or the second run starts from the same application state. The browser
driver opens a fresh context; the TOML schema has no first-class reusable auth
state option. Login can be scripted in setup, but it is not a guided capability.

Add a bounded repeatability setup: identify the demo environment, reset procedure,
authentication mechanism, fixture inputs and initial visible state. Verify two
consecutive runs. Support local, ignored demo authentication state and environment
references where needed, with actionable expired-session errors. Reuse existing
reset and input machinery rather than inventing a second fixture framework.

This is a competitive gap: Silky documents state and token authentication, and
Demotale documents a saved-browser-session workflow. Their existence makes auth
setup part of the practical baseline for recurring demos.
[Silky authentication](https://github.com/harlamenko/silky-recorder#recording-apps-that-need-a-login),
[Demotale login](https://github.com/pesuto-dev/demotale#apps-behind-a-login).

### F04 High priority strengthen review of the intended proof

Reshoot now records declared checks and compares added and removed checks. The
PR example compares against the accepted record on the base branch, including
when the PR replaces that record. These improvements address part of the previous
review; they should not be presented as missing features.

The remaining problem is understanding the proof. Text already on a page does
not prove a new item persisted. An agent can write the action and an inadequate
assertion. A green run means its declared checks passed, with their stated scope.

Show a short intended outcome beside the exact checks. Use the existing `purpose`
field where it is sufficient. For an action whose promise is persistence, include
an explicit reload or revisit where appropriate. During refresh, distinguish
an app change, a locator repair and a weakened expected result. An optional CI
policy can require explicit acknowledgement of check removal, rather than only
listing it. Keep the default and migration behavior deliberate.

See [check explanations](../../src/reshoot/expectations.py),
[comparison](../../src/reshoot/review.py) and
[the PR workflow](../../examples/github/check.yml).

### F05 Medium priority direct authoring stops at ordinary interactions

The recorder explicitly writes blocking issues for file selection, multiple
choice and drops. TOML replay already supports upload; its authoring path requires
manual source work. Hover, drag and popup workflows also exceed the core action
vocabulary or selected-page model. This limits the apps that can complete the
demonstration workflow without technical repair.

Start with synthetic file upload and multi-select because their boundaries are
concrete. Keep a project-local demo file reference, show what will replay, and
preserve the draft when unsupported. Add hover if actual task examples need it.
Evaluate popup support separately because it affects page ownership, evidence,
cursor coordinates and replay, not just a new action name.

### F06 Medium priority comparison still reports differences more than meaning

Both CLI and studio compare evidence image hashes. Exact hashes are valuable for
identifying artifacts, but a small cursor or timestamp change can produce a visual
difference. A useful reviewer needs to know whether the task, the proof or the
presentation changed.

The two fresh notes finals provide a concrete wording problem: after changing
only the recording view, the generated Markdown says **App or demo data changed:
yes**. The fixture hashes are identical, and comparison says actions, results
and declared checks are unchanged. `inputs_changed` compares the whole input
bundle, including recording configuration, so the current label overstates what
the evidence establishes. Name the changed input category, or use the more
accurate wording **Recording inputs changed** until that breakdown exists.

Present check changes, task changes, observed-result changes and visual-only
changes separately. Add an overlay or wipe using the existing paired frames.
Evaluate perceptual differences or explicitly declared dynamic regions on a
synthetic corpus. Keep them advisory; they must not hide failed checks or change
which output was accepted. Do not build a general visual-regression platform.

### F07 Medium priority make the studio reflect one immediate job

The inspected desktop layout gives the selected step a clear inspector. The
narrow view stacks successfully. Both had no horizontal overflow or page errors
in the local check. There are still several global actions at once: Update
preview, Make final and Record app again, plus multiple production destinations.
On the narrow screenshot, header, journey and step controls occupy much of the
first view before the video.

Promote one next action and retain secondary actions in context. Keep caption,
hold and proof together beside the preview. Explain whether an update will
re-cut or record, using the existing shared workflow result. Keep technical
details in an expandable view. This is a refinement of the current interface,
not evidence that it needs a new desktop shell.

### F08 Medium priority reproducibility needs an explicit environment story

Runs already retain source/input hashes, browser and tool information, and Git
revision details. Do not add these again as a new provenance feature. System
Chrome still changes independently of the pinned Python Playwright package,
and capture timing remains dependent on the application and machine.

Offer a tested, pinned CI recipe or optional container path, recording the exact
dependency choices. Retain a convenient system-browser route for local use.
Improve doctor diagnostics for source checkout versus installed distribution
metadata: this environment imports the reviewed source while installed metadata
reports **0.3.9**. These review checks therefore validate the checkout, not a
clean installation of the 0.3.14 distribution.

### F09 Medium priority the economic advantage needs measurement

The historical ten-case update study establishes assisted feasibility: all ten
finals were owner accepted, five needed demo repairs and two fixture corrections.
Active human effort was not measured. It does not establish a general speedup.
See [validation coverage](../validation/README.md).

Measure initial setup plus several refreshes, including repair and review, against
manual capture and at least one direct script/test-based alternative. Record
failures and abandoned attempts. Separate human effort, agent intervention,
machine time, review time and output usefulness. Independent-user work remains
deferred by the owner; this review does not start recruiting or reverse that
decision.

## Open source competition

Sources were checked November 30, 2026. This table compares documented workflows.
It does not rank measured speed, picture quality, adoption or reliability.

| Project | Documented strengths relevant to this review | Implication for reshoot |
|---|---|---|
| [Demotale](https://github.com/pesuto-dev/demotale) | Playwright test scenarios with assertions; guided cursor and text, MP4/GIF/stills, transcripts, CI and login sessions. | A direct competitor for checked documentation demos. Reshoot must earn its extra project structure through repair and review. |
| [playwright-recast](https://github.com/ThePatriczek/playwright-recast) | Converts existing Playwright traces/video into narrated demos; cursor/zoom, subtitles, CLI, MCP and a recording studio workflow. Release notes include multiple-page recording. | Strong pressure to reuse existing tests. Requiring authors to duplicate all automation in TOML can lose experienced Playwright users. |
| [Silky Recorder](https://github.com/harlamenko/silky-recorder) | JSON scenarios, headless browser capture, cursor, zoom, narration, sound and CI; explicit authentication strategies. | Demos beside code and one-command regeneration already overlap. Authentication ergonomics matter. |
| [DemoForge](https://github.com/DixitRam/Demo-Forge) | Script-driven browser demos, agent skill, browser editor for zoom/caption/cut/voice, CLI export and a manual Chrome extension. | Creation plus editing is not distinctive by itself. Keep reshoot's editing tied to maintained tasks and evidence. |
| [OpenScreen continued](https://github.com/getopenscreen/openscreen) | Desktop capture/editor, captions and transcript cuts, annotations, GPU export, headless CLI, agent skill and MCP. Documents Windows, macOS and Linux. | The strongest broad polishing competitor in this set by documented scope. A CLI and agents no longer separate reshoot. |
| [Voila](https://github.com/halleylabs/voila) | Browser tours, CLI/MCP, local Kokoro narration, per-step voices and a recipe embedded in the MP4. | Local narration and agent inspection are shared territory. Portable source is useful, but reshoot need not embed credentials or full recipes in media. |
| [uat-proof](https://github.com/Jrius4/uat-proof-tools) | Scenario/driver workflow, actual driver pass/fail, narrated stakeholder and QA cuts, evidence reports, web and mobile examples. The README explicitly marks desktop recording as unverified. | Even proof-oriented video is an emerging overlap. Reshoot's advantage must include easier maintenance and review, not just a passing badge. |
| [Cap](https://github.com/CapSoftware/Cap) | Instant sharing and local studio modes, editing, owned storage/self-hosting, comments, transcripts and team workspaces. | Strong for async communication. Reshoot should integrate ordinary files into existing publishing workflows instead of building a hosting company. |
| [Screenity](https://github.com/alyssaxuu/screenity) | Browser capture, annotation, blur, trimming/cropping, cursor emphasis and MP4/GIF/WebM. Its repository distinguishes the extension from Pro platform features. | A simpler substitute for occasional demos. The refresh benefit must repay setup cost. |
| [Reelbird](https://github.com/btahir/reelbird) | Native macOS recording/sharing, polish, CLI and MCP, local/open project workflow and user-owned storage options. | Native convenience is a different competitive battle. Keep native expansion secondary to checked browser maintenance. |
| [VHS](https://github.com/charmbracelet/vhs) | Terminal demos as versioned tape files, generated capture and integration-testing use. | A complement and direct substitute for terminal-only work. Continue using it rather than duplicating it. |
| [demo-studio](https://github.com/AlexAnsart/demo-studio) | Agent skills for Playwright capture, zoom composition, optional ElevenLabs narration, Whisper alignment and captions. | Agent-generated polished footage is becoming common. Maintainable, reviewable updates are the better product story. |

Use the continued OpenScreen project above. The original
[siddharthvaddem repository](https://github.com/siddharthvaddem/openscreen) is archived.
Do not treat its archive as evidence that the continued project is inactive.

The most consequential competitive set is **Demotale, playwright-recast, Silky,
DemoForge and OpenScreen**. The first four overlap with the developer workflow;
OpenScreen raises expectations for polish and convenient editing. This is a
judgment about workflow overlap, not a market-share ranking.

## New capabilities worth adding

| Proposed capability | Why it belongs | Bounded first version and acceptance |
|---|---|---|
| Repeatability preflight | Directly improves every later refresh. | Reuse reset/setup/inputs, add demo auth handling and initial-state checks, and verify two consecutive runs. Errors distinguish setup, auth and task failures. |
| A correction beside readability findings | Turns existing measurements into a useful editing decision. | Open the relevant export at its viewing width, preview a recording-view correction, save/undo, then verify a fresh MP4 and GIF with the same task/checks. |
| A clearer refresh explanation | Makes review cheaper and protects the intended proof. | Separate action/check/result/visual changes, highlight weakened checks, and provide the relevant frame/video interval. |
| A bounded Playwright bridge | Reduces duplicate automation and responds to direct competitors. | Start with explicit named steps and declared proof from one supported Playwright workflow. Export the existing run/evidence contract. Mark imported footage without verified checks as unverified; do not claim arbitrary trace conversion proves assertions. |
| A small demo inventory | Supports the strongest next audience: maintainers of multiple documentation assets. | List configured demos, current source revision, last successful/accepted run, known pending changes and documentation destinations. Distinguish known stale from merely older or unobserved remote state. |
| Searchable chaptered documentation output | Reuses existing beat IDs, captions and time maps. | A static local page with video chapters, transcript and result screenshots, using the existing export bundle and offline-tour machinery. No new hosted service or separate editor. |
| Export a before-and-after release clip | Makes the maintenance workflow visible to people reviewing or announcing a change. | Select the same checked beat from two exact runs and export a labeled comparison clip with retained run references, building on paired playback. Review it as a new export. |
| Optional check-change policy | Makes the current PR check more useful to teams. | A project can explicitly require acknowledgement of removed/changed proof. It supplements execution status and does not automatically accept a run. |

The Playwright bridge should be a feasibility slice after the capture and state
problems are addressed. Prefer an adapter over a general importer for arbitrary
test code. Keep one evidence model so a second capture route does not create
incompatible review and export behavior.

## Investment to defer

Keep existing projects working. There is no usage evidence justifying wholesale
feature removal. Defer expansion of style management, music production, elaborate
tour editing, webcam production, a general timeline, cloud hosting, a VS Code
extension, mobile simulators and Windows/native parity until recurring demand
justifies their support cost.

A thin Mac application is a separate question from native-app recording parity.
The local `MACOS-NATIVE-APP.md` proposal sensibly preserves the Python engine,
Studio and project files while improving project opening and installation.
It could reduce terminal/setup friction for the existing browser product.
Evaluate a bounded packaging prototype after the immediate reliability work:
open a project, edit, preview, export and reopen on a clean Mac. It must own its
dependencies and background processes; a webview alone does not solve setup.
Keep the CLI/CI workflow supported. This is a plausible distribution improvement,
not a reason to rebuild the editor or expand native capture at the same time.

A broad MCP server is also not the immediate missing feature. The new structured
status command already improves the shell-based agent contract. Reconsider a
read-only integration if a concrete client cannot use that contract. Do not
interpret competing MCP servers as proof that reshoot needs one immediately.

Translations can eventually fit maintained documentation, but should reuse the
same task and result checks. Validate narration/fonts/pacing for a real language
need before adding a large localization workflow.

## Suggested implementation sequence

These are work packages, not calendar promises. Effort depends on the chosen
scope and the compatibility cases encountered.

1. **Capture reliability.** Fix F01, retaining strict targeting and bounded
   failure evidence. Verify delayed UI and missing/ambiguous controls.
2. **Readable first output.** Address F02 through the current framing and still
   workflow; inspect actual encoded exports at 640 px and a narrow viewing width.
3. **Repeatable setup.** Address F03 with synthetic authenticated and persistent
   fixtures; require consecutive successful runs before claiming repeatability.
4. **Proof and review.** Address F04/F06 using the existing comparison and PR
   contract; include unchanged reruns, incidental animation, a wrong result, a
   renamed control and deliberately removed checks.
5. **Common authoring gaps.** Add one supported interaction at a time, starting
   with upload/multi-select; retain recoverable unsupported drafts.
6. **Reuse and scale.** Trial the Playwright adapter, then the small demo inventory
   and chaptered documentation output if the earlier workflow is dependable.

Measure completed useful demos, active setup/refresh/repair/review effort, rerun
failure rate, manual source/media edits and willingness to use the saved task on
the next change. Set explicit targets before a comparative trial. A passing test
count, a shorter encode, or another feature does not establish product advantage.

## How to demonstrate the competitive advantage

Use the same synthetic apps and deliverables for reshoot, Demotale,
playwright-recast and a manual OpenScreen workflow. Give each method its natural
authoring route rather than forcing it through reshoot's source format. Start
with a short captioned video and README GIF; assess documentation screenshots
separately where a tool supports them. Keep results for unsupported jobs visible.

| Scenario | What it tests |
|---|---|
| Initial add-and-filter task | Setup effort and the quality of the first useful output. |
| The same task after a renamed control | Diagnosis, repair effort and whether the original proof survives. |
| The control appears late after an API response | Normal asynchronous behavior and unnecessary intervention. |
| The click succeeds but saving returns the wrong result | Whether execution stops with useful evidence rather than producing a misleading success demo. |
| Login expires or reset fails | Clear separation of environment setup from a broken product task. |
| A responsive layout changes while the task still works | Readability correction and useful comparison without needless reauthoring. |
| A check is deliberately weakened or removed | Whether review exposes the loss of proof. |

Measure cumulative active work across creation and several changes. Reshoot's
setup cost is justified only when later repair, editing and review savings repay
it, at acceptable output quality. Include agent time/cost where used and report
the proportion of flows completed without manual media editing. A tool that
correctly refuses a wrong result should receive credit for that behavior, not
be scored as a failed video export.

The clearest future demonstration would show an app change breaking one named
step, the proposed repair retaining the result check, and a refreshed video,
GIF and screenshot reviewed together. That directly demonstrates the maintenance
advantage. A broad feature checklist or an unqualified speed claim does not.
Any public comparison or recording still requires the owner's approval.

## Engineering and maintenance assessment

The lifecycle work is a strength. `journey.py`, `workflow.py` and `jobs.py` separate
source freshness, durable observations and live job transitions. Exact-run media
checks, isolated run folders, deliberate repair and reversible edits are useful
foundations. Preserve the shared CLI/studio/agent capabilities when adding work.

`studio.py` is approximately 2,200 lines and includes server routes, markup and
substantial browser behavior. This increases the cost of changing coupled UI
flows. Extract coherent components when working in those areas, keeping the
shared workflow as the authority. A framework rewrite or one giant persisted
state machine is not justified by this review.

CI already covers macOS/Linux, browser tests and a built-wheel workflow. The next
tests should cover the observed asynchronous-control gap and representative
authenticated/persistent apps. Do not substitute more isolated UI assertions for
end-to-end app state and encoded-frame inspection.

Consider read-only disk-usage reporting and an explicit future retention command
once multiple demos or frequent CI refreshes accumulate. Protect accepted runs,
comparison references and session recovery. Automatic deletion should not be
introduced as a casual side effect of recording.

## Verification and evidence

Fresh checks use only the packaged notes app and a synthetic delayed button.
Local artifacts are under ignored `takes/product-review-2026-11-30/`.

- Fast suite outside the sandbox: **410 passed, 68 deselected**, in 43.76 seconds.
- Browser integration suite outside the sandbox: **68 passed, 410 deselected**,
  in 1,014.84 seconds. Together with the fast suite, all **478 collected tests**
  passed across the two runs. This does not negate the separately reproduced
  delayed-control defect, which is not covered by those tests.
- A fresh wide-template final passed **3 of 3 result checks**, generated an MP4
  and README GIF, and completed a sampled scan with **6 items, 0 flags**. This is
  scan output, not a privacy verdict. Nothing was accepted.
- The production action helper rejected the delayed button after **12 ms** with
  a **2,500 ms** timeout; the button became visible after its 600 ms timer.
- The local studio was inspected at **1440 by 1000** and **390 by 844**. The probe
  reported no page errors or horizontal overflow. Screenshots and encoded MP4/GIF
  frame samples were visually inspected.
- The wide-template README report estimated **7.0 px** small app text and **14.5
  px** minimum caption text at **640 px** viewing width.
- A second final at the creation workflow's `960x540@1.5` size passed **3 of 3
  checks**, scanned **6 items with 0 flags**, and estimated small app text at
  **9.3 px at 640 px**. Both finals remain unaccepted.
- Comparing those finals retained the same four steps and all declared checks.
  Fixture hashes were unchanged, but the Markdown labeled the recording-view
  change as **App or demo data changed**, the wording issue described in F06.
- The installed distribution metadata reports 0.3.9 while source/pyproject is
  the reviewed 0.3.14 checkout. No clean distribution-install claim is made.

Initial sandboxed integration attempts could not start local servers, and doctor
could not use Vision in the sandbox. The reported successful suite and capture
results are the unrestricted reruns. The session restart interrupted the first
test attempt; it is not counted as a pass or a product failure.

The report adds no independent-user trial, competitor execution benchmark,
Windows/Linux runtime trial, native-window capture, narration listening study or
exhaustive security audit. Historical platform and usability evidence retains
the limits stated in the [validation index](../validation/README.md).

## Relationship to the earlier review

The [November 5 review](2026-11-05-product-review.md) correctly identified
repeatability, readability, authoring gaps and review effort. The
[follow-up plan](../plans/2026-11-05-product-improvements.md) records shipped PR
checks, check-change reporting and positioning improvements. The subsequent
lifecycle work also improves status and cancellation. Those are retained as
strengths here.

This review adds a reproduced delayed-control defect, new encoded-output and
studio inspection, and a wider set of direct open source competitors. It raises
the priority of a bounded Playwright bridge while keeping capture reliability,
repeatable state and readable output ahead of it.

## Implementation follow-up

The owner authorized local implementation and commits after this review. The
[implementation ledger](../plans/2026-11-30-review-implementation.md) tracks the
bounded work packages and their validation. The original findings above describe
the reviewed commit, not an assertion that those gaps remain in the current code.
The [synthetic update exercise](../../examples/benchmark/README.md) makes the
first comparative task reproducible; automated machine times do not establish
human effort savings or product superiority. Clean-machine Mac distribution and
independent-user evidence remain separate validation requirements. See the
[implementation validation](../validation/2026-11-30-review-implementation.md) for
observed outcomes and limits.
