const {test, expect} = require('playwright/test');
const base = process.env.NCRISIS_TEST_URL || 'http://127.0.0.1:8000';

const goldJson = JSON.stringify({
  name:'inline-gold', records:[{
    id:'g1', text:'Flood in Lima damaged 12 homes.', relevant:true, event_types:['flood'], incident:'i1',
    spans:[{start:0,end:14,event_type:'flood'}]
  }]
});
const emptyOverview = {counts:{documents:0,mentions:0,incidents:0,reviews:0,uncertain:0,pending:0},event_types:[],languages:[],points:[],mapped:0,updated_at:'2026-01-01T00:00:00Z'};
const sourceItems = [
  {name:'usgs',label:'USGS earthquakes',description:'Magnitude 4.5+ earthquakes from the past week.',homepage:'https://earthquake.usgs.gov/',license:'Public domain',status:'available',documents:104,
    last_sync:{source:'usgs',status:'success',fetched:104,inserted:100,duplicates:4,rejected:0,error:null,created_at:'2026-01-02T10:00:00Z'}},
  {name:'gdacs',label:'GDACS alerts',description:'Global disaster alerts.',homepage:'https://www.gdacs.org/',license:'Free use with attribution',status:'available',documents:0,last_sync:null},
  {name:'reliefweb',label:'ReliefWeb reports',description:'Humanitarian reports.',homepage:'https://reliefweb.int/',license:'Per-report terms',status:'unconfigured',documents:0,last_sync:null}
];

test('first run: empty overview offers live sources or own reports, with no fabricated map points', async ({page}) => {
  await page.route('**/api/overview', route => route.fulfill({json:emptyOverview}));
  await page.goto(base);
  const first = page.getByRole('region', {name:'Get started'});
  await expect(first).toBeVisible();
  await expect(first.getByRole('link', {name:'Fetch live sources'})).toHaveAttribute('href','#sources');
  await expect(first.getByRole('link', {name:'Add your own reports'})).toHaveAttribute('href','#ingest');
  await expect(page.locator('.pin')).toHaveCount(0);
  await expect(page.getByRole('button', {name:/demo/i})).toHaveCount(0);
  await first.getByRole('link', {name:'Fetch live sources'}).click();
  await expect(page.getByRole('heading', {name:'Sources', level:1})).toBeVisible();
});

test('sources list shows every source from the API and explains the unconfigured one', async ({page}) => {
  await page.goto(base+'/#sources');
  await expect(page.locator('.source-card')).toHaveCount(4);
  await page.route('**/api/sources', route => route.fulfill({json:{items:sourceItems}}));
  await page.reload();
  const usgs = page.locator('.source-card[data-source="usgs"]');
  await expect(usgs).toContainText('USGS earthquakes');
  await expect(usgs).toContainText('Public domain');
  await expect(usgs).toContainText('104 stored');
  await expect(usgs).toContainText('100 new · 4 duplicates · 0 rejected');
  await expect(usgs.getByRole('link', {name:/Homepage/})).toHaveAttribute('href','https://earthquake.usgs.gov/');
  await expect(usgs.getByRole('button', {name:'Fetch latest'})).toBeEnabled();
  await expect(page.locator('.source-card[data-source="gdacs"]')).toContainText('Not fetched yet');
  const relief = page.locator('.source-card[data-source="reliefweb"]');
  await expect(relief).toContainText('NCRISIS_RELIEFWEB_APPNAME');
  await expect(relief.getByRole('link', {name:/documentation/i})).toHaveAttribute('href',/^https:\/\/apidoc\.reliefweb\.int/);
  await expect(relief.getByRole('button', {name:'Fetch latest'})).toBeDisabled();
});

test('source sync shows a busy state, the outcome and failures without importing anything locally', async ({page}) => {
  const bodies = [];
  await page.route('**/api/sources', route => route.fulfill({json:{items:sourceItems}}));
  await page.route('**/api/sources/usgs/sync', async route => {
    bodies.push(route.request().postDataJSON());
    await new Promise(resolve => setTimeout(resolve, 500));
    await route.fulfill({json:{source:'usgs',status:'success',fetched:50,inserted:40,duplicates:10,rejected:0,document_ids:[],job_id:null}});
  });
  await page.route('**/api/sources/gdacs/sync', route => {
    bodies.push(route.request().postDataJSON());
    return route.fulfill({status:502,json:{detail:'gdacs could not be fetched (timeout); nothing was imported'}});
  });
  await page.goto(base+'/#sources');
  const usgs = page.locator('.source-card[data-source="usgs"]');
  await expect(page.getByLabel('Analyze after import')).toBeChecked();
  await usgs.getByRole('button', {name:'Fetch latest'}).click();
  await expect(usgs.getByRole('button', {name:'Fetching…'})).toBeDisabled();
  await expect(usgs.locator('[aria-live="polite"]')).toContainText('40 new · 10 duplicates · 0 rejected');
  await expect(usgs.getByRole('button', {name:'Fetch latest'})).toBeEnabled();
  await page.getByLabel('Analyze after import').uncheck();
  const gdacs = page.locator('.source-card[data-source="gdacs"]');
  await gdacs.getByRole('button', {name:'Fetch latest'}).click();
  await expect(gdacs.locator('[aria-live="polite"]')).toContainText('nothing was imported');
  await expect(gdacs.getByRole('button', {name:'Fetch latest'})).toBeEnabled();
  expect(bodies).toEqual([{analyze:true},{analyze:false}]);
});

test('manual reports → analysis → evidence → review → export → datasets → evaluation on user gold', async ({page}) => {
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.goto(base);
  await expect(page.getByRole('heading', {name:'Overview'})).toBeVisible();
  await page.getByRole('link', {name:'Add reports',exact:true}).click();
  await page.getByLabel('Choose CSV or JSONL').setInputFiles({name:'lima.csv',mimeType:'text/csv',buffer:Buffer.from(
    'source_id,text,event_time\nlima-a,Flood in Lima damaged 12 homes.,2024-02-01\nlima-b,Flood in Lima damaged 15 homes.,2024-02-01\n')});
  await page.getByRole('button', {name:'Import source file'}).click();
  await expect(page.getByRole('status')).toContainText('2 inserted');
  await page.getByRole('button', {name:'Analyze pending reports'}).click();
  await expect(page.getByRole('status')).toContainText('submitted');
  await page.getByRole('link', {name:'Overview',exact:true}).click();
  await expect(page.getByRole('cell', {name:'success',exact:true}).first()).toBeVisible({timeout:15000});
  await expect(page.getByRole('region', {name:'Get started'})).toHaveCount(0);
  await page.getByRole('link', {name:'Documents',exact:true}).click();
  await page.getByRole('button', {name:'View evidence'}).first().click();
  await expect(page.getByRole('dialog')).toBeVisible();
  await expect(page.getByRole('dialog')).toContainText('Original source metadata');
  await page.getByRole('button', {name:'Close evidence panel'}).click();
  await page.getByRole('link', {name:'Human review',exact:true}).click();
  const review = page.locator('.review-card').filter({hasText:'Flood in Lima damaged 12 homes.'}).filter({hasText:'Flood in Lima damaged 15 homes.'}).first();
  await expect(review).toBeVisible();
  await review.getByRole('textbox', {name:'Review rationale'}).fill('Source evidence agrees on type, place and date.');
  await review.getByRole('button', {name:'Same incident'}).click();
  await expect(page.getByRole('status')).toContainText('Decision recorded');
  await page.getByRole('link', {name:'Incidents',exact:true}).click();
  await expect(page.locator('.conflict').first()).toBeVisible();
  const download = page.waitForEvent('download');
  await page.getByRole('link', {name:'Export evidence'}).click();
  expect((await download).suggestedFilename()).toBe('ncrisis-evidence.json');
  await page.getByRole('link', {name:'Datasets',exact:true}).click();
  const row = page.getByRole('row').filter({hasText:'upload'}).first();
  await expect(row).toBeVisible();
  await expect(row).toContainText('2');
  await page.getByRole('link', {name:'Evaluation',exact:true}).click();
  await page.getByLabel('Annotated gold JSON').fill(goldJson);
  await page.getByRole('button', {name:'Run evaluation',exact:true}).click();
  await expect(page.locator('.evaluation-result').first()).toContainText('inline-gold',{timeout:15000});
  expect(errors).toEqual([]);
});

test('evaluation needs user-supplied gold and rejects invalid JSON', async ({page}) => {
  await page.goto(base+'/#evaluation');
  await expect(page.getByText('No gold, no score.')).toBeVisible();
  await expect(page.getByText(/synthetic/i)).toHaveCount(0);
  await page.getByRole('button', {name:'Run evaluation',exact:true}).click();
  await expect(page.getByRole('status')).toContainText('Provide annotated gold');
  await page.getByLabel('Annotated gold JSON').fill('{broken');
  await page.getByRole('button', {name:'Run evaluation',exact:true}).click();
  await expect(page.getByRole('status')).toContainText('not valid JSON');
});

test('datasets view is computed from the API and has an empty state', async ({page}) => {
  await page.route('**/api/datasets', route => route.fulfill({json:{items:[],total_documents:0}}));
  await page.goto(base+'/#datasets');
  await expect(page.getByRole('heading', {name:'No data stored yet'})).toBeVisible();
  await expect(page.getByRole('link', {name:'Fetch live sources'})).toBeVisible();
  await page.unroute('**/api/datasets');
  await page.route('**/api/datasets', route => route.fulfill({json:{total_documents:7,items:[
    {source:'usgs',documents:7,records:7,mapped:7,pending:2,analyzed:5,first_ingested:'2026-01-02T10:00:00Z',last_ingested:'2026-01-02T10:00:00Z',earliest_event:'2026-01-01',latest_event:'2026-01-02',languages:{en:7}}]}}));
  await page.reload();
  const row = page.getByRole('row').filter({hasText:'usgs'});
  await expect(row).toContainText('7');
  await expect(row).toContainText('en 7');
  await expect(row).toContainText('2026-01-01');
});

test('document detail links the original and separates fields reported by the source', async ({page}) => {
  const doc = {id:'src-1',source_namespace:'usgs',source_id:'us1',version:'1',language:'en',text:'M 6.1 - 10 km N of Somewhere',published_at:'2026-01-01T00:00:00Z',event_time:'2026-01-01T00:00:00Z',
    ingested_at:'2026-01-02T00:00:00Z',country:'10 km N of Somewhere',lat:1.5,lon:2.5,hash:'abc',mentions:[],traces:[],
    // Same shape sources.py stores: a list of field names, values live on the document.
    metadata:{source_url:'https://earthquake.usgs.gov/earthquakes/eventpage/us1',magnitude:6.1,source_fields:['text','country','event_time','lat','lon']}};
  await page.route(/\/api\/documents\?/, route => route.fulfill({json:{items:[{...doc,preview:doc.text,analysis_status:'complete'}],total:1,page:1,limit:25}}));
  await page.route(/\/api\/documents\/src-1$/, route => route.fulfill({json:doc}));
  await page.goto(base+'/#documents');
  await page.getByRole('button', {name:'View evidence'}).click();
  const dialog = page.getByRole('dialog');
  await expect(dialog.getByRole('link', {name:'Open original'})).toHaveAttribute('href','https://earthquake.usgs.gov/earthquakes/eventpage/us1');
  await expect(dialog.getByRole('link', {name:'Open original'})).toHaveAttribute('rel','noopener noreferrer');
  await expect(dialog.getByRole('heading', {name:'From source'})).toBeVisible();
  const fromSource = dialog.locator('section', {has: page.getByRole('heading', {name:'From source'})});
  await expect(fromSource.locator('dt')).toHaveText(['Text','Country','Event time','Coordinates']);
  await expect(fromSource.locator('dd')).toHaveText(['M 6.1 - 10 km N of Somewhere','10 km N of Somewhere','2026-01-01T00:00:00Z','1.5, 2.5']);
});

test('literal hostile content and invalid import remain safe', async ({page}) => {
  await page.goto(base+'/#ingest');
  await page.getByLabel('Report text *').fill('<img src=x onerror="window.pwned=true"> Flood in Lima.');
  await page.getByLabel('Source ID', {exact:true}).fill('hostile-browser-fixture');
  await page.getByRole('button', {name:'Save source report'}).click();
  await expect(page.getByRole('status')).toContainText(/Report saved|Already stored/);
  await page.getByRole('link', {name:'Documents',exact:true}).click();
  await page.getByRole('searchbox', {name:'Search documents'}).fill('window.pwned');
  await page.getByRole('button', {name:'Filter documents'}).click();
  await page.getByRole('button', {name:'View evidence'}).first().click();
  await expect(page.locator('.document-text')).toContainText('<img src=x');
  expect(await page.evaluate(() => window.pwned)).toBeUndefined();
  await page.getByRole('button', {name:'Close evidence panel'}).click();
  await page.getByRole('link', {name:'Add reports',exact:true}).click();
  await page.getByLabel('Choose CSV or JSONL').setInputFiles({name:'bad.jsonl',mimeType:'application/jsonl',buffer:Buffer.from('{"text":"Flood"}\nbroken')});
  await page.getByRole('button',{name:'Import source file'}).click();
  await expect(page.getByRole('status')).toContainText('Invalid JSON on line 2');
});

test('all navigation screens adapt at 375 / 768 / 1280 and keyboard focus remains visible', async ({page}) => {
  for (const width of [375,768,1280]) {
    await page.setViewportSize({width,height:900});
    await page.goto(base);
    for (const route of ['overview','assistant','sources','ingest','documents','incidents','review','evaluation','providers','datasets']) {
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

test('own geocoded reports → map → cited conversation → follow-up → no evidence', async ({page}) => {
  await page.goto(base+'/#ingest');
  const rows = [
    {source_id:'puno-1',text:'Una inundación en Puno afectó a 120 familias que necesitan agua.',language:'es',country:'Peru',lat:-15.84,lon:-70.02,event_time:'2024-02-01'},
    {source_id:'puno-2',text:'La inundación en Puno afectó a 135 familias que necesitan alimentos.',language:'es',country:'Peru',lat:-15.84,lon:-70.02,event_time:'2024-02-02'},
    {source_id:'nairobi-1',text:'Drought in Nairobi affected 42 families who need water.',language:'en',country:'Kenya',lat:-1.29,lon:36.82,event_time:'2024-02-01'}
  ];
  await page.getByLabel('Choose CSV or JSONL').setInputFiles({name:'geo.jsonl',mimeType:'application/jsonl',buffer:Buffer.from(rows.map(r => JSON.stringify(r)).join('\n'))});
  await page.getByRole('button', {name:'Import source file'}).click();
  await expect(page.getByRole('status')).toContainText('inserted');
  await page.getByRole('button', {name:'Analyze pending reports'}).click();
  await expect(page.getByRole('status')).toContainText('submitted');
  await expect(page.getByRole('status')).toContainText('Processing finished',{timeout:20000});
  await page.getByRole('link',{name:'Overview',exact:true}).click();
  await expect(page.getByLabel('Mapped reports')).toBeVisible();
  await page.getByRole('button',{name:'Zoom in on selected location'}).click();
  await expect(page.getByRole('button',{name:'Zoom out'})).toBeEnabled();
  await page.getByRole('link',{name:'Assistant',exact:true}).click();
  await expect(page.getByRole('button',{name:/Where is flood reported/})).toBeVisible();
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
  await question.fill('¿Qué pasó en Tokio?');
  await question.press('Enter');
  await expect(page.locator('.reply').nth(2)).toContainText('No encontré evidencia');
  await page.getByRole('button',{name:'New conversation'}).click();
  await expect(page.locator('.citation')).toHaveCount(0);
});

test('assistant without data points to sources and reports; suggestions come only from stored data', async ({page}) => {
  await page.route('**/api/overview', route => route.fulfill({json:emptyOverview}));
  await page.goto(base+'/#assistant');
  await expect(page.getByRole('heading', {name:'Add reports to start'})).toBeVisible();
  await expect(page.getByRole('link', {name:'Fetch live sources'})).toHaveAttribute('href','#sources');
  await expect(page.getByRole('link', {name:'Add your own reports'})).toHaveAttribute('href','#ingest');
  await expect(page.getByRole('button', {name:/demo/i})).toHaveCount(0);
  await expect(page.locator('.prompts button')).toHaveCount(0);
  await page.unroute('**/api/overview');
  await page.route('**/api/overview', route => route.fulfill({json:{...emptyOverview,counts:{...emptyOverview.counts,documents:2,mentions:2},
    event_types:[{event_type:'storm',count:2}],points:[{id:'p1',lat:1,lon:2,source_id:'s1',country:'Fiji',event_time:null,preview:'x'}],mapped:1}}));
  await page.reload();
  await expect(page.getByRole('button', {name:'Where is storm reported?'})).toBeVisible();
  await expect(page.getByRole('button', {name:'What happened in Fiji?'})).toBeVisible();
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

test('language switcher toggles full ES/EN interface and persists across reload', async ({page}) => {
  await page.route('**/api/overview', route => route.fulfill({json:emptyOverview}));
  await page.goto(base);
  const switcher = page.getByRole('group', {name:'Interface language'});
  await expect(switcher.getByRole('button', {name:'EN'})).toHaveAttribute('aria-pressed','true');
  await expect(page.locator('#subtitle')).toContainText('Live snapshot');
  await expect(page.getByRole('list', {name:'Workspace workflow steps'})).toBeVisible();

  await switcher.getByRole('button', {name:'ES'}).click();
  await expect(page.locator('html')).toHaveAttribute('lang','es');
  await expect(page.getByRole('heading', {name:'Resumen', level:1})).toBeVisible();
  await expect(page.locator('#subtitle')).toContainText('Panorama actual');
  await expect(page.getByRole('heading', {name:'Primeros pasos'})).toBeVisible();
  await expect(page.getByRole('link', {name:'Fuentes en vivo', exact:true})).toBeVisible();
  await expect(page.getByRole('link', {name:'Revisión humana', exact:true})).toBeVisible();

  await page.reload();
  await expect(page.locator('html')).toHaveAttribute('lang','es');
  await expect(page.getByRole('heading', {name:'Resumen', level:1})).toBeVisible();

  await page.getByRole('link', {name:'Agregar reportes', exact:true}).click();
  await expect(page.getByText('Paso 1 · Guardar reportes')).toBeVisible();
  await expect(page.getByText('Paso 2 · Extraer eventos')).toBeVisible();
  await expect(page.getByText('¿Qué proveedor conviene elegir?')).toBeVisible();

  await page.getByRole('group', {name:'Idioma de la interfaz'}).getByRole('button', {name:'EN'}).click();
  await expect(page.locator('html')).toHaveAttribute('lang','en');
  await expect(page.getByRole('heading', {name:'Add reports', level:1})).toBeVisible();
});

test('Spanish browser locale starts directly in Spanish without horizontal overflow', async ({browser}) => {
  const context = await browser.newContext({locale:'es-ES', viewport:{width:375,height:812}});
  const page = await context.newPage();
  await page.goto(base);
  await expect(page.locator('html')).toHaveAttribute('lang','es');
  await expect(page.getByRole('heading', {name:'Resumen', level:1})).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await context.close();
});

test('full Spanish workflow: USGS/GDACS pair -> Assistant shows places -> localized Human review -> consolidated Incident -> Evaluation metrics', async ({browser}) => {
  const context = await browser.newContext({locale:'es-ES', viewport:{width:1280,height:900}});
  const page = await context.newPage();
  const rows = [
    {source_namespace:'usgs',source_id:'us7000-ovalle',text:'M 4.6 - 24 km WSW of Ovalle, Chile (earthquake)',language:'en',country:'24 km WSW of Ovalle, Chile',lat:-30.67,lon:-71.43,event_time:'2026-12-13T12:41:11+00:00'},
    {source_namespace:'gdacs',source_id:'EQ-ovalle',text:'Green M 4.6 Earthquake in Chile at: 13 Dec 2026 12:41:11.',language:'en',country:'Chile',lat:-30.68,lon:-71.42,event_time:'2026-12-13T12:41:11+00:00'}
  ];
  await page.goto(base+'/#ingest');
  await page.getByLabel('Seleccionar CSV o JSONL').setInputFiles({name:'ovalle.jsonl',mimeType:'application/jsonl',buffer:Buffer.from(rows.map(r => JSON.stringify(r)).join('\n'))});
  await page.getByRole('button', {name:'Importar archivo'}).click();
  await expect(page.getByRole('status')).toContainText('2 insertados');
  await page.getByRole('button', {name:'Analizar reportes pendientes'}).click();
  await expect(page.getByRole('status')).toContainText('Proceso finalizado',{timeout:20000});

  await page.getByRole('link', {name:'Asistente', exact:true}).click();
  await page.getByText('Ajustes', {exact:true}).click();
  await page.getByLabel('Motor de búsqueda').selectOption('lexical');
  await page.getByText('Ajustes', {exact:true}).click();
  const q = page.getByRole('textbox', {name:'Pregunta'});
  await q.fill('¿Dónde se reporta terremoto?');
  await q.press('Enter');
  await expect(page.locator('.reply').last()).toContainText('24 km WSW of Ovalle, Chile');

  await page.getByRole('link', {name:'Revisión humana', exact:true}).click();
  const card = page.locator('.review-card').filter({hasText:'Ovalle, Chile'}).first();
  await expect(card).toBeVisible();
  await expect(card).toContainText('Evidencia fuerte de coincidencia; requiere confirmación humana');
  await expect(card).not.toContainText('Strong candidate evidence');
  await expect(card).toContainText('usgs / us7000-ovalle');
  await expect(card).toContainText('gdacs / EQ-ovalle');
  await card.getByRole('textbox', {name:'Justificación de revisión'}).fill('Mismo sismo M 4.6 en Ovalle, Chile el 2026-12-13.');
  await card.getByRole('button', {name:'Mismo incidente'}).click();
  await expect(page.getByRole('status')).toContainText('Decisión registrada');

  await page.getByRole('link', {name:'Evaluación', exact:true}).click();
  await page.getByLabel('JSON gold anotado').fill(goldJson);
  await page.getByRole('button', {name:'Ejecutar evaluación', exact:true}).click();
  const latestEval = page.locator('.evaluation-result').first();
  await expect(latestEval).toContainText('inline-gold',{timeout:15000});
  await latestEval.locator('summary').click();
  await expect(latestEval).toContainText('relevancia');
  await expect(latestEval).toContainText('fragmentos');
  await expect(latestEval).toContainText('pares');

  // Verify evidence dialog closes automatically on route navigation
  await page.getByRole('link', {name:'Documentos', exact:true}).click();
  await page.getByRole('button', {name:'Ver evidencia'}).first().click();
  await expect(page.locator('dialog#detail')).toHaveAttribute('open', '');
  await page.goto(base+'/#overview');
  await expect(page.locator('dialog#detail')).not.toHaveAttribute('open', '');
  await context.close();
});
