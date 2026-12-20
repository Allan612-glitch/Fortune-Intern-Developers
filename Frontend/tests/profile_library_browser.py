"""Build profile-library-check.config.ts and serve its output on port 4191.
Uses sample API responses only. OS print and font checks are intercepted; no live uploads, approvals or deletions.
"""
import asyncio
import io
import json
import os
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from pypdf import PdfWriter
from playwright.async_api import async_playwright, expect

BASE = os.environ.get('PROFILE_CHECK_URL', 'http://localhost:4191/tests/profile-library-check.html')
OUT = Path('/tmp/browser/profile-library')
writer = PdfWriter()
writer.add_blank_page(width=200, height=200)
buffer = io.BytesIO()
writer.write(buffer)
PDF = buffer.getvalue()

def application(id, **changes):
    return {'id':id,'program_name':id,'status':'accepted','created_at':'2026-12-20T00:00:00Z','host_company_name':'Sample organization','documents_sent':True,'supervisor_assessment_filename':'signed-assessment.pdf','certificate_approved':True,'internship_start_date':'2026-10-01','internship_end_date':'2026-12-01','resume_filename':'application-cv.pdf', **changes}

async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        for width in [320,390,768,1280]:
            for theme in ['light','dark']:
                context = await browser.new_context(viewport={'width':width,'height':1800},accept_downloads=True)
                await context.add_init_script("FontFaceSet.prototype.load=async function(){return [{}]};FontFaceSet.prototype.check=function(){return true};window.print=function(){parent.document.body.dataset.printInvoked='true'};")
                page = await context.new_page()
                errors, requests = [], []
                page.on('pageerror', lambda e:errors.append(str(e)))
                page.on('console',lambda m:errors.append(m.text) if m.type=='error' else None)
                records = [application('Ready internship'),application('Assessment pending',certificate_approved=False),application('Upload assessment',supervisor_assessment_filename=None,certificate_approved=False),application('Rejected',status='rejected',certificate_approved=False)]
                documents = [{'id':'profile-doc','filename':'profile-cv.pdf','file_size':len(PDF),'content_type':'application/pdf','created_at':'2026-12-20T00:00:00Z'}]
                fail = False
                async def stub(route):
                    nonlocal fail
                    req=route.request; path=urlparse(req.url).path
                    requests.append((req.method,path,urlparse(req.url).query))
                    if path=='/api/applications':
                        if fail:
                            fail=False
                            await route.fulfill(status=503,content_type='application/json',body=json.dumps({'detail':'Application list temporarily unavailable'})); return
                        query=parse_qs(urlparse(req.url).query); offset=int(query.get('offset',['0'])[0]); limit=int(query.get('limit',['100'])[0]); body=records[offset:offset+limit]
                    elif path.endswith('/certificate'):
                        await route.fulfill(status=200,content_type='text/html',body='<html><body><div id="sheet">Sample completion certificate</div><div class="tgrid"><input data-field="name" value="Sample Student"><input data-field="certno" value="TEST"></div></body></html>'); return
                    elif path=='/api/profile/documents' and req.method=='POST':
                        body={'id':'new-doc','filename':'new-document.docx','file_size':16,'content_type':'application/vnd.openxmlformats-officedocument.wordprocessingml.document','created_at':'2026-12-20T00:00:00Z'}; documents.insert(0,body)
                    elif path.endswith('/download'):
                        await route.fulfill(status=200,content_type='application/pdf',body=PDF);return
                    elif path.startswith('/api/profile/documents/') and req.method=='DELETE':
                        documents[:]=[d for d in documents if d['id']!=path.split('/')[-1]];body={}
                    elif path=='/api/profile/documents':body=documents
                    elif path=='/api/profile':body={'university':'University of Ghana','major':'Computing','skills':'Writing','experience':[],'year_of_study':2,'career':None}
                    elif path=='/api/dashboard':body={'profile_completion':80}
                    elif 'preferences' in path:body={'email_notifications':True,'sms_notifications':False,'opportunity_alerts':True}
                    else:body={}
                    await route.fulfill(status=200,content_type='application/json',body=json.dumps(body))
                await page.route('**/api/**',stub)
                try:
                    await page.goto(BASE,wait_until='domcontentloaded');await page.evaluate('(t)=>document.documentElement.dataset.theme=t',theme)
                    await expect(page.get_by_role('tab',name='Profile',exact=True)).to_have_attribute('aria-selected','true')
                    await page.get_by_role('tab',name='Profile',exact=True).focus();await page.keyboard.press('ArrowRight')
                    await expect(page.get_by_role('tab',name='Certificates',exact=True)).to_have_attribute('aria-selected','true')
                    approved=page.get_by_role('region',name='Approved certificates',exact=True);progress=page.get_by_role('region',name='In-progress applications',exact=True)
                    await expect(approved.get_by_role('heading',name='Ready internship')).to_be_visible()
                    await expect(progress.get_by_role('heading',name='Assessment pending')).to_be_visible()
                    await expect(progress.get_by_role('heading',name='Rejected')).to_have_count(0)
                    assert await approved.evaluate("(e)=>e.nextElementSibling.getAttribute('aria-label') === 'In-progress applications'")
                    await expect(progress.get_by_role('button',name='Print / Save certificate as PDF')).to_have_count(0)
                    await approved.get_by_role('button',name='Print / Save certificate as PDF',exact=True).click();await expect(page.locator('body')).to_have_attribute('data-print-invoked','true')
                    await expect(approved.get_by_role('link',name='View application')).to_have_attribute('href','/app/applications?ref=Ready+internship')
                    assert await page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                    await page.get_by_role('tabpanel',name='Certificates',exact=True).screenshot(path=str(OUT/f'{width}-{theme}-certificates.png'))
                    await page.get_by_role('tab',name='Documents',exact=True).click()
                    panel=page.get_by_role('tabpanel',name='Documents',exact=True)
                    await expect(panel.get_by_text('profile-cv.pdf',exact=True)).to_be_visible()
                    await expect(panel.get_by_text('Submitted supervisor assessment:',exact=True)).to_have_count(3)
                    await expect(panel.get_by_role('link',name='View application documents').first).to_have_attribute('href','/app/applications?ref=Ready+internship')
                    await page.get_by_role('button',name='Actions for profile-cv.pdf',exact=True).click()
                    async with page.expect_download() as info:await page.get_by_role('button',name='Download',exact=True).click()
                    download=await info.value;await download.save_as(OUT/'profile-cv.pdf');assert (OUT/'profile-cv.pdf').read_bytes()==PDF
                    await page.get_by_role('button',name='Actions for profile-cv.pdf',exact=True).click()
                    async with page.expect_popup() as info:await page.get_by_role('button',name='Preview PDF',exact=True).click()
                    popup=await info.value
                    await expect(popup).to_have_url(__import__('re').compile(r'blob:.*'));await popup.close()
                    await panel.locator('input[type=file]').set_input_files({'name':'new-document.docx','mimeType':'application/vnd.openxmlformats-officedocument.wordprocessingml.document','buffer':b'sample document'})
                    await expect(panel.get_by_text('new-document.docx',exact=True)).to_be_visible()
                    await expect(panel.get_by_text('DOCX · Profile upload',exact=True)).to_be_visible()
                    await page.get_by_role('button',name='Actions for new-document.docx',exact=True).click();await page.get_by_role('button',name='Delete',exact=True).click();await expect(panel.get_by_text('new-document.docx',exact=True)).to_have_count(0)
                    assert await page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                    await panel.screenshot(path=str(OUT/f'{width}-{theme}-documents.png'))
                    await page.get_by_role('button',name='Edit profile',exact=True).click();await expect(page.get_by_role('dialog',name='Edit Profile',exact=True)).to_be_visible();await page.get_by_role('button',name='Close edit profile dialog').click()
                    records=[];await page.get_by_role('tab',name='Certificates',exact=True).click();await expect(approved.get_by_text('No approved certificates yet.',exact=False)).to_be_visible()
                    fail=True;await page.get_by_role('button',name='Refresh certificates').click();await expect(page.get_by_role('alert')).to_contain_text('Application list temporarily unavailable');await page.get_by_role('button',name='Try again',exact=True).click();await expect(approved.get_by_text('No approved certificates yet.',exact=False)).to_be_visible()
                    # Existing endpoint paginates: ensure a ready certificate beyond first 200 is visible.
                    records=[application(f'Closed {n}',status='rejected',certificate_approved=False) for n in range(200)]+[application('Older approved certificate')]
                    await page.get_by_role('button',name='Refresh certificates').click();await expect(approved.get_by_role('heading',name='Older approved certificate')).to_be_visible()
                    assert any(q=='limit=200&offset=200' for _,_,q in requests)
                    await page.reload(wait_until='domcontentloaded');await expect(page.get_by_role('tab',name='Profile',exact=True)).to_have_attribute('aria-selected','true');await page.get_by_role('tab',name='Documents',exact=True).click();await expect(page.get_by_text('profile-cv.pdf',exact=True)).to_be_visible()
                    assert not any('/admin/' in path for _,path,_ in requests)
                    # The deliberate 503 above is the only expected console error.
                    assert not [e for e in errors if '503' not in e],errors
                    print('PASS',width,theme,'tabs, approved/progress, print invocation, profile upload/download/preview/delete, application links, empty/retry, pagination, reload')
                except Exception:
                    print(await page.locator('body').aria_snapshot());await page.screenshot(path=str(OUT/'failure.png'));raise
                await context.close()
        await browser.close()
asyncio.run(main())
