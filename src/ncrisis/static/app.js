'use strict';
const $ = id => document.getElementById(id);
const state = {
  token: '', view: 'overview', page: 1, incidentPage: 1, providers: [], analyzeSync: true, query: '', language: '', source: '', load: 0, openDocId: null
};
const viewOrder = [
  ['overview','layout-dashboard','workspace'],
  ['assistant','messages',null],
  ['sources','database-import','collect'],
  ['ingest','file-upload',null],
  ['documents','files','inspect'],
  ['incidents','map-pin',null],
  ['review','clipboard-check',null],
  ['datasets','database','system'],
  ['providers','cpu',null],
  ['evaluation','chart-histogram',null]
];
const validViews = new Set(viewOrder.map(([key]) => key));

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (key === 'class') node.className = value;
    else if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
    else if (key === 'text') node.textContent = value;
    else if (value !== undefined && value !== null) node.setAttribute(key, value);
  }
  children.flat(Infinity).forEach(child => {
    if (child !== null && child !== undefined) node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  });
  return node;
}
function svgEl(tag, attrs = {}, text = '') {
  const n = document.createElementNS('http://www.w3.org/2000/svg', tag);
  Object.entries(attrs).forEach(([k,v]) => n.setAttribute(k,v));
  n.textContent = text;
  return n;
}
function icon(name) {
  const s = svgEl('svg', {class:'icon',viewBox:'0 0 24 24','aria-hidden':'true'});
  s.append(svgEl('use',{href:`/static/icons.svg#${name}`}));
  return s;
}
function button(text, action, secondary = false, glyph) {
  return el('button',{
    type:'button',class:secondary ? 'secondary' : '',onclick:action
  },glyph ? icon(glyph) : null,text);
}
function badge(value) {
  return el('span',{
    class:'badge '+value
  },window.i18n.tBadge(value));
}
function empty(title, description, action) {
  return el('div',{
    class:'empty'
  },el('h3',{},title),el('p',{},description),action);
}
function panel(title, content, meta, glyph) {
  return el('section',{
    class:'panel'
  },el('div',{
    class:'panel-heading'
  },el('h2',{},glyph?icon(glyph):null,title),meta instanceof Node?meta:meta ? el('small',{},meta) : null),content);
}
function guideDisclosure(summaryKey, bodyKey) {
  const {t} = window.i18n;
  return el('details',{class:'guide-disclosure'},
    el('summary',{},icon('info-circle'),t(summaryKey)),
    el('p',{},t(bodyKey)));
}
const LIMITS={text:30000,bytes:32*1024*1024,rows:100000,gold:2*1024*1024};
const RELIEFWEB_DOCS='https://apidoc.reliefweb.int/';
function externalLink(url,text){
  if(typeof url!=='string'||!url.startsWith('https://'))return null;
  return el('a',{href:url,target:'_blank',rel:'noopener noreferrer'},text,icon('external-link'));
}
function startLinks() {
  const {t} = window.i18n;
  return el('div',{class:'start-links'},
    el('a',{class:'button',href:'#sources'},icon('database-import'),t('cta.fetchLive')),
    el('a',{class:'button secondary',href:'#ingest'},icon('file-upload'),t('cta.addOwn')));
}
let fieldSequence = 0;
function label(text, control, hint) {
  if (!control.id) control.id = 'field-' + (++fieldSequence);
  const descriptionId = control.id + '-hint';
  if (hint) control.setAttribute('aria-describedby', descriptionId);
  return el('div', {class:'field'}, el('label', {for:control.id}, text), control,
    hint ? el('small', {id:descriptionId}, hint) : null);
}
function select(options, value, id) {
  const n = el('select',id ? {
    id
  } : {});
  options.forEach(([v,t]) => n.append(el('option',{
    value:v
  },t)));
  n.value=value;
  return n;
}
function providerOptionLabel(p) {
  const {t} = window.i18n;
  if (p.id === 'minilm') return t('provider.minilm');
  if (p.id === 'baseline') return t('provider.baseline');
  if (p.id === 'ollama') return p.status === 'disabled_by_user' ? t('provider.ollamaDisabled') : t('provider.ollama');
  return p.route === 'vercel_gateway' ? t('provider.jevVercel') : t('provider.jevDirect');
}
function providerSelect(id) {
  const n=select(state.providers.map(p=>[p.id,providerOptionLabel(p)]),'baseline',id);
  Array.from(n.options).forEach(o=>{
    const p=state.providers.find(x=>x.id===o.value);
    o.disabled=!['ready','configured_unverified'].includes(p?.status);
  });
  return n;
}
function note(message, error = false) {
  $('notice').hidden=false;
  $('notice').className=error?'error':'';
  $('notice').textContent=message;
}
async function api(path, body, custom = {}) {
  const opts={
    headers:{},...custom
  };
  if(body!==undefined){
    opts.method='POST';
    opts.headers={
      'Content-Type':'application/json','X-NCrisis-Token':state.token,...custom.headers
    };
    opts.body=typeof body==='string'||body instanceof ArrayBuffer?body:JSON.stringify(body);
  }const response=await fetch(path,opts);
  const value=await response.json();
  if(!response.ok)throw new Error(typeof value.detail==='string'?value.detail:window.i18n.t('app.invalidInput'));
  return value;
}
async function action(control, operation, message) {
  control.disabled=true;
  try{
    const result=await operation();
    note(typeof message==='function'?message(result):message);
    return result;
  }catch(error){
    note(error.message,true);
    return null;
  }finally{
    control.disabled=false;
  }
}
function dataTable(headers, rows, caption) {
  const table=el('table');
  if(caption)table.append(el('caption',{
    class:'sr-only'
  },caption));
  table.append(el('thead',{},el('tr',{},headers.map(h=>el('th',{
    scope:'col'
  },h)))),el('tbody',{},rows.map(row=>el('tr',{},row.map(value=>el('td',{},value))))));
  return el('div',{
    class:'table-wrap'
  },table);
}
const eventIcons={earthquake:'activity',storm:'cloud-storm',flood:'ripple',landslide:'mountain',fire:'flame',drought:'sun-high'};
function eventChart(rows) {
  const {t,tEvent} = window.i18n;
  if(!rows.length)return empty(t('overview.noEventsTitle'),t('overview.noEventsDesc'));
  const total=rows.reduce((sum,row)=>sum+row.count,0);
  return el('ul',{class:'events'},rows.map(({event_type:kind,count})=>{
    const name=tEvent(kind);
    return el('li',{class:kind},icon(eventIcons[kind]||'map-pin'),el('span',{},name),
      el('strong',{},count),el('progress',{value:count,max:total,'aria-label':t('overview.mentionsAria',{kind:name})}));
  }));
}
function metric(name,value,glyph,route,help) {
  return el('a',{class:'metric',href:'#'+route},icon(glyph),
    el('span',{class:'metric-label'},name),
    el('strong',{class:'metric-value'},value),
    help?el('span',{class:'metric-help'},help):null);
}
function workflowSteps(counts, compact = false) {
  const {t} = window.i18n;
  const hasDocs = counts.documents > 0;
  const hasPending = counts.pending > 0;
  const hasMentions = counts.mentions > 0;
  const hasReview = counts.uncertain > 0;
  const steps = [
    {
      href: '#sources',
      glyph: 'database-import',
      title: t('flow.step1.title'),
      desc: t('flow.step1.desc'),
      status: hasDocs ? t('flow.step1.done',{count:counts.documents}) : t('flow.step1.todo'),
      state: hasDocs ? 'done' : 'active'
    },
    {
      href: '#ingest',
      glyph: 'cpu',
      title: t('flow.step2.title'),
      desc: t('flow.step2.desc'),
      status: !hasDocs ? t('flow.step2.todo') : hasPending ? t('flow.step2.pending',{count:counts.pending}) : t('flow.step2.done'),
      state: !hasDocs ? 'idle' : hasPending ? 'active' : 'done'
    },
    {
      href: '#review',
      glyph: 'clipboard-check',
      title: t('flow.step3.title'),
      desc: t('flow.step3.desc'),
      status: !hasMentions ? t('flow.step3.todo') : hasReview ? t('flow.step3.pending',{count:counts.uncertain}) : t('flow.step3.done'),
      state: !hasMentions ? 'idle' : hasReview ? 'active' : 'done'
    },
    {
      href: '#assistant',
      glyph: 'messages',
      title: t('flow.step4.title'),
      desc: t('flow.step4.desc'),
      status: hasMentions ? t('flow.step4.ready') : t('flow.step4.todo'),
      state: hasMentions ? (hasPending || hasReview ? 'done' : 'active') : 'idle'
    }
  ];
  return el('ol',{class:'workflow-strip'+(compact?' compact':''),'aria-label':t('flow.aria')},
    steps.map(step => el('li',{},el('a',{class:'workflow-step '+step.state,href:step.href},
      el('div',{class:'workflow-step-top'},
        el('span',{class:'workflow-step-title'},icon(step.state==='done'?'circle-check':step.glyph),step.title),
        el('span',{class:'workflow-pill '+step.state},step.status)),
      compact ? null : el('p',{class:'workflow-step-desc'},step.desc)))));
}
async function overview() {
  const {t} = window.i18n;
  const [data,jobs]=await Promise.all([api('/api/overview'),api('/api/jobs')]);
  const c=data.counts;
  if(!c.documents)return el('section',{class:'panel first-run','aria-labelledby':'first-run-title'},
    el('h2',{id:'first-run-title'},icon('info-circle'),t('overview.getStarted')),
    el('p',{class:'first-run-lead'},t('overview.emptyLead')),
    workflowSteps(c, false),
    startLinks());
  const metrics=el('div',{
    class:'metrics'
  },metric(t('overview.metric.reports'),c.documents,'files','documents',t('overview.metric.reportsHelp')),
    metric(t('overview.metric.mentions'),c.mentions,'report-search','incidents',t('overview.metric.mentionsHelp')),
    metric(t('overview.metric.incidents'),c.incidents,'stack','incidents',t('overview.metric.incidentsHelp')),
    metric(t('overview.metric.review'),c.uncertain,'clipboard-check','review',t('overview.metric.reviewHelp')));
  const intake=el('div',{class:'field-actions'},
    button(c.pending?t('cta.analyzePending',{count:c.pending}):t('cta.addReports'),()=>location.hash='ingest',false,'plus'));
  return el('div',{},workflowSteps(c, true),metrics,el('div',{class:'grid situation'},fieldMap(data),
    panel(t('overview.eventTypes'),eventChart(data.event_types),t('overview.mentionsMeta'),'chart-bar')),
    el('section',{class:'section'},el('div',{class:'panel-heading'},
      el('h2',{},icon('history'),t('overview.recentActivity')),intake),jobTable(jobs.items)));
}
function jobTable(jobs) {
  const {t,locale} = window.i18n;
  if(!jobs.length)return el('div',{
    class:'panel'
  },empty(t('overview.noActivityTitle'),t('overview.noActivityDesc')));
  return dataTable([t('overview.col.job'),t('overview.col.status'),t('overview.col.processed'),t('overview.col.outcome'),t('overview.col.updated')],jobs.map(j=>{
    const kindKey='job.kind.'+j.kind;
    const kindLabel=t(kindKey)===kindKey?j.kind:t(kindKey);
    return [el('div',{},el('strong',{},kindLabel),el('p',{
    class:'caption'
  },j.provider)),el('div',{},badge(j.status),j.error?el('p',{
    class:'caption'
  },j.error):null),`${j.processed} / ${j.total}`,t('overview.jobOutcome',{succeeded:j.succeeded,failed:j.failed}),new Date(j.updated_at).toLocaleTimeString(locale())];
  }),t('overview.jobsCaption'));
}
function lastSyncText(sync) {
  const {t,locale} = window.i18n;
  if(!sync)return t('sources.notFetched');
  const when=new Date(sync.created_at).toLocaleString(locale());
  if(sync.status==='failed')return t('sources.lastFailed',{when,error:sync.error||t('sources.unknownError')});
  return t('sources.lastStatus',{status:t('badge.'+sync.status)===('badge.'+sync.status)?sync.status:window.i18n.tBadge(sync.status),when,fetched:sync.fetched,inserted:sync.inserted,duplicates:sync.duplicates,rejected:sync.rejected});
}
function storedText(count) {
  return window.i18n.t('sources.stored',{count});
}
async function sources() {
  const {t} = window.i18n;
  const data=await api('/api/sources');
  const analyze=el('input',{type:'checkbox',id:'sync-analyze',checked:state.analyzeSync?'':undefined});
  analyze.checked=state.analyzeSync;
  analyze.addEventListener('change',()=>{state.analyzeSync=analyze.checked;});
  const cards=new Map();
  function card(item) {
    const result=el('p',{class:'sync-result','aria-live':'polite'},lastSyncText(item.last_sync));
    const nextLink=el('a',{class:'next-step-link',href:'#overview',hidden:''},t('cta.openOverview'),icon('arrow-right'));
    const stored=el('strong',{class:'stored'},storedText(item.documents));
    const fetchButton=button(t('sources.fetchLatest'),async()=>{
      fetchButton.disabled=true;
      fetchButton.setAttribute('aria-busy','true');
      fetchButton.replaceChildren(icon('refresh'),t('sources.fetching'));
      result.className='sync-result';
      result.textContent=t('sources.contacting',{label:item.label});
      nextLink.hidden=true;
      try {
        const r=await api(`/api/sources/${encodeURIComponent(item.name)}/sync`,{analyze:state.analyzeSync});
        result.textContent=t('sources.syncResult',{fetched:r.fetched,inserted:r.inserted,duplicates:r.duplicates,rejected:r.rejected})+
          (r.job_id?t('sources.syncAnalysisStarted'):r.inserted&&!state.analyzeSync?t('sources.syncAnalyzeLater'):'');
        if(r.inserted>0)nextLink.hidden=false;
        if(r.job_id)startPolling();
        refreshCounts();
      } catch(error) {
        result.className='sync-result error-text';
        result.textContent=error.message;
      } finally {
        fetchButton.disabled=false;
        fetchButton.removeAttribute('aria-busy');
        fetchButton.replaceChildren(icon('refresh'),t('sources.fetchLatest'));
      }
    },false,'refresh');
    const unconfigured=item.status==='unconfigured';
    if(unconfigured)fetchButton.disabled=true;
    cards.set(item.name,stored);
    return el('article',{class:'source-card','data-source':item.name},
      el('div',{class:'source-top'},el('h3',{},item.label),stored),
      el('p',{},item.description),
      el('small',{},t('sources.license',{license:item.license})),
      unconfigured?el('p',{class:'source-note'},
        item.name==='reliefweb'?t('sources.reliefwebNote'):t('sources.unconfiguredNote'),
        item.name==='reliefweb'?externalLink(RELIEFWEB_DOCS,t('sources.reliefwebDocs')):null):result,
      el('div',{class:'source-actions'},fetchButton,externalLink(item.homepage,t('sources.homepage')),nextLink));
  }
  async function refreshCounts() {
    try {
      for(const item of (await api('/api/sources')).items)cards.get(item.name)?.replaceChildren(storedText(item.documents));
    } catch(error) { /* counts refresh on the next visit */ }
  }
  if(!data.items.length)return panel(t('view.sources'),empty(t('sources.emptyTitle'),t('sources.emptyDesc')));
  return el('div',{class:'stack'},
    el('p',{class:'hint'},t('sources.hint')),
    el('div',{class:'source-options'},
      el('label',{class:'check',for:'sync-analyze'},analyze,t('sources.analyzeAfter')),
      el('small',{},t('sources.analyzeAfterHint'))),
    el('div',{class:'source-grid'},data.items.map(card)));
}
async function ingest() {
  const {t,locale} = window.i18n;
  let pendingCount = 0;
  try {
    pendingCount = (await api('/api/overview')).counts.pending || 0;
  } catch (error) { /* keep 0 if unavailable */ }
  const pendingStatus = el('p',{class:'pending-callout'+(pendingCount?' has-pending':'')},
    pendingCount ? t('ingest.pendingBanner',{count:pendingCount}) : t('ingest.noPendingBanner'));
  async function refreshPending() {
    try {
      const count = (await api('/api/overview')).counts.pending || 0;
      pendingStatus.className = 'pending-callout'+(count?' has-pending':'');
      pendingStatus.textContent = count ? t('ingest.pendingBanner',{count}) : t('ingest.noPendingBanner');
    } catch (error) { /* ignore transient error */ }
  }
  const text=el('textarea',{
    id:'report-text',required:'',maxlength:String(LIMITS.text),placeholder:t('ingest.reportTextPlaceholder')
  });
  const source=el('input',{
    id:'report-source',value:'manual',required:'',maxlength:'120'
  });
  const sourceId=el('input',{
    id:'report-id',maxlength:'200',placeholder:t('ingest.sourceIdPlaceholder')
  });
  const language=select([['unknown',t('lang.unknown')],['en',t('lang.en')],['es',t('lang.es')],['other',t('lang.other')]],'unknown','report-language');
  const eventTime=el('input',{
    id:'report-time',type:'date'
  });
  const submit=el('button',{
    type:'submit'
  },icon('plus'),t('ingest.saveReport'));
  const form=el('form',{
    class:'form-grid',onsubmit:async event=>{
      event.preventDefault();
      const result=await action(submit,()=>api('/api/documents',{
        text:text.value,source_namespace:source.value,source_id:sourceId.value||null,language:language.value,event_time:eventTime.value||null
      }),r=>r.status==='duplicate'?t('ingest.duplicateSaved'):t('ingest.reportSaved'));
      if(result&&result.status!=='duplicate'){text.value='';sourceId.value='';refreshPending();}
    }
  },el('div',{
    class:'full'
  },label(t('ingest.reportText'),text,t('ingest.reportTextHint',{limit:LIMITS.text.toLocaleString(locale())}))),
    label(t('ingest.sourceNamespace'),source,t('ingest.sourceNamespaceHint')),
    label(t('ingest.sourceId'),sourceId,t('ingest.sourceIdHint')),
    label(t('ingest.language'),language,t('ingest.languageHint')),
    label(t('ingest.eventDate'),eventTime),el('div',{
    class:'full actions'
  },submit));
  const file=el('input',{
    type:'file',accept:'.csv,.jsonl',id:'import-file'
  });
  const schema=select([['generic',t('ingest.schemaGeneric')],['humset',t('ingest.schemaHumset')]],'generic','import-schema');
  const importButton=button(t('ingest.importButton'),async()=>{
    if(!file.files.length){
      note(t('ingest.chooseFileFirst'),true);
      return;
    }const f=file.files[0];
    if(f.size>LIMITS.bytes){
      note(t('ingest.uploadTooLarge'),true);
      return;
    }const result=await action(importButton,async()=>api('/api/import?schema='+schema.value,await f.arrayBuffer(),{
      headers:{
        'Content-Type':f.name.endsWith('.csv')?'text/csv':'application/jsonl','X-Filename':f.name
      }
    }),r=>t('ingest.importDone',{inserted:r.inserted,duplicates:r.duplicates}));
    if(result){file.value='';refreshPending();}
  },false,'upload');
  const importPanel=el('div',{},label(t('ingest.sourceMapping'),schema),el('div',{
    class:'upload-zone'
  },label(t('ingest.chooseFile'),file),el('small',{},t('ingest.uploadLimits',{mib:LIMITS.bytes/1024/1024,rows:LIMITS.rows.toLocaleString(locale())}))),importButton,el('details',{
    class:'prose section'
  },el('summary',{},t('ingest.fileReqSummary')),el('p',{},t('ingest.fileReqBody',{limit:LIMITS.text.toLocaleString(locale())}))));
  const provider=providerSelect('analysis-provider');
  const run=button(t('ingest.analyzeButton'),async()=>{
    const result=await action(run,()=>api('/api/analysis',{
      provider:provider.value
    }),()=>t('ingest.analysisSubmitted'));
    if(result){startPolling();refreshPending();}
  },false,'player-play');
  return el('div',{},
    el('div',{class:'step-header'},el('span',{class:'step-tag'},t('ingest.step1Badge'))),
    el('div',{
      class:'grid'
    },panel(t('ingest.newReport'),form,null,'file-text'),panel(t('ingest.importFile'),importPanel,null,'file-upload')),
    el('div',{class:'step-header section'},el('span',{class:'step-tag'},t('ingest.step2Badge'))),
    el('div',{
      class:'panel'
    },el('div',{
      class:'panel-heading'
    },el('h2',{},icon('cpu'),t('ingest.analysis'))),pendingStatus,el('div',{
      class:'toolbar'
    },label(t('ingest.analysisProvider'),provider),run),el('p',{
      class:'hint'
    },t('ingest.analysisHint')),guideDisclosure('ingest.guideSummary','ingest.guideBody')));
}
async function documents() {
  const {t,locale} = window.i18n;
  const data=await api(`/api/documents?page=${state.page}&q=${encodeURIComponent(state.query)}&language=${encodeURIComponent(state.language)}&source=${encodeURIComponent(state.source)}`);
  const search=el('input',{
    type:'search',placeholder:t('docs.searchPlaceholder'),value:state.query,'aria-label':t('docs.searchAria')
  });
  const language=select([['',t('lang.all')],['en',t('lang.en')],['es',t('lang.es')],['unknown',t('lang.unknown')] ],state.language);
  const source=el('input',{
    placeholder:t('docs.sourcePlaceholder'),value:state.source
  });
  const filter=el('form',{
    class:'toolbar',onsubmit:event=>{
      event.preventDefault();
      state.query=search.value;
      state.language=language.value;
      state.source=source.value;
      state.page=1;
      render();
    }
  },label(t('docs.search'),search),label(t('docs.language'),language),label(t('docs.source'),source),el('button',{
    type:'submit'
  },icon('filter'),t('docs.filter')));
  const rows=data.items.map(d=>[el('div',{},el('strong',{},d.source_namespace+' / '+d.source_id),el('p',{
    class:'preview'
  },d.preview),d.version!=='1'?el('small',{},t('docs.version',{version:d.version})):null),d.language,badge(d.analysis_status),new Date(d.ingested_at).toLocaleDateString(locale()),button(t('docs.viewEvidence'),()=>showDocument(d.id),true,'file-search')]);
  const prev=button(t('docs.prev'),()=>{
    state.page--;
    render();
  },true);
  prev.disabled=state.page<=1;
  const next=button(t('docs.next'),()=>{
    state.page++;
    render();
  },true);
  next.disabled=state.page*data.limit>=data.total;
  return el('div',{},filter,data.items.length?dataTable([t('docs.col.sourceText'),t('docs.col.language'),t('docs.col.analysis'),t('docs.col.ingested'),t('docs.col.evidence')],rows):panel(t('view.documents'),empty(t('docs.emptyTitle'),data.total?t('docs.emptyFiltered'):t('docs.emptyNone'),button(t('docs.emptyAction'),()=>location.hash='ingest'))),el('div',{
    class:'pagination'
  },prev,el('span',{},t('docs.pagination',{total:data.total,page:state.page})),next));
}
async function showDocument(id) {
  const {t,tEvent} = window.i18n;
  state.openDocId = id;
  const dialog=$('detail');
  $('detail-content').replaceChildren(el('p',{
    class:'loading'
  },t('detail.loading')));
  $('detail-title').textContent=t('app.detailTitle');
  if(!dialog.open)dialog.showModal();
  try{
    const d=await api('/api/documents/'+id);
    $('detail-title').textContent=d.source_namespace+' / '+d.source_id;
    const spans=d.mentions.map(m=>({
      start:m.data.start,end:m.data.end
    })).sort((a,b)=>a.start-b.start);
    const text=el('div',{
      class:'document-text'
    });
    let offset=0;
    for(const s of spans){
      if(s.start<offset)continue;
      text.append(document.createTextNode(d.text.slice(offset,s.start)),el('mark',{},d.text.slice(s.start,s.end)));
      offset=s.end;
    }text.append(document.createTextNode(d.text.slice(offset)));
    const metadata=el('dl',{
      class:'metadata'
    },[[t('detail.field.language'),d.language],[t('detail.field.version'),d.version],[t('detail.field.published'),d.published_at||t('detail.unknown')],[t('detail.field.eventTime'),d.event_time||t('detail.unknown')],[t('detail.field.ingested'),d.ingested_at],[t('detail.field.country'),d.country||t('detail.unknown')],[t('detail.field.coordinates'),d.lat===null?t('detail.unknownGeo'):`${d.lat}, ${d.lon}${d.metadata?.source_url?t('detail.fromSourceTag'):''}`],['SHA-256',d.hash]].map(([k,v])=>[el('dt',{},k),el('dd',{},v)]));
    const original=externalLink(d.metadata?.source_url,t('detail.openOriginal'));
    const sourceFields=d.metadata?.source_fields;
    // source_fields lists document fields whose values the source reported (sources.py); lat/lon render as one pair.
    const sourceRows=Array.isArray(sourceFields)?sourceFields.filter(name=>name!=='lon').map(name=>{
      if(name==='lat') return [t('detail.field.coordinates'),d.lat===null?t('detail.unknown'):`${d.lat}, ${d.lon}`];
      const fieldLabel={text:t('detail.field.text'),country:t('detail.field.country'),event_time:t('detail.field.eventTime'),published_at:t('detail.field.published')}[name]||name;
      return [fieldLabel,d[name]??t('detail.unknown')];
    }):[];
    const fromSource=sourceRows.length?
      el('section',{class:'section'},el('h3',{},t('detail.fromSource')),
        el('p',{class:'hint'},t('detail.fromSourceHint')),
        el('dl',{class:'metadata'},sourceRows.map(([k,v])=>[el('dt',{},k),el('dd',{},String(v))]))):null;
    const mentions=el('div',{
      class:'stack section'
    },el('h3',{},t('detail.mentionsTitle')),d.mentions.length?d.mentions.map(m=>el('section',{
      class:'evidence'
    },el('small',{},t('detail.mentionMeta',{eventType:tEvent(m.event_type),start:m.data.start,end:m.data.end,provider:m.provider})+(m.data.ambiguous?t('detail.ambiguous'):'')+(m.rejected?t('detail.rejected'):'')),el('p',{},m.evidence),m.data.claims.map(c=>el('p',{
      class:'caption'
    },`${c.kind}: ${JSON.stringify(c.value)} · ${c.start}–${c.end} · ${c.evidence}`)))):el('p',{
      class:'hint'
    },t('detail.noMentions')));
    const attempts = el('section', {class:'section stack'},
      el('h3', {}, t('detail.attemptsTitle')),
      (d.traces || []).length ? d.traces.map(trace => el('article', {class:'evidence'},
        el('small', {}, `${trace.provider} · ${trace.model || t('detail.unresolvedModel')} · ${trace.created_at}`),
        badge(trace.status),
        trace.provider === 'ollama' && state.providers.some(p => p.id === 'ollama' && p.status === 'disabled_by_user') ? el('p', {class:'hint'}, t('detail.historicalOllama')) : null,
        trace.evidence?.http_request_status === 'success' ? el('p', {class:'hint'}, t('detail.httpSucceeded')) : null,
        trace.error_code === 'provider_uncertain' ? el('p', {}, t('detail.providerUncertain')) : null,
        trace.error_code ? el('p', {class:'caption'}, trace.error_code) : null,
        Object.keys(trace.evidence || {}).length ? el('pre', {}, JSON.stringify(trace.evidence, null, 2)) : null)) :
        el('p', {class:'hint'}, t('detail.noAttempts')));
    $('detail-content').replaceChildren(...[original?el('p',{class:'original-link'},original):null,metadata,fromSource,text,mentions,attempts].filter(Boolean),el('details',{
      class:'section'
    },el('summary',{},t('detail.rawMetadata')),el('pre',{},JSON.stringify(d.metadata,null,2))));
  }catch(error){
    $('detail-content').replaceChildren(el('p',{},error.message),button(t('detail.retry'),()=>showDocument(id)));
  }
}
async function incidents() {
  const {t,tEvent} = window.i18n;
  const data = await api('/api/incidents?page=' + state.incidentPage);
  const cards = data.items.map(i => {
    const evidence = i.mentions.map(m => el('div', {
      class:'evidence'
    },el('small', {}, `${m.source_namespace} / ${m.source_id} · ${m.language}`),
    el('p', {}, m.evidence),button(t('incidents.inspectOriginal'), () => showDocument(m.document_id), true,'file-search')));
    return el('article', {
      class:'incident'
    },       el('div', {
      class:'incident-top'
    },el('h3', {},icon(eventIcons[i.event_type]||'map-pin'),tEvent(i.event_type)),
    i.conflicts.length?badge('different_counts'):el('small',{},t('incidents.mentionsCount',{count:i.mentions.length}))),i.conflicts.map(c => el('p', {
      class:'conflict'
    }, `${c.unit}: ${c.values.join(' vs ')}. ${window.i18n.tBackend(c.interpretation)}.`)), evidence);
  });
  const list = el('div', {
    class:'panel'
  }, cards.length ? cards : empty(t('incidents.emptyTitle'),     t('incidents.emptyDesc'), button(t('incidents.emptyAction'), () => location.hash='ingest')));
  const prev = button(t('docs.prev'), () => {
    state.incidentPage--;
    render();
  }, true);
  prev.disabled = state.incidentPage === 1;
  const next = button(t('docs.next'), () => {
    state.incidentPage++;
    render();
  }, true);
  next.disabled = !data.has_next;
  return el('div',{class:'stack'},guideDisclosure('incidents.guideSummary','incidents.guideBody'),list, el('div', {
    class:'pagination'
  }, prev, el('span', {}, t('incidents.pagination',{total:data.total,page:state.incidentPage})), next));
}
async function review() {
  const {t} = window.i18n;
  const data=await api('/api/relations');
  if(!data.items.length)return el('div',{class:'stack'},
    guideDisclosure('review.guideSummary','review.guideBody'),
    panel(t('review.queueTitle'),empty(t('review.emptyTitle'),t('review.emptyDesc'),button(t('review.emptyAction'),()=>location.hash='ingest'))));
  return el('div',{
    class:'stack'
  },el('div',{class:'review-intro'},
    el('p',{class:'hint'},t('review.hint')),
    guideDisclosure('review.guideSummary','review.guideBody')),
    data.items.map(r=>{
    const noteField=el('textarea',{
      rows:'2',maxlength:'2000',placeholder:t('review.rationalePlaceholder'),required:'','aria-label':t('review.rationaleAria')
    });
    const actions=el('div',{
      class:'actions'
    });
    for(const [decision,title] of [['same',t('review.same')],['new',t('review.separate')],['reject',t('review.reject')]]){
      const b=button(title,async()=>{
        if (decision === 'reject' && !window.confirm(t('review.rejectConfirm'))) return;
      if(!noteField.value.trim()){
          note(t('review.rationaleRequired'),true);
          noteField.focus();
          return;
        }actions.querySelectorAll('button').forEach(x=>x.disabled=true);
        const result=await action(b,()=>api('/api/relations/'+r.id+'/review',{
          decision,version:r.version,note:noteField.value
        }),t('review.recorded',{title}));
        if(result)render();
        else actions.querySelectorAll('button').forEach(x=>x.disabled=false);
      },decision!=='same',{same:'check',new:'arrows-split',reject:'x'}[decision]);
      actions.append(b);
    }return el('article',{
      class:'review-card'
    },el('div',{
      class:'panel-heading'
    },el('h2',{},t('review.question')),el('span',{
      class:'score'
    },t('review.score',{score:r.score.toFixed(3)}))),el('p',{
      class:'hint'
    },window.i18n.tBackend(r.reason)),el('div',{
      class:'review-evidence'
    },el('div',{
      class:'evidence'
    },el('small',{},[t('review.leftObs'),r.left_source?`${r.left_source} / ${r.left_source_id}`:null,r.left_time?String(r.left_time).slice(0,10):null].filter(Boolean).join(' · ')),el('p',{},r.left_evidence),button(t('review.inspectLeft'),()=>showDocument(r.left_document),true)),el('div',{
      class:'evidence'
    },el('small',{},[t('review.rightObs'),r.right_source?`${r.right_source} / ${r.right_source_id}`:null,r.right_time?String(r.right_time).slice(0,10):null].filter(Boolean).join(' · ')),el('p',{},r.right_evidence),button(t('review.inspectRight'),()=>showDocument(r.right_document),true))),label(t('review.rationaleLabel'),noteField),actions);
  }));
}
function percentage(value) {
  return value===null?window.i18n.t('eval.notDefined'):(value*100).toFixed(1)+'%';
}
async function evaluation() {
  const {t,locale} = window.i18n;
  const results=await api('/api/evaluation');
  const provider=providerSelect('eval-provider');
  const gold=el('textarea',{id:'gold-json',rows:'8',spellcheck:'false',class:'code-input',placeholder:'{ "name": "…", "records": [ … ] }'});
  const file=el('input',{
    type:'file',accept:'.json',id:'gold-file',onchange:async()=>{
      if(!file.files.length)return;
      if(file.files[0].size>LIMITS.gold){
        note(t('eval.goldTooLarge'),true);
        file.value='';
        return;
      }
      gold.value=await file.files[0].text();
      note(t('eval.goldLoaded'));
    }
  });
  const run=button(t('eval.run'),async()=>{
    if(!gold.value.trim()){
      note(t('eval.goldMissing'),true);
      gold.focus();
      return;
    }
    let parsed;
    try{
      if(gold.value.length>LIMITS.gold)throw new Error('over 2 MiB');
      parsed=JSON.parse(gold.value);
    }catch(error){
      note(t('eval.goldInvalid',{error:error.message}),true);
      gold.focus();
      return;
    }
    const result=await action(run,()=>api('/api/evaluation',{
      provider:provider.value,gold:parsed
    }),t('eval.submitted'));
    if(result)startPolling();
  },false,'player-play');
  const schemaHint=JSON.stringify({
    name:'your-annotation-set',records:[{
      id:'unique-id',text:'Report text',relevant:true,event_types:['flood'],incident:'your-incident-id',event_time:null,spans:[{
        start:0,end:5,event_type:'flood'
      }]
    }]
  },null,2);
  const controls=panel(t('eval.title'),el('div',{class:'stack'},
    el('p',{},t('eval.lead')),
    label(t('eval.goldLabel'),gold,t('eval.goldHint')),
    label(t('eval.loadFile'),file),
    el('div',{class:'toolbar'},label(t('eval.provider'),provider),run),
    el('details',{},el('summary',{},t('eval.formatSummary')),
      el('p',{class:'hint'},t('eval.formatHint')),
      el('pre',{},schemaHint))),t('eval.chargesMeta'),'cpu');
  const resultNodes=results.items.map(r=>el('details',{class:'evaluation-result'},
    el('summary',{},el('strong',{},r.provider==='minilm'?'MiniLM':r.provider),` · ${r.name} · ${t('eval.records',{count:r.records})}`,
      el('span',{},`F1 ${percentage(r.relevance.f1)}`)),
    el('p',{class:'caption'},`${new Date(r.created_at).toLocaleString(locale())} · ${r.synthetic?t('eval.markedSynthetic'):t('eval.userAnnotations')}`),
    dataTable([t('eval.col.metric'),t('eval.col.precision'),t('eval.col.recall'),t('eval.col.f1'),t('eval.col.counts')],['relevance','spans','pairs'].map(k=>
      [t('eval.metric.'+k),percentage(r[k].precision),percentage(r[k].recall),percentage(r[k].f1),`${r[k].tp} / ${r[k].fp} / ${r[k].fn}`])),
    r.pair_count?el('p',{},t('eval.pairsMeta',{coverage:percentage(r.pair_coverage),merges:r.false_merges})):null,
    el('p',{class:'caption'},r.limitations)));
  return el('div',{class:'stack'},controls,
    panel(t('eval.historyTitle'),resultNodes.length?resultNodes:empty(t('eval.noResultsTitle'),t('eval.noResultsDesc')),null,'history'));
}
async function providers() {
  const {t} = window.i18n;
  const data=await api('/api/providers');
  state.providers=data.items;
  const names={jev:t('provider.name.jev'),minilm:t('provider.name.minilm'),baseline:t('provider.name.baseline'),ollama:t('provider.name.ollama')};
  return panel(t('provider.modelsTitle'),data.items.map(p=>el('article',{class:'provider'},
    el('div',{class:'provider-top'},el('h3',{},icon(p.id==='jev'?'server':'cpu'),names[p.id]||p.id),badge(p.status)),
    el('p',{},el('code',{},p.model)),
    p.route?el('p',{class:'hint'},p.route+' · '+p.endpoint):null,
    el('details',{},el('summary',{},t('provider.details')),el('p',{},p.detail),
      p.id==='minilm'?el('p',{},t('provider.qwenDrafts',{status:p.generator?t('provider.available'):t('provider.notInstalled')})):null)
  )),t('provider.serverSettings'));
}
async function datasets() {
  const {t,locale} = window.i18n;
  const data=await api('/api/datasets');
  if(!data.items.length)return panel(t('view.datasets'),empty(t('datasets.emptyTitle'),t('datasets.emptyDesc'),startLinks()));
  const day=value=>value?String(value).slice(0,10):'—';
  const rows=data.items.map(i=>[el('strong',{},i.source),i.documents,i.mapped,t('datasets.analysisCell',{analyzed:i.analyzed,pending:i.pending}),
    Object.entries(i.languages).map(([code,count])=>`${code} ${count}`).join(', ')||'—',
    i.earliest_event||i.latest_event?`${day(i.earliest_event)} → ${day(i.latest_event)}`:'—',new Date(i.last_ingested).toLocaleString(locale())]);
  return el('div',{class:'stack'},
    el('p',{class:'hint'},t('datasets.hint',{total:data.total_documents,sources:data.items.length})),
    dataTable([t('datasets.col.source'),t('datasets.col.reports'),t('datasets.col.mapped'),t('datasets.col.analysis'),t('datasets.col.languages'),t('datasets.col.dates'),t('datasets.col.ingested')],rows,t('datasets.caption')));
}
const renderers={
  overview,assistant,sources,ingest,documents,incidents,review,evaluation,providers,datasets
};
function renderChrome() {
  const {t,getLang} = window.i18n;
  $('skip-link').textContent = t('app.skip');
  $('brand-link').setAttribute('aria-label', t('app.brandAria'));
  $('menu').setAttribute('aria-label', t('app.toggleNav'));
  $('navigation').setAttribute('aria-label', t('app.navAria'));
  $('lang-switch').setAttribute('aria-label', t('app.langAria'));
  $('refresh').setAttribute('aria-label', t('app.refreshAria'));
  $('refresh').setAttribute('title', t('app.refreshTitle'));
  $('export').setAttribute('aria-label', t('app.exportAria'));
  $('export').setAttribute('title', t('app.exportTitle'));
  $('ask-link').replaceChildren(icon('messages'), t('app.askCta'));
  $('close-detail').setAttribute('aria-label', t('app.closeDetailAria'));
  $('close-detail').setAttribute('title', t('app.closeDetailTitle'));

  const lang = getLang();
  $('lang-switch').querySelectorAll('.lang-btn').forEach(btn => {
    const active = btn.dataset.lang === lang;
    btn.setAttribute('aria-pressed', String(active));
    btn.classList.toggle('active', active);
  });

  const nav = $('navigation');
  nav.replaceChildren();
  for (const [key, glyph, group] of viewOrder) {
    if (group) nav.append(el('div',{class:'workspace-label'},t('nav.group.'+group)));
    const link = el('a',{href:'#'+key},icon(glyph),t('view.'+key));
    link.setAttribute('aria-current', key === state.view ? 'page' : 'false');
    nav.append(link);
  }
}
async function render() {
  const {t} = window.i18n;
  const sequence=++state.load;
  const view=state.view;
  const viewTitle=t('view.'+view);
  $('ask-link').hidden=view==='assistant';
  $('title').textContent=viewTitle;
  $('subtitle').textContent=t('subtitle.'+view);
  document.title=viewTitle+' · NCrisis';
  document.querySelectorAll('nav a').forEach(a=>a.setAttribute('aria-current',a.getAttribute('href')==='#'+view?'page':'false'));
  $('content').setAttribute('aria-busy','true');
  $('content').replaceChildren(el('p',{
    class:'loading'
  },t('app.loadingView',{view:viewTitle.toLowerCase()})));
  try{
    const result=await renderers[view]();
    if(sequence!==state.load)return;
    $('content').replaceChildren(result);
  }catch(error){
    if(sequence!==state.load)return;
    $('content').replaceChildren(el('div',{
      class:'error-state'
    },el('h2',{},t('app.viewUnavailable')),el('p',{},error.message),button(t('app.retryView'),render)));
  }finally{
    if(sequence===state.load)$('content').setAttribute('aria-busy','false');
  }
}
let polling=false;
async function startPolling() {
  if(polling)return;
  polling=true;
  try{
    let active=true;
    while(active){
      await new Promise(resolve=>setTimeout(resolve,1500));
      const jobs=await api('/api/jobs');
      active=jobs.items.some(j=>['pending','running'].includes(j.status));
      if(['overview','evaluation','ingest'].includes(state.view))await render();
      if(!active)note(window.i18n.t('app.processingFinished'));
    }
  }catch(error){
    note(window.i18n.t('app.jobUnavailable',{error:error.message}),true);
  }finally{
    polling=false;
  }
}
function route() {
  toggleMenu(false);
  if ($('detail').open) { $('detail').close(); state.openDocId = null; }
  const hash = location.hash.slice(1);
  state.view=validViews.has(hash)?hash:'overview';
  $('notice').hidden=true;
  render();
}
function toggleMenu(open) {
  $('menu').setAttribute('aria-expanded',String(open));
  $('menu').replaceChildren(icon(open?'x':'menu-2'));
}
async function init() {
  renderChrome();
  toggleMenu(false);
  document.querySelector('.skip').onclick=event=>{
    event.preventDefault();
    toggleMenu(false);
    $('main').focus();
  };
  $('menu').onclick=()=>toggleMenu($('menu').getAttribute('aria-expanded')!=='true');
  $('navigation').onclick=()=>toggleMenu(false);
  $('lang-switch').querySelectorAll('.lang-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      if (btn.dataset.lang === window.i18n.getLang()) return;
      window.i18n.setLang(btn.dataset.lang);
      renderChrome();
      render();
      if ($('detail').open && state.openDocId) showDocument(state.openDocId);
    });
  });
  document.addEventListener('keydown',event=>{
    if(event.key==='Escape'&&$('menu').getAttribute('aria-expanded')==='true'){
      toggleMenu(false);$('menu').focus();
    }
  });
  $('refresh').append(icon('refresh'));
  $('export').append(icon('download'));
  $('close-detail').append(icon('x'));
  $('refresh').addEventListener('click',render);
  $('close-detail').addEventListener('click',()=>{$('detail').close();state.openDocId=null;});
  $('detail').addEventListener('close',()=>{state.openDocId=null;});
  window.addEventListener('hashchange',route);
  try{
    state.token=(await api('/api/session')).token;
    state.providers=(await api('/api/providers')).items;
    route();
    const jobs=await api('/api/jobs');
    if(jobs.items.some(j=>['pending','running'].includes(j.status)))startPolling();
  }catch(error){
    const {t} = window.i18n;
    $('content').replaceChildren(el('div',{
      class:'error-state'
    },el('h2',{},t('app.connFailed')),el('p',{},error.message),button(t('app.reconnect'),()=>location.reload())));
  }
}
init();
