"""Run against a compiled form-check page; API calls are stubbed, never sent live."""
import asyncio
import json
import os
from pathlib import Path
from playwright.async_api import async_playwright, expect

BASE = os.environ.get('FORM_CHECK_URL', 'http://localhost:4189/tests/form-check.html')
OUT = Path(os.environ.get('FORM_CHECK_OUTPUT', '/tmp/browser/permanent-forms'))

async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        for width in [320, 390, 768, 1280]:
            for theme in ['light', 'dark']:
                context = await browser.new_context(viewport={'width': width, 'height': 1800})
                page = await context.new_page()
                errors, submissions = [], []
                page.on('pageerror', lambda e: errors.append(str(e)))
                page.on('console', lambda m: errors.append(m.text) if m.type == 'error' else None)
                async def stub(route):
                    request = route.request
                    if request.method == 'POST' and request.url.endswith('/api/applications'):
                        submissions.append(request.post_data)
                        body = {'id': 'test-application', 'status': 'review', 'program_name': 'Test internship', 'created_at': '2026-12-20T00:00:00Z', 'requires_minor_review': True, 'documents_sent': False}
                    elif '/api/programs/' in request.url:
                        body = {'id': 'test-program', 'name': 'Test internship', 'company': 'MTN Ghana', 'status': 'open', 'deadline': None}
                    elif 'documents' in request.url or '/api/work-study/mine' in request.url:
                        body = []
                    else:
                        body = {}
                    await route.fulfill(status=200, content_type='application/json', body=json.dumps(body))
                await page.route('**/api/**', stub)
                try:
                    for mode in ['portal=internship', 'portal=internship&program=test-program', 'dialog', 'dialog&program=test-program']:
                        await page.goto(BASE+'?'+mode, wait_until='domcontentloaded')
                        await page.evaluate('(t)=>document.documentElement.dataset.theme=t', theme)
                        index_field = page.get_by_label('Index Number *')
                        await expect(index_field).to_have_attribute('type', 'text')
                        assert await index_field.get_attribute('inputmode') in (None, 'text')
                        choice = page.get_by_role('combobox', name='Proposed organizations (optional)')
                        await expect(choice).to_be_visible()
                        await expect(choice).to_have_value('')
                        await expect(page.get_by_text('Optionally select a company from here', exact=True)).to_be_visible()
                        await choice.select_option(label='MTN Ghana')
                        await expect(choice).to_have_value('MTN Ghana')
                        await choice.select_option(label='Coca-Cola Bottling Company of Ghana')
                        await expect(choice).to_have_value('Coca-Cola Bottling Company of Ghana')
                        await choice.screenshot(path=str(OUT/f'{width}-{theme}-{mode.replace("&", "-").replace("=", "-")}.png'))
                        assert await page.evaluate('document.documentElement.scrollWidth<=window.innerWidth'), 'page overflow'
                        assert await page.evaluate('Array.from(document.querySelectorAll("input,select")).filter(e=>e.getBoundingClientRect().width>0).every(e=>{let a=e.getBoundingClientRect(),b=e.parentElement.getBoundingClientRect();return a.right<=b.right+2&&a.width<=b.width+2})'), 'field overflow'
                        await page.reload(wait_until='domcontentloaded')
                        await expect(page.get_by_role('combobox', name='Proposed organizations (optional)')).to_be_visible()
                        if mode == 'portal=internship':
                            await page.get_by_role('button', name='Close internship application').click()
                            await page.get_by_role('button', name='Open and Apply', exact=True).click()
                            await expect(choice).to_be_visible()
                    for company, index_number in [('MTN Ghana', 'AB/2026-004 2'), ('', '0012345')]:
                        await page.goto(BASE+'?portal=internship', wait_until='domcontentloaded')
                        for label, value in [('First Name *','Test'),('Last Name *','Applicant'),('Phone Number *','0541234567'),('Program / Course of Study *','Computing'),('Index Number *',index_number),('Company / Organization Name *','MTN Ghana'),('Company Address *','Accra')]:
                            await page.get_by_label(label).fill(value)
                        await expect(page.get_by_label('Index Number *')).to_have_value(index_number)
                        await page.locator('input[type=date]').fill('2016-01-01')
                        await page.get_by_label('Male', exact=True).check()
                        await page.get_by_label('Institution Name *').select_option(label='University of Ghana')
                        await page.get_by_label('Year of Study *').select_option(label='Level 100')
                        await page.get_by_role('combobox', name='Proposed organizations (optional)').select_option(company)
                        await page.get_by_role('checkbox').check()
                        await page.get_by_role('button', name='Submit application', exact=False).click()
                        await expect(page.get_by_role('heading', name='Application Submitted Successfully')).to_be_visible()
                        assert 'name="suggested_company"\r\n\r\n'+company+'\r\n' in submissions[-1], 'selected company not submitted'
                        assert f'name="student_index_number"\r\n\r\n{index_number}\r\n' in submissions[-1], 'index number changed during submission'
                        assert 'name="personal_internship"' in submissions[-1], 'personal application changed'
                        await expect(page.get_by_text('Application status: Under Review', exact=True)).to_be_visible()
                    await page.goto(BASE+'?portal=work-study', wait_until='domcontentloaded')
                    await expect(page.get_by_label('Full name')).to_be_visible()
                    await expect(page.get_by_role('button', name='Submit registration')).to_be_enabled()
                    await page.get_by_label('Preferred role').select_option(index=1)
                    assert await page.evaluate('document.documentElement.scrollWidth<=window.innerWidth'), 'work-study overflow'
                    assert not errors, errors
                    print('PASS', width, theme, 'personal/program/dialog selection, reload, optional submission, review hold and Work and Study')
                except Exception:
                    print(await page.locator('body').aria_snapshot())
                    await page.screenshot(path=str(OUT/'failure.png'))
                    raise
                await context.close()
        await browser.close()

asyncio.run(main())
