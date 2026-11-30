"""Shared synchronous task. Replace URL with the synthetic notes server URL."""
URL = 'http://127.0.0.1:8765/'


def demo(page, expect, step):
    page.goto(URL)
    with step('save', purpose='The new synthetic note appears in the list', caption='Save a note'):
        page.locator('#text').fill('Pick up the bikes')
        page.locator('#text').press('Enter')
        expect(page.locator('#list')).to_contain_text('Pick up the bikes')
    with step('search', purpose='Only the matching synthetic note remains', caption='Find a note'):
        page.locator('#q').fill('bike')
        expect(page.locator('#list li')).to_have_count(1)
        expect(page.locator('#list li')).to_contain_text('Pick up the bikes')
    with step('end', purpose='Hold the checked result', hold=.5):
        expect(page.locator('#list li')).to_have_count(1)
