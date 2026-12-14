'use strict';
const $ = id => document.getElementById(id);
const state = {
  token: '', view: 'overview', page: 1, incidentPage: 1, providers: [], gold: null, query: '', language: '', source: '', load: 0
};
const views = {
  overview:['Overview','layout-dashboard'],
  assistant:['Assistant','messages'],
  ingest:['Ingest reports','file-upload'],
  documents:['Documents','files'],
  incidents:['Incidents','map-pin'],
  review:['Human review','clipboard-check'],
  evaluation:['Evaluation','chart-histogram'],
  providers:['Providers','cpu'],
  datasets:['Dataset audit','database']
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
  const metrics=el('div',{
    class:'metrics'
  },metric('Reports',c.documents,'files','documents'),metric('Mentions',c.mentions,'report-search','incidents'),
    metric('Incident groups',c.incidents,'stack','incidents'),metric('Awaiting review',c.uncertain,'clipboard-check','review'));
  const intake=el('div',{class:'field-actions'},fieldDemoButton(),
    button(c.pending?`Analyze pending (${c.pending})`:'Add reports',()=>location.hash='ingest',false,'plus'));
  return el('div',{},metrics,el('div',{class:'grid situation'},fieldMap(data),
    panel('Event types',eventChart(data.event_types),'Mentions','chart-bar')),
    el('section',{class:'section'},el('div',{class:'panel-heading'},
      el('h2',{},icon('history'),'Recent activity'),intake),jobTable(jobs.items)));
}
function jobTable(jobs) {
  if(!jobs.length)return el('div',{
    class:'panel'
  },empty('No activity yet','Import a report or load the demo.'));
  return dataTable(['Job / provider','Status','Processed','Outcome','Updated'],jobs.map(j=>[el('div',{},el('strong',{},j.kind),el('p',{
    class:'caption'
  },j.provider)),el('div',{},badge(j.status),j.error?el('p',{
    class:'caption'
  },j.error):null),`${j.processed} / ${j.total}`,`${j.succeeded} success · ${j.failed} failed`,new Date(j.updated_at).toLocaleTimeString()]));
}
async function ingest() {
  const text=el('textarea',{
    id:'report-text',required:'',maxlength:'30000',placeholder:'Flood in Lima damaged 12 homes. Relief teams need water.'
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
      await action(submit,()=>api('/api/documents',{
        text:text.value,source_namespace:source.value,source_id:sourceId.value||null,language:language.value,event_time:eventTime.value||null
      }),r=>`Source ${r.status}. Run analysis when you are ready.`);
    }
  },el('div',{
    class:'full'
  },label('Report text *',text)),label('Source namespace *',source),label('Source ID',sourceId),label('Language',language),label('Verified event date',eventTime),el('div',{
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
    if(f.size>32*1024*1024){
      note('Upload exceeds 32 MiB.',true);
      return;
    }await action(importButton,async()=>api('/api/import?schema='+schema.value,await f.arrayBuffer(),{
      headers:{
        'Content-Type':f.name.endsWith('.csv')?'text/csv':'application/jsonl','X-Filename':f.name
      }
    }),r=>`${r.inserted} inserted · ${r.duplicates} duplicates.`);
  },false,'upload');
  const importPanel=el('div',{},label('Source mapping',schema),el('div',{
    class:'upload-zone'
  },label('Choose CSV or JSONL',file),el('small',{},'UTF-8 · Up to 32 MiB or 100,000 records')),importButton,el('details',{
    class:'prose section'
  },el('summary',{},'File requirements'),el('p',{},'Generic: text. HumSet: excerpt and entry_id. A single invalid record cancels the import. Increment version for changed sources.')));
  const provider=providerSelect('analysis-provider');
  const run=button('Analyze pending reports',async()=>{
    const result=await action(run,()=>api('/api/analysis',{
      provider:provider.value
    }),r=>'Analysis job submitted. Follow progress in Overview.');
    if(result)startPolling();
  },false,'player-play');
  const demo=button('Load synthetic demo',async()=>action(demo,()=>api('/api/demo',{}),r=>`${r.inserted} synthetic documents added · ${r.duplicates} existing`),true,'flask-2');
  return el('div',{},el('div',{
    class:'grid'
  },panel('New report',form,null,'file-text'),panel('Import file',importPanel,null,'file-upload')),el('div',{
    class:'section panel'
  },el('div',{
    class:'panel-heading'
  },el('h2',{},icon('cpu'),'Analysis')),el('div',{
    class:'toolbar'
  },label('Analysis provider',provider),run,demo),el('p',{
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
    },[['Language',d.language],['Source version',d.version],['Published',d.published_at||'Unknown'],['Event time',d.event_time||'Unknown'],['Ingested',d.ingested_at],['Country',d.country||'Unknown'],['Coordinates',d.lat===null?'Unknown (no geocoding)':`${d.lat}, ${d.lon}`],['SHA-256',d.hash]].map(([k,v])=>[el('dt',{},k),el('dd',{},v)]));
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
    $('detail-content').replaceChildren(metadata,text,mentions,attempts,el('details',{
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
  const file=el('input',{
    type:'file',accept:'.json',id:'gold-file',onchange:async()=>{
      state.gold=null;
      try{
        if(!file.files.length)return;
        if(file.files[0].size>2*1024*1024)throw new Error('Gold file exceeds 2 MiB.');
        state.gold=JSON.parse(await file.files[0].text());
        goldStatus.textContent='Loaded gold: '+(state.gold.name||'unnamed')+' · server validation runs on submit';
      }catch(error){
        goldStatus.textContent='Invalid gold: '+error.message;
        note(error.message,true);
      }
    }
  });
  const goldStatus=el('p',{
    class:'gold-status'
  },state.gold?'Gold loaded: '+state.gold.name:'Default: 8 synthetic examples');
  const run=button('Run evaluation',async()=>{
    const result=await action(run,()=>api('/api/evaluation',{
      provider:provider.value,gold:state.gold
    }),'Evaluation submitted.');
    if(result)startPolling();
  },false,'player-play');
  const reset=button('Use synthetic fixture',()=>{
    state.gold=null;
    file.value='';
    goldStatus.textContent='Built-in synthetic-bilingual-v1 selected.';
  },true);
  const controls=panel('Single model',el('div',{},el('div',{
    class:'toolbar'
  },label('Provider',provider),run),goldStatus,el('details',{},el('summary',{},'Custom annotations'),label('Optional annotated gold JSON',file),reset,el('pre',{},JSON.stringify({
    name:'human-annotated-sample',records:[{
      id:'source-1',text:'Flood in Lima.',relevant:true,event_types:['flood'],incident:'incident-1',event_time:null,spans:[{
        start:0,end:14,event_type:'flood'
      }]
    }]
  },null,2)),el('p',{
    class:'hint'
  },'1–500 records with unique IDs.'))),'Jev may incur charges','cpu');
  const resultNodes=results.items.map(r=>el('details',{class:'evaluation-result'},
    el('summary',{},el('strong',{},r.provider==='minilm'?'MiniLM':r.provider),` · ${r.name} · ${r.records} records`,
      el('span',{},`F1 ${percentage(r.relevance.f1)}`)),
    el('p',{class:'caption'},`${new Date(r.created_at).toLocaleString()} · ${r.synthetic?'Synthetic':'Uploaded annotations'}`),
    dataTable(['Metric','Precision','Recall','F1','TP / FP / FN'],['relevance','spans','pairs'].map(k=>
      [k,percentage(r[k].precision),percentage(r[k].recall),percentage(r[k].f1),`${r[k].tp} / ${r[k].fp} / ${r[k].fn}`])),
    r.pair_count?el('p',{},`Pair coverage: ${percentage(r.pair_coverage)} · False merges: ${r.false_merges}`):null,
    el('p',{class:'caption'},r.limitations)));
  return el('div',{class:'stack'},comparisonPanel(results.items),controls,
    panel('Run history',resultNodes.length?resultNodes:empty('No results yet','Run an evaluation to compare results.'),null,'history'));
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
  return dataTable(['Source','Contents','Use'],[
    ['Field demo','8 synthetic reports','Map and assistant demo'],
    ['Built-in diagnostic','8 synthetic reports','Lexicon checks only'],
    ['Context challenge','24 synthetic cases','Compare models, not real-world accuracy'],
    ['USGS sample','3 adapted event summaries','Original IDs and links in metadata'],
    [el('a',{href:'https://huggingface.co/datasets/nlp-thedeep/humset',target:'_blank',rel:'noreferrer'},'HumSet'),
      'Humanitarian excerpts','Sector labels are not incident IDs'],
    ['User uploads','CSV or JSONL','Verify permissions and event dates before use']
  ]);
}
const renderers={
  overview,assistant,ingest,documents,incidents,review,evaluation,providers,datasets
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
  const groups={overview:'Workspace',ingest:'Reports',evaluation:'Analysis'};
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
