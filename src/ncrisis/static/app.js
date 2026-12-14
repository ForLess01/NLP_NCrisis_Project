'use strict';
const $ = id => document.getElementById(id);
const state = {
  token: '', view: 'overview', page: 1, incidentPage: 1, providers: [], analyzeSync: true, query: '', language: '', source: '', load: 0
};
const views = {
  overview:['Overview','layout-dashboard'],
  assistant:['Assistant','messages'],
  sources:['Sources','database-import'],
  ingest:['Add reports','file-upload'],
  documents:['Documents','files'],
  incidents:['Incidents','map-pin'],
  review:['Human review','clipboard-check'],
  evaluation:['Evaluation','chart-histogram'],
  providers:['Providers','cpu'],
  datasets:['Datasets','database']
};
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
  },value.replaceAll('_',' '));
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
const LIMITS={text:30000,bytes:32*1024*1024,rows:100000,gold:2*1024*1024};
const RELIEFWEB_DOCS='https://apidoc.reliefweb.int/';
function externalLink(url,text){
  if(typeof url!=='string'||!url.startsWith('https://'))return null;
  return el('a',{href:url,target:'_blank',rel:'noopener noreferrer'},text,icon('external-link'));
}
function startLinks() {
  return el('div',{class:'start-links'},
    el('a',{class:'button',href:'#sources'},icon('database-import'),'Fetch live sources'),
    el('a',{class:'button secondary',href:'#ingest'},icon('file-upload'),'Add your own reports'));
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
function providerSelect(id) {
  const n=select(state.providers.map(p=>[p.id,p.id==='minilm'?'MiniLM · local hybrid':p.id==='baseline'?'Baseline · offline / deterministic':p.id==='ollama'?(p.status==='disabled_by_user'?'Ollama · disabled by user':'Ollama · local candidate classifier'):(p.route==='vercel_gateway'?'Jev · Vercel Gateway classifier':'Jev · direct TypeSafe classifier')]),'baseline',id);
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
  if(!response.ok)throw new Error(typeof value.detail==='string'?value.detail:'Invalid input. Check required fields and limits.');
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
  if(!rows.length)return empty('No events yet','Analyze reports to see the breakdown.');
  const total=rows.reduce((sum,row)=>sum+row.count,0);
  return el('ul',{class:'events'},rows.map(({event_type:kind,count})=>
    el('li',{class:kind},icon(eventIcons[kind]||'map-pin'),el('span',{},kind),
      el('strong',{},count),el('progress',{value:count,max:total,'aria-label':kind+' mentions'}))));
}
function metric(name,value,glyph,route) {
  return el('a',{class:'metric',href:'#'+route},icon(glyph),
    el('span',{class:'metric-label'},name),el('strong',{class:'metric-value'},value));
}
async function overview() {
  const [data,jobs]=await Promise.all([api('/api/overview'),api('/api/jobs')]);
  const c=data.counts;
  if(!c.documents)return el('section',{class:'panel first-run','aria-labelledby':'first-run-title'},
    el('h2',{id:'first-run-title'},icon('info-circle'),'Get started'),
    el('p',{},'No reports are stored yet. Everything shown here comes from reports you fetch or add.'),
    startLinks());
  const metrics=el('div',{
    class:'metrics'
  },metric('Reports',c.documents,'files','documents'),metric('Mentions',c.mentions,'report-search','incidents'),
    metric('Incident groups',c.incidents,'stack','incidents'),metric('Awaiting review',c.uncertain,'clipboard-check','review'));
  const intake=el('div',{class:'field-actions'},
    button(c.pending?`Analyze pending (${c.pending})`:'Add reports',()=>location.hash='ingest',false,'plus'));
  return el('div',{},metrics,el('div',{class:'grid situation'},fieldMap(data),
    panel('Event types',eventChart(data.event_types),'Mentions','chart-bar')),
    el('section',{class:'section'},el('div',{class:'panel-heading'},
      el('h2',{},icon('history'),'Recent activity'),intake),jobTable(jobs.items)));
}
function jobTable(jobs) {
  if(!jobs.length)return el('div',{
    class:'panel'
  },empty('No activity yet','Fetch a live source or add a report.'));
  return dataTable(['Job / provider','Status','Processed','Outcome','Updated'],jobs.map(j=>[el('div',{},el('strong',{},j.kind),el('p',{
    class:'caption'
  },j.provider)),el('div',{},badge(j.status),j.error?el('p',{
    class:'caption'
  },j.error):null),`${j.processed} / ${j.total}`,`${j.succeeded} success · ${j.failed} failed`,new Date(j.updated_at).toLocaleTimeString()]));
}
function lastSyncText(sync) {
  if(!sync)return 'Not fetched yet.';
  const when=new Date(sync.created_at).toLocaleString();
  const counts=`${sync.inserted} new · ${sync.duplicates} duplicates · ${sync.rejected} rejected`;
  if(sync.status==='failed')return `Last fetch failed (${when}): ${sync.error||'unknown error'}`;
  return `Last fetch ${sync.status} (${when}): ${sync.fetched} fetched · ${counts}`;
}
function storedText(count) {
  return `${count} stored`;
}
async function sources() {
  const data=await api('/api/sources');
  const analyze=el('input',{type:'checkbox',id:'sync-analyze',checked:state.analyzeSync?'':undefined});
  analyze.checked=state.analyzeSync;
  analyze.addEventListener('change',()=>{state.analyzeSync=analyze.checked;});
  const cards=new Map();
  function card(item) {
    const result=el('p',{class:'sync-result','aria-live':'polite'},lastSyncText(item.last_sync));
    const stored=el('strong',{class:'stored'},storedText(item.documents));
    const fetchButton=button('Fetch latest',async()=>{
      fetchButton.disabled=true;
      fetchButton.setAttribute('aria-busy','true');
      fetchButton.replaceChildren(icon('refresh'),'Fetching…');
      result.className='sync-result';
      result.textContent=`Contacting ${item.label}…`;
      try {
        const r=await api(`/api/sources/${encodeURIComponent(item.name)}/sync`,{analyze:state.analyzeSync});
        result.textContent=`Fetched ${r.fetched} · ${r.inserted} new · ${r.duplicates} duplicates · ${r.rejected} rejected.`+
          (r.job_id?' Analysis started.':r.inserted&&!state.analyzeSync?' Analyze them from Add reports.':'');
        if(r.job_id)startPolling();
        refreshCounts();
      } catch(error) {
        result.className='sync-result error-text';
        result.textContent=error.message;
      } finally {
        fetchButton.disabled=false;
        fetchButton.removeAttribute('aria-busy');
        fetchButton.replaceChildren(icon('refresh'),'Fetch latest');
      }
    },false,'refresh');
    const unconfigured=item.status==='unconfigured';
    if(unconfigured)fetchButton.disabled=true;
    cards.set(item.name,stored);
    return el('article',{class:'source-card','data-source':item.name},
      el('div',{class:'source-top'},el('h3',{},item.label),stored),
      el('p',{},item.description),
      el('small',{},'License: '+item.license),
      unconfigured?el('p',{class:'source-note'},
        item.name==='reliefweb'?'ReliefWeb needs an approved appname. Set it in NCRISIS_RELIEFWEB_APPNAME on the server and restart. ':
          'This source is not configured on the server. ',
        item.name==='reliefweb'?externalLink(RELIEFWEB_DOCS,'ReliefWeb API documentation'):null):result,
      el('div',{class:'source-actions'},fetchButton,externalLink(item.homepage,'Homepage')));
  }
  async function refreshCounts() {
    try {
      for(const item of (await api('/api/sources')).items)cards.get(item.name)?.replaceChildren(storedText(item.documents));
    } catch(error) { /* counts refresh on the next visit */ }
  }
  if(!data.items.length)return panel('Sources',empty('No sources available','This server has no public sources enabled.'));
  return el('div',{class:'stack'},
    el('p',{class:'hint'},'Fetch public reports on demand. Nothing is imported until you click, and a failed fetch imports nothing.'),
    el('div',{class:'source-options'},el('label',{class:'check',for:'sync-analyze'},analyze,'Analyze after import')),
    el('div',{class:'source-grid'},data.items.map(card)));
}
async function ingest() {
  const text=el('textarea',{
    id:'report-text',required:'',maxlength:String(LIMITS.text),placeholder:'Paste or type the report text'
  });
  const source=el('input',{
    id:'report-source',value:'manual',required:'',maxlength:'120'
  });
  const sourceId=el('input',{
    id:'report-id',maxlength:'200',placeholder:'Optional stable publisher ID'
  });
  const language=select([['unknown','Unknown'],['en','English'],['es','Spanish'],['other','Other']],'unknown','report-language');
  const eventTime=el('input',{
    id:'report-time',type:'date'
  });
  const submit=el('button',{
    type:'submit'
  },icon('plus'),'Save source report');
  const form=el('form',{
    class:'form-grid',onsubmit:async event=>{
      event.preventDefault();
      const result=await action(submit,()=>api('/api/documents',{
        text:text.value,source_namespace:source.value,source_id:sourceId.value||null,language:language.value,event_time:eventTime.value||null
      }),r=>r.status==='duplicate'?'Already stored; nothing changed.':'Report saved. Analyze pending reports when you are ready.');
      if(result&&result.status!=='duplicate'){text.value='';sourceId.value='';}
    }
  },el('div',{
    class:'full'
  },label('Report text *',text,`Up to ${LIMITS.text.toLocaleString('en-US')} characters.`)),label('Source namespace *',source,'Where the report comes from, for example your organization.'),label('Source ID',sourceId,'Reusing an ID with the same text is detected as a duplicate.'),label('Language',language,'Language is not detected automatically.'),label('Verified event date',eventTime),el('div',{
    class:'full actions'
  },submit));
  const file=el('input',{
    type:'file',accept:'.csv,.jsonl',id:'import-file'
  });
  const schema=select([['generic','Generic CSV / JSONL'],['humset','HumSet excerpt schema']],'generic','import-schema');
  const importButton=button('Import source file',async()=>{
    if(!file.files.length){
      note('Choose a CSV or JSONL file first.',true);
      return;
    }const f=file.files[0];
    if(f.size>LIMITS.bytes){
      note('Upload exceeds 32 MiB.',true);
      return;
    }const result=await action(importButton,async()=>api('/api/import?schema='+schema.value,await f.arrayBuffer(),{
      headers:{
        'Content-Type':f.name.endsWith('.csv')?'text/csv':'application/jsonl','X-Filename':f.name
      }
    }),r=>`${r.inserted} inserted · ${r.duplicates} duplicates. Analyze pending reports when you are ready.`);
    if(result)file.value='';
  },false,'upload');
  const importPanel=el('div',{},label('Source mapping',schema),el('div',{
    class:'upload-zone'
  },label('Choose CSV or JSONL',file),el('small',{},`UTF-8 · Up to ${LIMITS.bytes/1024/1024} MiB or ${LIMITS.rows.toLocaleString('en-US')} records`)),importButton,el('details',{
    class:'prose section'
  },el('summary',{},'File requirements'),el('p',{},`Generic: a text column or field per record; optional source_id, language, event_time, country, lat, lon. HumSet: excerpt and entry_id. Text up to ${LIMITS.text.toLocaleString('en-US')} characters. A single invalid record cancels the import. Increment version for changed sources.`)));
  const provider=providerSelect('analysis-provider');
  const run=button('Analyze pending reports',async()=>{
    const result=await action(run,()=>api('/api/analysis',{
      provider:provider.value
    }),r=>'Analysis job submitted. Follow progress in Overview.');
    if(result)startPolling();
  },false,'player-play');
  return el('div',{},el('div',{
    class:'grid'
  },panel('New report',form,null,'file-text'),panel('Import file',importPanel,null,'file-upload')),el('div',{
    class:'section panel'
  },el('div',{
    class:'panel-heading'
  },el('h2',{},icon('cpu'),'Analysis')),el('div',{
    class:'toolbar'
  },label('Analysis provider',provider),run),el('p',{
    class:'hint'
  },'Only pending reports are processed. Jev may incur charges.')));
}
async function documents() {
  const data=await api(`/api/documents?page=${state.page}&q=${encodeURIComponent(state.query)}&language=${encodeURIComponent(state.language)}&source=${encodeURIComponent(state.source)}`);
  const search=el('input',{
    type:'search',placeholder:'Search the original text',value:state.query,'aria-label':'Search documents'
  });
  const language=select([['','All languages'],['en','English'],['es','Spanish'],['unknown','Unknown'] ],state.language);
  const source=el('input',{
    placeholder:'All source namespaces',value:state.source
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
  },label('Search',search),label('Language',language),label('Source',source),el('button',{
    type:'submit'
  },icon('filter'),'Filter documents'));
  const rows=data.items.map(d=>[el('div',{},el('strong',{},d.source_namespace+' / '+d.source_id),el('p',{
    class:'preview'
  },d.preview),d.version!=='1'?el('small',{},'Version '+d.version):null),d.language,badge(d.analysis_status),new Date(d.ingested_at).toLocaleDateString(),button('View evidence',()=>showDocument(d.id),true,'file-search')]);
  const prev=button('Previous',()=>{
    state.page--;
    render();
  },true);
  prev.disabled=state.page<=1;
  const next=button('Next',()=>{
    state.page++;
    render();
  },true);
  next.disabled=state.page*data.limit>=data.total;
  return el('div',{},filter,data.items.length?dataTable(['Source & text','Language','Analysis','Ingested','Evidence'],rows):panel('Documents',empty('No matching documents',data.total?'Change the search filters.':'Ingest your first source report to start the evidence ledger.',button('Ingest a report',()=>location.hash='ingest'))),el('div',{
    class:'pagination'
  },prev,el('span',{},`${data.total} records · Page ${state.page}`),next));
}
async function showDocument(id) {
  const dialog=$('detail');
  $('detail-content').replaceChildren(el('p',{
    class:'loading'
  },'Loading source evidence…'));
  $('detail-title').textContent='Source evidence';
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
    },[['Language',d.language],['Source version',d.version],['Published',d.published_at||'Unknown'],['Event time',d.event_time||'Unknown'],['Ingested',d.ingested_at],['Country',d.country||'Unknown'],['Coordinates',d.lat===null?'Unknown (no geocoding)':`${d.lat}, ${d.lon}${d.metadata?.source_url?' (from source)':''}`],['SHA-256',d.hash]].map(([k,v])=>[el('dt',{},k),el('dd',{},v)]));
    const original=externalLink(d.metadata?.source_url,'Open original');
    const sourceFields=d.metadata?.source_fields;
    // source_fields lists document fields whose values the source reported (sources.py); lat/lon render as one pair.
    const sourceRows=Array.isArray(sourceFields)?sourceFields.filter(name=>name!=='lon').map(name=>{
      if(name==='lat') return ['Coordinates',d.lat===null?'Unknown':`${d.lat}, ${d.lon}`];
      const label={text:'Text',country:'Country',event_time:'Event time',published_at:'Published'}[name]||name;
      return [label,d[name]??'Unknown'];
    }):[];
    const fromSource=sourceRows.length?
      el('section',{class:'section'},el('h3',{},'From source'),
        el('p',{class:'hint'},'Reported by the source, not extracted by NLP.'),
        el('dl',{class:'metadata'},sourceRows.map(([k,v])=>[el('dt',{},k),el('dd',{},String(v))]))):null;
    const mentions=el('div',{
      class:'stack section'
    },el('h3',{},'Atomic mentions and claims'),d.mentions.length?d.mentions.map(m=>el('section',{
      class:'evidence'
    },el('small',{},`${m.event_type} · offsets ${m.data.start}–${m.data.end} · ${m.provider}${m.data.ambiguous?' · ambiguous multi-event sentence':''}${m.rejected?' · rejected from active incidents':''}`),el('p',{},m.evidence),m.data.claims.map(c=>el('p',{
      class:'caption'
    },`${c.kind}: ${JSON.stringify(c.value)} · offsets ${c.start}–${c.end} · ${c.evidence}`)))):el('p',{
      class:'hint'
    },'No extracted mentions. Inspect source language and provider attempts: zero lexical candidates do not establish irrelevance. Automatic language detection is not performed.'));
    const attempts = el('section', {class:'section stack'},
      el('h3', {}, 'Provider attempts and probability evidence'),
      (d.traces || []).length ? d.traces.map(trace => el('article', {class:'evidence'},
        el('small', {}, `${trace.provider} · ${trace.model || 'unresolved model'} · ${trace.created_at}`),
        badge(trace.status),
        trace.provider === 'ollama' && state.providers.some(p => p.id === 'ollama' && p.status === 'disabled_by_user') ? el('p', {class:'hint'}, 'Historical Ollama record. Ollama is currently disabled by user configuration; this view does not contact it.') : null,
        trace.evidence?.http_request_status === 'success' ? el('p', {class:'hint'}, 'Provider HTTP request succeeded; classification policy is recorded separately below.') : null,
        trace.error_code === 'provider_uncertain' ? el('p', {}, 'Provider abstained: no mentions were accepted or rejected for this document. Inspect the source and probabilities; explicitly retry with another provider if appropriate.') : null,
        trace.error_code ? el('p', {class:'caption'}, trace.error_code) : null,
        Object.keys(trace.evidence || {}).length ? el('pre', {}, JSON.stringify(trace.evidence, null, 2)) : null)) :
        el('p', {class:'hint'}, 'No provider attempts recorded.'));
    $('detail-content').replaceChildren(...[original?el('p',{class:'original-link'},original):null,metadata,fromSource,text,mentions,attempts].filter(Boolean),el('details',{
      class:'section'
    },el('summary',{},'Original source metadata'),el('pre',{},JSON.stringify(d.metadata,null,2))));
  }catch(error){
    $('detail-content').replaceChildren(el('p',{},error.message),button('Retry evidence',()=>showDocument(id)));
  }
}
async function incidents() {
  const data = await api('/api/incidents?page=' + state.incidentPage);
  const cards = data.items.map(i => {
    const evidence = i.mentions.map(m => el('div', {
      class:'evidence'
    },el('small', {}, `${m.source_namespace} / ${m.source_id} · ${m.language}`),
    el('p', {}, m.evidence),button('Inspect original', () => showDocument(m.document_id), true,'file-search')));
    return el('article', {
      class:'incident'
    },       el('div', {
      class:'incident-top'
    },el('h3', {},icon(eventIcons[i.event_type]||'map-pin'),i.event_type),
    i.conflicts.length?badge('different_counts'):el('small',{},`${i.mentions.length} mentions`)),i.conflicts.map(c => el('p', {
      class:'conflict'
    }, `${c.unit}: ${c.values.join(' vs ')}. ${c.interpretation}.`)), evidence);
  });
  const list = el('div', {
    class:'panel'
  }, cards.length ? cards : empty('No incident evidence yet',     'Analysis creates separate incident groups. A human review connects them.', button('Ingest reports', () => location.hash='ingest')));
  const prev = button('Previous', () => {
    state.incidentPage--;
    render();
  }, true);
  prev.disabled = state.incidentPage === 1;
  const next = button('Next', () => {
    state.incidentPage++;
    render();
  }, true);
  next.disabled = !data.has_next;
  return el('div', {},list, el('div', {
    class:'pagination'
  }, prev, el('span', {}, `${data.total} incident groups · Page ${state.incidentPage}`), next));
}
async function review() {
  const data=await api('/api/relations');
  if(!data.items.length)return panel('Review queue',empty('No uncertain candidates','Analyze at least two related source reports to compare candidate evidence.',button('Open intake',()=>location.hash='ingest')));
  return el('div',{
    class:'stack'
  },el('p',{
    class:'hint'
  },'Up to 100 matches. Scores indicate similarity, not probability.'),data.items.map(r=>{
    const noteField=el('textarea',{
      rows:'2',maxlength:'2000',placeholder:'Explain the evidence supporting your decision',required:'','aria-label':'Review rationale'
    });
    const actions=el('div',{
      class:'actions'
    });
    for(const [decision,title] of [['same','Same incident'],['new','Separate incidents'],['reject','Reject left mention']]){
      const b=button(title,async()=>{
        if (decision === 'reject' && !window.confirm('Reject the left mention from active incident evidence? Original source and decision history will remain preserved.')) return;
      if(!noteField.value.trim()){
          note('Add a review rationale before deciding.',true);
          noteField.focus();
          return;
        }actions.querySelectorAll('button').forEach(x=>x.disabled=true);
        const result=await action(b,()=>api('/api/relations/'+r.id+'/review',{
          decision,version:r.version,note:noteField.value
        }),`Decision recorded: ${title}. History is preserved.`);
        if(result)render();
        else actions.querySelectorAll('button').forEach(x=>x.disabled=false);
      },decision!=='same',{same:'check',new:'arrows-split',reject:'x'}[decision]);
      actions.append(b);
    }return el('article',{
      class:'review-card'
    },el('div',{
      class:'panel-heading'
    },el('h2',{},'Do these describe the same incident?'),el('span',{
      class:'score'
    },r.score.toFixed(3)+' score')),el('p',{
      class:'hint'
    },r.reason),el('div',{
      class:'review-evidence'
    },el('div',{
      class:'evidence'
    },el('small',{},'Left observation'),el('p',{},r.left_evidence),button('Inspect left source',()=>showDocument(r.left_document),true)),el('div',{
      class:'evidence'
    },el('small',{},'Right observation'),el('p',{},r.right_evidence),button('Inspect right source',()=>showDocument(r.right_document),true))),label('Decision rationale *',noteField),actions);
  }));
}
function percentage(value) {
  return value===null?'Not defined':(value*100).toFixed(1)+'%';
}
async function evaluation() {
  const results=await api('/api/evaluation');
  const provider=providerSelect('eval-provider');
  const gold=el('textarea',{id:'gold-json',rows:'8',spellcheck:'false',class:'code-input',placeholder:'{ "name": "…", "records": [ … ] }'});
  const file=el('input',{
    type:'file',accept:'.json',id:'gold-file',onchange:async()=>{
      if(!file.files.length)return;
      if(file.files[0].size>LIMITS.gold){
        note('Gold file exceeds 2 MiB.',true);
        file.value='';
        return;
      }
      gold.value=await file.files[0].text();
      note('Gold file loaded. Review it, then run the evaluation.');
    }
  });
  const run=button('Run evaluation',async()=>{
    if(!gold.value.trim()){
      note('Provide annotated gold: paste JSON or load a file. No gold, no score.',true);
      gold.focus();
      return;
    }
    let parsed;
    try{
      if(gold.value.length>LIMITS.gold)throw new Error('over 2 MiB');
      parsed=JSON.parse(gold.value);
    }catch(error){
      note('Gold is not valid JSON: '+error.message,true);
      gold.focus();
      return;
    }
    const result=await action(run,()=>api('/api/evaluation',{
      provider:provider.value,gold:parsed
    }),'Evaluation submitted.');
    if(result)startPolling();
  },false,'player-play');
  const schemaHint=JSON.stringify({
    name:'your-annotation-set',records:[{
      id:'unique-id',text:'Report text',relevant:true,event_types:['flood'],incident:'your-incident-id',event_time:null,spans:[{
        start:0,end:5,event_type:'flood'
      }]
    }]
  },null,2);
  const controls=panel('Score a model on your annotations',el('div',{class:'stack'},
    el('p',{},'No gold, no score. NCrisis measures a model only against annotations you provide; nothing is built in.'),
    label('Annotated gold JSON',gold,`1–500 records with unique IDs, up to 2 MiB.`),
    label('Or load a .json file',file),
    el('div',{class:'toolbar'},label('Provider',provider),run),
    el('details',{},el('summary',{},'Gold format'),
      el('p',{class:'hint'},'Schema hint only. Replace every value with your own annotations; this is not data to run.'),
      el('pre',{},schemaHint))),'Jev may incur charges','cpu');
  const resultNodes=results.items.map(r=>el('details',{class:'evaluation-result'},
    el('summary',{},el('strong',{},r.provider==='minilm'?'MiniLM':r.provider),` · ${r.name} · ${r.records} records`,
      el('span',{},`F1 ${percentage(r.relevance.f1)}`)),
    el('p',{class:'caption'},`${new Date(r.created_at).toLocaleString()} · ${r.synthetic?'Marked synthetic by its gold file':'User-supplied annotations'}`),
    dataTable(['Metric','Precision','Recall','F1','TP / FP / FN'],['relevance','spans','pairs'].map(k=>
      [k,percentage(r[k].precision),percentage(r[k].recall),percentage(r[k].f1),`${r[k].tp} / ${r[k].fp} / ${r[k].fn}`])),
    r.pair_count?el('p',{},`Pair coverage: ${percentage(r.pair_coverage)} · False merges: ${r.false_merges}`):null,
    el('p',{class:'caption'},r.limitations)));
  return el('div',{class:'stack'},controls,
    panel('Run history',resultNodes.length?resultNodes:empty('No results yet','Run an evaluation on your gold to see scores here.'),null,'history'));
}
async function providers() {
  const data=await api('/api/providers');
  state.providers=data.items;
  const names={jev:'TypeSafe Jev',minilm:'MiniLM',baseline:'Lexical baseline',ollama:'Ollama'};
  return panel('Models',data.items.map(p=>el('article',{class:'provider'},
    el('div',{class:'provider-top'},el('h3',{},icon(p.id==='jev'?'server':'cpu'),names[p.id]||p.id),badge(p.status)),
    el('p',{},el('code',{},p.model)),
    p.route?el('p',{class:'hint'},p.route+' · '+p.endpoint):null,
    el('details',{},el('summary',{},'Details'),el('p',{},p.detail),
      p.id==='minilm'?el('p',{},`Qwen drafts: ${p.generator?'available':'not installed'}`):null)
  )),'Server settings');
}
async function datasets() {
  const data=await api('/api/datasets');
  if(!data.items.length)return panel('Datasets',empty('No data stored yet','Counts appear here once you fetch a source or add reports.',startLinks()));
  const day=value=>value?String(value).slice(0,10):'—';
  const rows=data.items.map(i=>[el('strong',{},i.source),i.documents,i.mapped,`${i.analyzed} analyzed · ${i.pending} pending`,
    Object.entries(i.languages).map(([code,count])=>`${code} ${count}`).join(', ')||'—',
    i.earliest_event||i.latest_event?`${day(i.earliest_event)} → ${day(i.latest_event)}`:'—',new Date(i.last_ingested).toLocaleString()]);
  return el('div',{class:'stack'},
    el('p',{class:'hint'},`${data.total_documents} stored versions across ${data.items.length} sources, counted from the local database.`),
    dataTable(['Source','Reports','Mapped','Analysis','Languages','Event dates','Last ingested'],rows,'Stored datasets by source'));
}
const renderers={
  overview,assistant,sources,ingest,documents,incidents,review,evaluation,providers,datasets
};
async function render() {
  const sequence=++state.load;
  const view=state.view;
  $('ask-link').hidden=view==='assistant';
  $('title').textContent=views[view][0];
  document.title=views[view][0]+' · NCrisis';
  document.querySelectorAll('nav a').forEach(a=>a.setAttribute('aria-current',a.getAttribute('href')==='#'+view?'page':'false'));
  $('content').setAttribute('aria-busy','true');
  $('content').replaceChildren(el('p',{
    class:'loading'
  },'Loading '+views[view][0].toLowerCase()+'…'));
  try{
    const result=await renderers[view]();
    if(sequence!==state.load)return;
    $('content').replaceChildren(result);
    $('connection').replaceChildren(icon('device-desktop'),'Local workspace');
  }catch(error){
    if(sequence!==state.load)return;
    $('content').replaceChildren(el('div',{
      class:'error-state'
    },el('h2',{},'This view is unavailable'),el('p',{},error.message),button('Retry view',render)));
    $('connection').textContent='Connection unavailable';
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
      if(['overview','evaluation'].includes(state.view))await render();
      if(!active)note('Processing finished. Inspect job outcomes and measured results.');
    }
  }catch(error){
    note('Job progress unavailable: '+error.message,true);
  }finally{
    polling=false;
  }
}
function route() {
  toggleMenu(false);
  state.view=Object.hasOwn(views,location.hash.slice(1))?location.hash.slice(1):'overview';
  $('notice').hidden=true;
  render();
}
function toggleMenu(open) {
  $('menu').setAttribute('aria-expanded',String(open));
  $('menu').replaceChildren(icon(open?'x':'menu-2'));
}
async function init() {
  const groups={overview:'Workspace',sources:'Reports',evaluation:'Analysis'};
  for(const [key,[label,glyph]] of Object.entries(views)){
    if(groups[key])$('navigation').append(el('div',{class:'workspace-label'},groups[key]));
    $('navigation').append(el('a',{href:'#'+key},icon(glyph),label));
  }
  toggleMenu(false);
  document.querySelector('.skip').onclick=event=>{
    event.preventDefault();
    toggleMenu(false);
    $('main').focus();
  };
  $('menu').onclick=()=>toggleMenu($('menu').getAttribute('aria-expanded')!=='true');
  $('navigation').onclick=()=>toggleMenu(false);
  document.addEventListener('keydown',event=>{
    if(event.key==='Escape'&&$('menu').getAttribute('aria-expanded')==='true'){
      toggleMenu(false);$('menu').focus();
    }
  });
  $('refresh').append(icon('refresh'));
  $('export').append(icon('download'));
  $('ask-link').prepend(icon('messages'));
  $('close-detail').append(icon('x'));
  $('refresh').addEventListener('click',render);
  $('close-detail').addEventListener('click',()=>$('detail').close());
  window.addEventListener('hashchange',route);
  try{
    state.token=(await api('/api/session')).token;
    state.providers=(await api('/api/providers')).items;
    route();
    const jobs=await api('/api/jobs');
    if(jobs.items.some(j=>['pending','running'].includes(j.status)))startPolling();
  }catch(error){
    $('content').replaceChildren(el('div',{
      class:'error-state'
    },el('h2',{},'Workspace connection failed'),el('p',{},error.message),button('Reconnect',()=>location.reload())));
    $('connection').textContent='Offline';
  }
}
init();
