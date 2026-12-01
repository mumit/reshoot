# Synthetic update exercise

Run from a source checkout with the browser extra and ffmpeg. This exercise
creates only made-up notes projects under a new output directory:

```bash
uv run python examples/benchmark/run.py --out takes/update-exercise
```

For a direct comparison, clone and build [Demotale](https://github.com/pesuto-dev/demotale),
follow its `agent-guide` and install its Playwright browser, then pass the built
checkout with `--demotale /path/to/demotale`. No competitor source is copied into
this repository. Run one exercise at a time on an otherwise idle machine.

Both workflows save and filter the same note using equivalent accessible
handles and three result checks. Cases cover the initial app, a renamed search
control, a search control delayed four seconds after save and a save returning the wrong content. A failed
run is retained. Reshoot attempts its suggested locator repair; the Demotale
scenario receives an explicit locator edit. Both rerun the same proof. The
baseline and repaired refresh also ask Demotale to record MP4/GIF, rather than treating its check-only
frames as video delivery.

`results.json` records exact tool revisions, operation, exit status and machine
wall time. Reshoot's preview includes encoding; Demotale's check does not. These
are different work scopes. Dependency setup, authoring, active human effort,
agent cost, manual capture, review time and output usefulness are not measured;
their fields stay null. No ranking or speedup follows from these times.

Inspect the logs and media. Do not count a wrong-result refusal as a bad export,
or a command returning zero as human acceptance. This exercise does not replace
an independently observed comparison with Demotale, playwright-recast and manual
OpenScreen work. Independent-user recruitment remains deferred. All artifacts
stay local and unaccepted.
