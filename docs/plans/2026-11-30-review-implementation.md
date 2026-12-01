# Product review implementation

The owner authorized implementing the November 30 review and making focused local
commits. The review is committed as `28ab3ad`. Preserve existing project formats,
checked results, reversible edits and exact-run review. Use synthetic fixtures.
Do not push, publish, accept demonstration media or recruit outside users.

## Work packages

- [x] Capture: delayed controls and one bounded action-readiness budget.
      Seven targeted browser checks pass, including delayed attachment, missing
      and ambiguous controls, blocked actions and cumulative readiness timeout.
- [x] Readability: correction beside findings, destination inspection, reversible
      recording-view preview and measured camera-zoom geometry.
      Complete-task trial and stale/apply/Undo guards passed; 48 focused fast
      checks pass. The studio trial plays, saves and undoes in a headless browser
      with no page errors or mobile overflow. Rebuilt and inspected the visual
      gallery and encoded samples. Trial artifacts remain under ignored takes/.
- [x] Repeatability: demo auth, environment references, initial-state checks,
      reset diagnostics and two consecutive checked runs.
      Three real browser integrations pass, including two runs of a persistent
      authenticated fixture, expired login, reset failure and origin-scoped
      headers. 106 focused fast checks pass. Private saved state is excluded
      from source history and exports; the repeatability result stays local.
- [x] Proof: editable intended outcomes beside exact checks and retained checks.
- [x] Comparison: input categories, task/check/result/visual classification,
      frame wipe and advisory perceptual feedback.
- [x] CI: optional acknowledgement policy for changed or removed checks.
      Real two-capture comparison plays both exports and wipes original frames
      on desktop/mobile without page errors. Synthetic image corpus separates
      cursor-sized changes, redesigns and different dimensions. Proof tests
      verify initial checks, rerender stability, further removals and legacy
      migration. 58 focused fast checks plus documentation checks pass.
- [x] Authoring: synthetic file upload, multi-select and hover with recoverable
      unsupported actions; evaluate popup ownership explicitly.
      29 focused fast checks and two real browser author/replay checks pass.
      Popup ownership remains explicitly unsupported: another tab needs separate
      cursor, timing, evidence and check ownership. Drafts block instead of
      silently discarding it. This evaluation does not add general popup capture.
- [x] Studio: one prominent next action and contextual secondary tools.
- [x] Environment: pinned browser/CI path and source-install diagnostics.
      44 workflow/studio checks and the real desktop/mobile comparison pass.
      The pinned Chromium 145.0.7632.6 records and verifies native input; doctor
      source diagnostics and selection precedence are covered by focused tests.
      The CI input is implemented locally; hosted CI has not been run.
- [x] Playwright: bounded explicit-step adapter using the same run/evidence model.
      A shared synthetic task passes real Playwright assertions and exports to
      a storyboard whose native recording passes the same declared checks.
      Unsupported calls and input after assertions preserve the output.
- [x] Inventory: configured demos, source freshness, runs and documentation links.
- [x] Documentation: local chaptered video with searchable transcript and screens.
- [x] Release clips: checked before-and-after beat export with source references.
- [x] Storage: read-only usage and explicit retention protecting referenced runs.
      Encoded synthetic clips have the expected video geometry and no audio;
      exact source bindings remain unchanged. Offline search/seek passes with
      no network requests or page errors on a narrow page. Storage tests cover
      accepted/recent/recut/export protection, no-write inspection and stale-plan
      rejection. Real notes deliverables are checked in integrated validation.
- [x] Mac packaging: thin application prototype retaining the engine and Studio.
      Built and moved an ad-hoc signed bundle containing standalone Python,
      engine/browser dependencies, pinned Chromium and relocated encoding
      libraries. Bundled doctor, notes preview and owned Studio shutdown pass
      with isolated HOME/PATH. Native WKWebView opens and plays the synthetic
      project; inspected only its window. Clean-machine validation is outstanding.
- [x] Evidence: synthetic update benchmark, integrated regression checks, encoded
      frame inspection, documentation links/examples and plugin validation.

Update this checklist with the commits and evidence as each package is finished.
Explicitly deferred expansions in the review remain deferred. Clean-machine Mac
installation and independent-user evidence require environments or people beyond
this checkout; do not label local validation as either of them.

## Validation outcome

The [validation record](../validation/2026-11-30-review-implementation.md) records
453 fast tests and coverage of all 78 distinct browser cases across regression
and focused reruns. The final synthetic exercise verifies baseline delivery,
changed-control refusal and repair, a four-second control delay after saving,
and wrong-result refusal in reshoot and Demotale. It does not establish speed or
picture-quality superiority. New notes finals, chapters, clip, inventory,
retention and the relocated packaged engine pass local integration. Plugin
validation and documentation checks pass. No media was accepted for sharing.

## External validation still blocked

A separate clean Mac, timed human/manual comparisons and hosted CI evidence
cannot be supplied by this checkout alone. Independent-user recruitment remains
deferred. Hosted publication requires the owner's explicit authorization; none
was requested or performed. These are outstanding evidence, not completed tests.
All bounded local implementation packages above are committed. Explicitly
deferred expansions in the original review remain deferred.
