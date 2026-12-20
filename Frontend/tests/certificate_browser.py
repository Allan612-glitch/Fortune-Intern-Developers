"""Compiled fixture regression: sample applications only; no live approvals or uploads.
Build with certificate-check.config.ts, serve /tmp/fin-certificate-check on port 4190,
then run this script. Printing is intercepted; browser Save as PDF remains user-controlled.
"""
import asyncio
import json
import os
from pathlib import Path
from playwright.async_api import async_playwright, expect

BASE = os.environ.get('CERTIFICATE_CHECK_URL', 'http://localhost:4190/tests/certificate-check.html')
OUT = Path('/tmp/browser/certificate-clarity')
CASES = [
    ('submitted', False, '', False, 'Available after internship completion and approval'),
    ('accepted', False, '', False, 'Awaiting placement documents'),
    ('accepted', True, '', False, 'Supervisor assessment required'),
    ('accepted', True, 'signed-assessment.pdf', False, 'Awaiting certificate approval'),
    ('accepted', True, 'signed-assessment.pdf', True, 'Certificate ready'),
    ('review', True, 'signed-assessment.pdf', True, 'Available after internship completion and approval'),
    ('accepted', False, 'signed-assessment.pdf', True, 'Awaiting placement documents'),
    ('accepted', True, '', True, 'Supervisor assessment required'),
]

async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        for width in [320, 390, 768, 1280]:
            for theme in ['light', 'dark']:
                context = await browser.new_context(viewport={'width': width, 'height': 1800})
                page = await context.new_page()
                errors, certificate_requests = [], []
                page.on('pageerror', lambda e: errors.append(str(e)))
                page.on('console', lambda m: errors.append(m.text) if m.type == 'error' else None)
                # The fixture certificate has no external fonts. Only intercept font checks
                # and the OS print dialog, not the app's certificate preparation function.
                await context.add_init_script('''
                    FontFaceSet.prototype.load = async function(){return [{}]};
                    FontFaceSet.prototype.check = function(){return true};
                    window.print = function(){ parent.document.body.dataset.printInvoked='true'; };
                ''')
                record = {}
                async def stub(route):
                    url = route.request.url
                    if url.endswith('/certificate'):
                        certificate_requests.append(url)
                        await route.fulfill(status=200, content_type='text/html', body='<html><body><div id="sheet">Sample completion certificate</div><div class="tgrid"><input data-field="name" value="Sample Student"><input data-field="certno" value="FIN/CERT/TEST"></div></body></html>')
                        return
                    if '/history' in url:
                        body = []
                    elif '/api/student/placements' in url:
                        body = [{'id': 'placement-test', 'application_id': 'certificate-test', 'title': 'Sample internship', 'employer': 'Sample organization', 'status': 'accepted', 'supervisor': '', 'start_date': None, 'end_date': None, 'certificate_approved': record.get('certificate_approved', False), 'placement_files_available': False}]
                    elif url.endswith('/assessment'):
                        record['supervisor_assessment_filename'] = 'signed-assessment.pdf'
                        record['certificate_approved'] = False
                        body = record
                    elif '/api/applications' in url:
                        body = [record]
                    else:
                        body = {}
                    await route.fulfill(status=200, content_type='application/json', body=json.dumps(body))
                await page.route('**/api/**', stub)
                try:
                    for index, (status, documents, assessment, approved, expected) in enumerate(CASES):
                        record = {'id': 'certificate-test', 'program_name': 'Sample internship', 'status': status, 'created_at': '2026-12-20T00:00:00Z', 'host_company_name': 'Sample organization', 'applicant_name': 'Sample Student', 'student_index_number': 'TEST-001', 'documents_sent': documents, 'supervisor_assessment_filename': assessment, 'certificate_approved': approved}
                        await page.goto(BASE, wait_until='domcontentloaded')
                        await page.evaluate('(t)=>document.documentElement.dataset.theme=t', theme)
                        await page.get_by_role('button', name='Sample internship', exact=False).click()
                        await expect(page.get_by_text('Completion certificate:', exact=True)).to_be_visible()
                        await page.get_by_role('button', name='View certificate and application' if expected == 'Certificate ready' else 'Track application', exact=True).click()
                        section = page.get_by_role('region', name='Completion certificate', exact=True)
                        await expect(section.get_by_role('status')).to_have_text(expected)
                        assert await section.locator('ol li').count() == 4
                        action = section.get_by_role('button', name='Print / Save certificate as PDF', exact=True)
                        await expect(action).to_have_count(1 if expected == 'Certificate ready' else 0)
                        assert await page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                        assert await section.evaluate('(e)=>e.scrollWidth <= e.clientWidth+1')
                        if expected == 'Certificate ready':
                            await action.click()
                            await expect(page.locator('body')).to_have_attribute('data-print-invoked', 'true')
                            await expect(action).to_be_enabled()
                            await section.screenshot(path=str(OUT/f'{width}-{theme}-ready.png'))
                        elif index == 2:
                            await page.get_by_role('dialog').locator('input[type=file]').set_input_files({'name': 'signed-assessment.pdf', 'mimeType': 'application/pdf', 'buffer': b'%PDF-1.4 sample assessment'})
                            await page.get_by_role('button', name='Submit supervisor assessment', exact=True).click()
                            await expect(page.get_by_role('region', name='Completion certificate').get_by_role('status')).to_have_text('Awaiting certificate approval')
                        await page.get_by_role('button', name='Close application details').click()
                        await page.reload(wait_until='domcontentloaded')
                        await expect(page.get_by_role('heading', name='My applications', exact=True)).to_be_visible()
                    record['certificate_approved'] = True
                    await page.goto(BASE+'?placements', wait_until='domcontentloaded')
                    await page.get_by_role('button', name='Sample internship', exact=False).click()
                    await page.get_by_role('button', name='Print / Save certificate as PDF', exact=True).click()
                    await expect(page.locator('body')).to_have_attribute('data-print-invoked', 'true')
                    assert len(certificate_requests) == 2
                    assert not errors, errors
                    print('PASS', width, theme, 'eight certificate states, assessment submission, reload, application and placement print invocation')
                except Exception:
                    print(await page.locator('body').aria_snapshot())
                    await page.screenshot(path=str(OUT/'failure.png'))
                    raise
                await context.close()
        await browser.close()

asyncio.run(main())
