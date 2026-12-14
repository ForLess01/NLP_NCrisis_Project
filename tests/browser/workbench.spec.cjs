const {test, expect} = require('playwright/test');
const base = process.env.NCRISIS_TEST_URL || 'http://127.0.0.1:8000';

test('source → analysis → evidence → review → export and synthetic evaluation', async ({page}) => {
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.goto(base);
  await expect(page.getByRole('heading', {name:'Overview'})).toBeVisible();
  await page.getByRole('link', {name:'Ingest reports',exact:true}).click();
  await page.getByRole('button', {name:'Load synthetic demo'}).click();
  await expect(page.getByRole('status')).toContainText('synthetic documents');
  await page.getByRole('button', {name:'Analyze pending reports'}).click();
  await expect(page.getByRole('status')).toContainText('submitted');
  await page.getByRole('link', {name:'Overview',exact:true}).click();
  await expect(page.getByRole('cell', {name:'success',exact:true})).toBeVisible({timeout:15000});
  await page.getByRole('link', {name:'Documents',exact:true}).click();
  await page.getByRole('button', {name:'View evidence'}).first().click();
  await expect(page.getByRole('dialog')).toBeVisible();
  await expect(page.getByRole('dialog')).toContainText('Original source metadata');
  await page.getByRole('button', {name:'Close evidence panel'}).click();
  await page.getByRole('link', {name:'Human review',exact:true}).click();
  const review = page.locator('.review-card').filter({hasText:'Flood in Lima damaged 12 homes.'}).filter({hasText:'Flood in Lima damaged 15 homes.'}).first();
  await expect(review).toBeVisible();
  await review.getByRole('textbox', {name:'Review rationale'}).fill('Synthetic source evidence agrees on type, place and date.');
  await review.getByRole('button', {name:'Same incident'}).click();
  await expect(page.getByRole('status')).toContainText('Decision recorded');
  await page.getByRole('link', {name:'Incidents',exact:true}).click();
  await expect(page.locator('.conflict').first()).toBeVisible();
  const download = page.waitForEvent('download');
  await page.getByRole('link', {name:'Export evidence'}).click();
  expect((await download).suggestedFilename()).toBe('ncrisis-evidence.json');
  await page.getByRole('link', {name:'Evaluation',exact:true}).click();
  await page.getByRole('button', {name:'Run evaluation',exact:true}).click();
  await expect(page.locator('.evaluation-result').first()).toContainText('synthetic-bilingual-v1',{timeout:15000});
  expect(errors).toEqual([]);
});

test('literal hostile content and invalid import remain safe', async ({page}) => {
  await page.goto(base+'/#ingest');
  await page.getByLabel('Report text *').fill('<img src=x onerror="window.pwned=true"> Flood in Lima.');
  await page.getByLabel('Source ID', {exact:true}).fill('hostile-browser-fixture');
  await page.getByRole('button', {name:'Save source report'}).click();
  await expect(page.getByRole('status')).toContainText('Source');
  await page.getByRole('link', {name:'Documents',exact:true}).click();
  await page.getByRole('searchbox', {name:'Search documents'}).fill('window.pwned');
  await page.getByRole('button', {name:'Filter documents'}).click();
  await page.getByRole('button', {name:'View evidence'}).first().click();
  await expect(page.locator('.document-text')).toContainText('<img src=x');
  expect(await page.evaluate(() => window.pwned)).toBeUndefined();
  await page.getByRole('button', {name:'Close evidence panel'}).click();
  await page.getByRole('link', {name:'Ingest reports',exact:true}).click();
  await page.getByLabel('Choose CSV or JSONL').setInputFiles({name:'bad.jsonl',mimeType:'application/jsonl',buffer:Buffer.from('{"text":"Flood"}\nbroken')});
  await page.getByRole('button',{name:'Import source file'}).click();
  await expect(page.getByRole('status')).toContainText('Invalid JSON on line 2');
});

test('all navigation screens adapt at 375 / 768 / 1280 and keyboard focus remains visible', async ({page}) => {
  for (const width of [375,768,1280]) {
    await page.setViewportSize({width,height:900});
    await page.goto(base);
    for (const route of ['overview','assistant','ingest','documents','incidents','review','evaluation','providers','datasets']) {
      await page.goto(base+'/#'+route);
      await expect(page.locator('#content')).toHaveAttribute('aria-busy','false');
      await expect(page.locator('h1')).toBeVisible();
      expect(await page.evaluate(() => document.documentElement.scrollWidth<=window.innerWidth)).toBe(true);
    }
    await page.keyboard.press('Tab');
    expect(await page.evaluate(() => document.activeElement!==document.body)).toBe(true);
  }
});

test('mobile navigation and skip link preserve the selected workspace', async ({page}) => {
  await page.setViewportSize({width:375,height:812});
  await page.goto(base);
  const menu=page.getByRole('button',{name:'Toggle navigation'});
  await menu.click();
  await page.keyboard.press('Escape');
  await expect(menu).toBeFocused();
  await expect(page.getByRole('navigation')).toBeHidden();
  await menu.click();
  await page.getByRole('link',{name:'Assistant',exact:true}).click();
  await expect(page.getByRole('textbox',{name:'Question'})).toBeVisible();
  await expect(menu).toHaveAttribute('aria-expanded','false');
  await page.getByRole('link',{name:'Skip to workbench'}).press('Enter');
  await expect(page.getByRole('main')).toBeFocused();
  await expect(page).toHaveURL(/#assistant$/);
});

test('field demo → map → cited conversation → follow-up → no evidence', async ({page}) => {
  await page.goto(base);
  await page.getByRole('button',{name:'Load field demo'}).click();
  await expect(page.getByLabel('Mapped reports')).toBeVisible();
  await page.getByRole('button',{name:'Zoom in on selected location'}).click();
  await expect(page.getByRole('button',{name:'Zoom out'})).toBeEnabled();
  await page.getByRole('link',{name:'Assistant',exact:true}).click();
  await page.getByText('Settings',{exact:true}).click();
  await page.getByLabel('Retrieval').selectOption('lexical');
  await page.getByText('Settings',{exact:true}).click();
  const question=page.getByRole('textbox',{name:'Question'});
  await question.fill('¿Qué pasó en Puno?');
  await question.press('Enter');
  await expect(page.locator('.reply').last()).toContainText('135 familias');
  await expect(page.locator('.reply').last()).toContainText('120 familias');
  await page.locator('.citation').first().click();
  await expect(page.locator('.document-text mark')).toContainText('Puno');
  await page.getByRole('button',{name:'Close evidence panel'}).click();
  await question.fill('¿Qué necesitan?');
  await question.press('Enter');
  await expect(page.locator('.reply').nth(1)).toContainText('agua');
  await question.fill('¿Dónde se necesita agua?');
  await question.press('Enter');
  await expect(page.locator('.reply').nth(2)).toContainText('Nairobi');
  await expect(page.locator('.reply').nth(2)).toContainText('Puno');
  await question.fill('¿Qué pasó en Tokio?');
  await question.press('Enter');
  await expect(page.locator('.reply').nth(3)).toContainText('No encontré evidencia');
  await page.getByRole('button',{name:'New conversation'}).click();
  await expect(page.locator('.citation')).toHaveCount(0);
});


test('incident pagination disables next on an exact full final page', async ({page}) => {
  await page.route('**/api/incidents?*', async route => route.fulfill({json:{
    items:Array.from({length:50},(_,i)=>({id:'page-fixture-'+i,event_type:'flood',mentions:[],claims:[],conflicts:[]})),
    page:1,limit:50,total:50,has_next:false
  }}));
  await page.goto(base+'/#incidents');
  await expect(page.getByRole('button',{name:'Next',exact:true})).toBeDisabled();
  await expect(page.getByText('50 incident groups · Page 1')).toBeVisible();
});

test('disabled Ollama stays unavailable in analysis and evaluation controls', async ({page}) => {
  // Explicit UI-state fixture; backend tests separately prove zero transport calls.
  await page.route('**/api/providers', async route => route.fulfill({json:{items:[
    {id:'baseline',status:'ready',model:'bilingual-lexicon-v1',detail:'Deterministic baseline'},
    {id:'ollama',status:'disabled_by_user',model:'historical-model',detail:'Disabled by user configuration; no requests'},
    {id:'jev',status:'configured_unverified',model:'typesafe-ai/jev',route:'vercel_gateway',endpoint:'https://ai-gateway.vercel.sh/typesafe/v1/systemone',detail:'Route-specific key configured; no billed health query'}
  ]}}));
  await page.goto(base+'/#ingest');
  await expect(page.locator('#analysis-provider option[value="ollama"]')).toBeDisabled();
  await expect(page.locator('#analysis-provider option[value="ollama"]')).toHaveText('Ollama · disabled by user');
  await page.getByRole('link',{name:'Evaluation',exact:true}).click();
  await expect(page.locator('#eval-provider option[value="ollama"]')).toBeDisabled();
  await page.getByRole('link',{name:'Providers',exact:true}).click();
  await expect(page.getByText('disabled by user',{exact:true})).toBeVisible();
  await expect(page.getByText('vercel_gateway · https://ai-gateway.vercel.sh/typesafe/v1/systemone')).toBeVisible();
});
