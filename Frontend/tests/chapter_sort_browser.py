import asyncio,json,os
from pathlib import Path
from playwright.async_api import async_playwright,expect
ROOT=Path(os.environ.get('CHAPTER_SORT_FRONTEND', str(Path(__file__).resolve().parents[1])))
OUT=Path(__file__).parent
chapters=json.loads((ROOT/'src/pages/chapters/masterDirectoryV7.json').read_text())['chapters'][:3]
counts=[(1,4),(3,4),(0,0)]
executives=[]
for c,(filled,total) in zip(chapters,counts):
 for i in range(total):
  executives.append(dict(id=f"{c['id']}-{i}",chapter=c['id'],name='Sample Executive' if i<filled else '',role='Sample role',status='active' if i<filled else 'seat',email='',phone='',bio='',resp=[],photo=None))
async def main():
 async with async_playwright() as p:
  browser=await p.chromium.launch(headless=True)
  for width in [411,1280]:
   context=await browser.new_context(viewport={'width':width,'height':1800})
   page=await context.new_page();errors=[]
   page.on('pageerror',lambda e:errors.append(str(e)))
   async def stub(route):
    path=route.request.url.split('/api/')[-1].split('?')[0]
    body={'name':'Sample Student','email':'sample@example.com','is_admin':False,'staff_permissions':[]} if path=='auth/me' else {'university':'University of Ghana'} if path=='profile' else {'chapters':chapters,'executives':executives,'updated_at':'2026-12-23T00:00:00Z'} if path=='chapters' else []
    await route.fulfill(status=200,content_type='application/json',body=json.dumps(body))
   await page.route('**/api/**',stub)
   try:
    await page.goto(os.environ.get('CHAPTER_SORT_CHECK_URL','http://localhost:4197')+'/chapters',wait_until='domcontentloaded')
    await page.evaluate("sessionStorage.setItem('fortune-intern-access-token','sample-local-session');localStorage.setItem('fin_cookie_consent','necessary')")
    await page.reload(wait_until='domcontentloaded')
    sort=page.get_by_role('combobox',name='Sort chapters',exact=True)
    await expect(sort).to_have_value('filled')
    cards=page.get_by_role('button').filter(has=page.get_by_text('View board',exact=True))
    await expect(cards).to_have_count(3)
    for card,c in zip(await cards.all(),[chapters[1],chapters[0],chapters[2]]):await expect(card).to_contain_text(c['name'])
    await expect(page.get_by_text('0/0 filled',exact=True)).to_be_visible()
    await expect(page.get_by_text('0 photos',exact=True)).to_have_count(0)
    await expect(cards.get_by_text('photos',exact=False)).to_have_count(0)
    await page.screenshot(path=str(OUT/f'{width}-default.png'))
    await sort.select_option('az')
    for card,c in zip(await cards.all(),[chapters[0],chapters[2],chapters[1]]):await expect(card).to_contain_text(c['name'])
    await sort.select_option('filled')
    await page.get_by_role('searchbox',name='Search chapters',exact=True).fill(chapters[0]['name'])
    await expect(cards).to_have_count(1)
    await expect(cards).to_contain_text(chapters[0]['name'])
    await page.reload(wait_until='domcontentloaded');await expect(sort).to_have_value('filled');await expect(cards).to_have_count(3)
    for card,c in zip(await cards.all(),[chapters[1],chapters[0],chapters[2]]):await expect(card).to_contain_text(c['name'])
    assert not errors,errors
    print('PASS',width,'default descending fullness, empty chapter last, no photo counts, A-Z, search, reload')
   except Exception:
    print(await page.locator('body').aria_snapshot());await page.screenshot(path=str(OUT/'failure.png'));raise
   await context.close()
  await browser.close()
asyncio.run(main())
