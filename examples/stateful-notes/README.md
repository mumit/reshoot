# Persistent synthetic notes

This fixture tests demo reset, authentication and consecutive recordings. It uses
only invented notes. Copy `app.py` into a private test project and run
`python3 app.py reset` before starting `python3 app.py PORT`.

The HTML is public. Its API expects the deliberately public header
`Authorization: synthetic-example-token`. Set `RESHOOT_DEMO_TOKEN` to that value
and reference it from `[auth.headers]` in a storyboard. The server keeps notes in
`notes.json` beside its script. Reset touches only that file.

Check that `#ready` contains `Ready`, then that `#list li` has count zero before
the task. Add a made-up note and check its text and count. Two runs with reset
should pass; disabling reset should fail the next initial-state check.
