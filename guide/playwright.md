# Reuse an explicit Playwright task

Keep one synchronous task function for a Playwright test and a reshoot story.
The first adapter supports exact CSS, test-id and role locators; click, fill,
press, check/uncheck, labeled select, hover and a local upload. Declare each
step's intended result and finish its actions before its checks.

See [the synthetic notes task](../examples/playwright/task.py). It defines:

```python
def demo(page, expect, step):
    page.goto('http://127.0.0.1:8765/')
    with step('save', purpose='New note appears'):
        page.locator('#text').fill('Pick up the bikes')
        page.locator('#text').press('Enter')
        expect(page.locator('#list')).to_contain_text('Pick up the bikes')
    with step('search', purpose='Only the matching note remains', caption='Find a note'):
        page.locator('#q').fill('bike')
        expect(page.locator('#list li')).to_have_count(1)
        expect(page.locator('#list li')).to_contain_text('Pick up the bikes')
```

A normal Playwright test calls `demo(page, expect, step)` with its real page,
Playwright's `expect`, and a context manager that yields once for each named step.
Export the same trusted task:

```bash
reshoot playwright task.py --out demo/imported.toml
```

Set the project's `[[take]] web = "imported.toml"`, keep the task source in
`inputs` to track updates, and run `reshoot preview demo/reshoot.toml`. Check
that your cut uses the imported beat IDs, then inspect and review the video as
usual. Export alone does not run checks or create verified footage.

Supported expectations: `to_contain_text`, `to_have_count`, `to_be_visible`,
`to_have_value`, `to_be_checked(checked=True|False)`. Supported locator methods:
`locator(css)`, `get_by_test_id(id)`, `get_by_role(role, name=..., exact=True)`.
Pass `exact=True` with a role name: reshoot matches the whole name, while
Playwright otherwise matches part of it.
`select_option(label=...)` accepts one label or a list. Uploads use paths relative
to the storyboard within its folder. Use only synthetic files and data.

The adapter executes your Python file. Use a trusted task you would run as a
test. It stops on unsupported APIs, asynchronous tasks, nested steps, input after
a step's checks, or missing proof. Existing output files are kept. Branching on
DOM state, arbitrary JavaScript, traces, popup ownership and general test-suite
conversion are outside this first version. Imported media without declared and
executed checks is never labeled as checked evidence.
