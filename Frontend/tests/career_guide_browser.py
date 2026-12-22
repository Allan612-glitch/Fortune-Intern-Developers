"""Run with the frontend served at CAREER_GUIDE_CHECK_URL (default localhost:4195).
Sample authenticated API responses only; no live account or record changes.
"""
import asyncio,json,os
from pathlib import Path
from playwright.async_api import async_playwright,expect
OUT=Path('/tmp/browser/career-guide')
async def main():
 async with async_playwright() as p:
  browser=await p.chromium.launch(headless=True)
  for width in [320,411,768,1280]:
   context=await browser.new_context(viewport={'width':width,'height':1800},accept_downloads=True)
   page=await context.new_page();errors=[]
   page.on('pageerror',lambda e:errors.append(str(e)))
   page.on('console',lambda m:errors.append(m.text) if m.type=='error' else None)
   async def stub(route):
    path=route.request.url.split('/api/')[-1].split('?')[0]
    body={'name':'Sample Student','email':'sample@example.com','is_admin':False,'staff_permissions':[]} if path=='auth/me' else {'university':'University of Ghana'} if path=='profile' else []
    await route.fulfill(status=200,content_type='application/json',body=json.dumps(body))
   await page.route('**/api/**',stub)
   try:
    await page.goto(os.environ.get('CAREER_GUIDE_CHECK_URL','http://localhost:4195'),wait_until='domcontentloaded')
    await page.evaluate("sessionStorage.setItem('fortune-intern-access-token','sample-local-session');localStorage.setItem('fin_cookie_consent','necessary')")
    await page.reload(wait_until='domcontentloaded')
    await expect(page.get_by_role('button',name='Pause slideshow',exact=True)).to_be_visible()
    await page.get_by_role('button',name='Pause slideshow',exact=True).click()
    # Carousel selection buttons use the doorway title.
    await page.get_by_role('button',name='Go to Career Guide',exact=True).click()
    await page.get_by_role('button',name='Read the guide',exact=True).click()
    dialog=page.get_by_role('dialog',name='FIN Career Guide — curriculum',exact=True)
    await expect(dialog).to_be_visible()
    await expect(dialog.get_by_text('Download curriculum (.txt)',exact=True)).to_have_count(0)
    button=dialog.get_by_role('button',name='Download',exact=True)
    await button.click();await expect(dialog.get_by_role('link',name='PDF',exact=True)).to_be_visible()
    await page.screenshot(path=str(OUT/f'{width}-menu.png'))
    rect=await dialog.get_by_role('link',name='PDF',exact=True).bounding_box();assert rect['x']>=0 and rect['x']+rect['width']<=width
    await page.keyboard.press('Escape');await expect(button).to_have_attribute('aria-expanded','false');await expect(dialog).to_be_visible();await expect(button).to_be_focused()
    for name,ext in [('PDF','pdf'),('PowerPoint (PPTX)','pptx')]:
     await button.click()
     async with page.expect_download() as info:await dialog.get_by_role('link',name=name,exact=True).click()
     download=await info.value;assert download.suggested_filename==f'FIN_Career_Guide_Curriculum.{ext}'
     f=OUT/f'{width}-curriculum.{ext}';await download.save_as(f)
     assert f.read_bytes()==(Path(__file__).resolve().parents[1]/f'public/downloads/FIN_Career_Guide_Curriculum.{ext}').read_bytes()
     await expect(button).to_have_attribute('aria-expanded','false')
    await button.click();await dialog.get_by_role('heading',name='Contemporary sources and references',exact=True).click();await expect(button).to_have_attribute('aria-expanded','false')
    assert not errors,errors
    print('PASS',width,'menu, Escape, outside click, PDF and PPTX downloads')
   except Exception:
    print(await page.locator('body').aria_snapshot());await page.screenshot(path=str(OUT/'failure.png'));raise
   await context.close()
  await browser.close()
asyncio.run(main())
