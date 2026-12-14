'use strict';

function fieldDemoButton() {
  const load = button('Load field demo', async () => {
    const result = await action(load, () => api('/api/field-demo', {}),
      r => r.inserted?`${r.inserted} synthetic reports added.`:'Demo already loaded.');
    if (result) await render();
  }, true,'flask-2');
  load.title = 'Add eight synthetic reports with illustrative coordinates to this workspace';
  return load;
}

function fieldMap({points, mapped}) {
  const image = svgEl('svg', {viewBox:'0 0 360 180',class:'atlas', 'aria-label':'Report coordinates',role:'img'});
  image.append(svgEl('image',{href:'/static/land.svg',width:360,height:180}));
  const groups = new Map();
  for (const p of points) {
    const key = `${p.lat},${p.lon}`;
    if (!groups.has(key)) groups.set(key,[]);
    groups.get(key).push(p);
  }
  const report = el('div',{class:'map-report','aria-live':'polite'});
  const picker = select([...groups].map(([key,rows]) => [key,`${rows[0].country || key} · ${rows[0].source_id}${rows.length>1?' +'+(rows.length-1):''}`]),'');
  picker.setAttribute('aria-label','Mapped reports');
  const markers = new Map();
  let zoom = 1;
  function position() {
    const p = groups.get(picker.value)?.[0];
    // Leave room for the full marker at the poles and the antimeridian.
    const pad = 8 / zoom;
    const w = 360 / zoom + 2*pad, h = 180 / zoom + 2*pad;
    const x = Math.min(360+pad-w,Math.max(-pad,180+(p?.lon || 0)-w/2));
    const y = Math.min(180+pad-h,Math.max(-pad,90-(p?.lat || 0)-h/2));
    image.setAttribute('viewBox',`${x} ${y} ${w} ${h}`);
    for (const [key,marker] of markers) {
      const r = groups.get(key)[0];
      marker.setAttribute('transform',`translate(${180+r.lon} ${90-r.lat}) scale(${1/zoom})`);
      marker.classList.toggle('selected',key===picker.value);
    }
    plus.disabled=zoom===8;
    minus.disabled=zoom===1;
  }
  function choose(key) {
    picker.value=key;
    const rows=groups.get(key);
    report.replaceChildren(...rows.map(row=>el('div',{class:'pin-row'},
      el('div',{},el('small',{},`${row.source_id} · ${row.event_time?.slice(0,10) || 'Date unknown'}${row.synthetic?' · Synthetic':''}`),
        el('p',{},row.preview)),button('Open source',()=>showDocument(row.id),true,'arrow-up-right'))));
    position();
  }
  for (const [key,rows] of groups) {
    const marker = svgEl('g',{class:'pin'});
    marker.append(svgEl('title',{},rows[0].country||key),svgEl('circle',{r:7}),svgEl('circle',{r:3.3}));
    marker.addEventListener('click',()=>choose(key));
    image.append(marker);
    markers.set(key,marker);
  }
  const plus=button(icon('plus'),()=>{zoom*=2;position();},true);
  const minus=button(icon('minus'),()=>{zoom/=2;position();},true);
  plus.setAttribute('aria-label','Zoom in on selected location');
  minus.setAttribute('aria-label','Zoom out');
  picker.addEventListener('change',()=>choose(picker.value));
  if(points.length) choose(groups.keys().next().value);
  else report.append(el('p',{},'Import coordinates or load the field demo.'));
  return panel('Report map',el('div',{class:'map-body'},
    el('div',{class:'map-canvas'},image,points.length?el('div',{class:'map-zoom'},plus,minus):null),
    report,mapped>points.length?el('small',{},`Showing ${points.length} of ${mapped} mapped reports`):null),
    points.length?picker:'No mapped reports','world');
}

const conversation={turns:[],context:[],busy:false,engine:null,language:'auto',generate:false,draft:''};

async function assistant() {
  const overview=await api('/api/overview');
  const local=state.providers.find(p=>p.id==='minilm');
  const ready=local?.status==='ready';
  const engine=select([['minilm','MiniLM · semantic'],['lexical','Keyword search']],
    ready?(conversation.engine || 'minilm'):'lexical');
  engine.options[0].disabled=!ready;
  engine.onchange=()=>{conversation.engine=engine.value;};
  const language=select([['auto','Match question'],['es','Español'],['en','English']],conversation.language);
  language.onchange=()=>{conversation.language=language.value;};
  const generate=el('input',{type:'checkbox'});
  generate.checked=conversation.generate;
  generate.disabled=!local?.generator;
  generate.onchange=()=>{conversation.generate=generate.checked;};
  const history=el('div',{class:'transcript',role:'log','aria-label':'Conversation'});
  const input=el('textarea',{maxlength:500,rows:2,required:'','aria-label':'Question',
    placeholder:'Ask about a report…'});
  input.value=conversation.draft;
  input.oninput=()=>{conversation.draft=input.value; send.disabled=conversation.busy || !input.value.trim();};
  const send=el('button',{type:'submit','aria-label':'Send',title:'Send'},icon('arrow-up'));
  const reset=button('New conversation',()=>{
    conversation.context=[];conversation.turns=[];conversation.draft='';input.value='';paint();input.focus();
  },true,'message-plus');
  const prompts=['¿Qué pasó en Puno?', '¿Dónde se necesita agua?', 'What happened in Quito?'];
  const suggest=q=>button(q,()=>{input.value=q;input.oninput();input.focus();},true,'arrow-up-right');
  const follow=el('div',{class:'prompts'},['¿Y cuántas familias?', '¿Qué necesitan?'].map(suggest));
  function showLatest() {
    const latest=history.lastElementChild;
    if(!latest || !history.isConnected)return;
    // Show the full turn if it fits, otherwise start at the beginning of the answer.
    history.scrollTop=history.scrollHeight;
    const offset=latest.getBoundingClientRect().top-history.getBoundingClientRect().top;
    if(offset<0)history.scrollTop+=offset-12;
  }
  function paint() {
    history.replaceChildren();
    if(!conversation.turns.length) history.append(el('div',{class:'start-chat'},
      el('img',{src:'/static/ncrisis.svg',width:52,height:52,alt:''}),
      el('h2',{},overview.counts.mentions?'Ask NCrisis':'Add reports to start'),
      overview.counts.mentions?el('div',{class:'prompts'},prompts.map(suggest)):
        el('div',{class:'prompts'},fieldDemoButton(),button('Manage reports',()=>location.hash='ingest',true,'files'))));
    for(const {question,result,error} of conversation.turns) {
      history.append(el('div',{class:'question'},question));
      if(error) history.append(el('div',{class:'error-state'},error,suggest(question)));
      else if(!result) history.append(el('p',{class:'loading'},'Checking sources…'));
      else {
        const citations=result.sources.map((s,i)=>el('button',{type:'button',class:'citation secondary',
          title:s.quote,onclick:()=>showDocument(s.document_id)},
          icon('file-text'),el('strong',{},`[${i+1}] ${s.source_id}`),
          el('small',{},`${s.language.toUpperCase()}${s.synthetic?' · Synthetic':''}`),icon('arrow-up-right')));
        history.append(el('article',{class:'reply'},el('div',{class:'reply-title'},
          el('img',{src:'/static/ncrisis.svg',alt:'',height:23,width:23}),el('strong',{},'NCrisis'),
          result.status!=='supported'?badge(result.status):null),
          el('p',{},result.answer),
          result.draft?el('div',{class:'translation'},el('small',{},'Qwen draft · Source [1]'),el('p',{},result.draft)):null,
          result.draft_notice?el('small',{},result.draft_notice):null,
          el('div',{class:'citations'},citations),
          el('details',{},el('summary',{},'Search details'),
            el('small',{},`${result.engine} · ${result.searched} ${result.truncated?'most recent ':''}mentions · 6 results max`),
            result.sources.map((s,i)=>el('p',{class:'caption'},`[${i+1}] ${s.source_namespace}${s.cosine!==null?' · Cosine '+s.cosine:''}: ${s.quote}`)))));
      }
    }
    reset.hidden=!conversation.turns.length;
    reset.disabled=conversation.busy;
    input.disabled=conversation.busy;
    send.disabled=conversation.busy || !input.value.trim();
    follow.hidden=conversation.busy||!conversation.context.length;
    showLatest();
  }
  async function submit(event) {
    event.preventDefault();
    const question=input.value.trim();
    if(!question||conversation.busy)return;
    const turn={question};
    conversation.turns.push(turn);
    if(conversation.turns.length>30)conversation.turns.shift();
    conversation.busy=true;
    conversation.draft='';input.value='';paint();
    try {
      const spanish=/[¿áéíóúñ]|\b(que|donde|cuantas|cuando|familias|ayuda|en|del|necesitan|agua)\b/i.test(question);
      turn.result=await api('/api/ask',{question,engine:engine.value,context:conversation.context,
        language:language.value==='auto'?(spanish?'es':'en'):language.value,generate:generate.checked});
      conversation.context=turn.result.sources.map(s=>s.mention_id);
    }catch(e){turn.error=e.message;}
    finally {
      conversation.busy=false;
      if(history.isConnected){paint();input.focus({preventScroll:true});}
      else if(state.view==='assistant')await render();
    }
  }
  input.addEventListener('keydown',e=>{
    if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();submit(e);}
  });
  const form=el('form',{class:'composer',onsubmit:submit},input,send);
  paint();
  requestAnimationFrame(showLatest);
  const settings=el('details',{class:'chat-settings'},
    el('summary',{},icon('adjustments-horizontal'),'Settings',icon('chevron-down')),
    el('div',{class:'settings'},
      label('Retrieval',engine,ready?null:'MiniLM not installed.'),
      label('Answer language',language),
      el('div',{},el('label',{class:'check'},generate,'Draft answer with Qwen'),
        el('small',{},local?.generator?'Uses the first source only.':'Qwen not installed.'))));
  return el('section',{class:'chat-box panel'},
    el('div',{class:'chat-tools'},settings,reset),
    history,follow,form);
}

function comparisonPanel(items) {
  const ready=state.providers.some(p=>p.id==='minilm'&&p.status==='ready');
  const run=button('Compare models',async()=>{
    const result=await action(run,async()=>{
      const gold=await api('/api/challenge');
      for(const provider of ['baseline','minilm']) await api('/api/evaluation',{gold,provider});
      return true;
    },'Comparison submitted. Both models use the same 24 synthetic reports.');
    if(result)startPolling();
  },false,'git-compare');
  run.disabled=!ready;
  const pairs=items.filter(a=>a.provider==='minilm'&&a.records_hash)
    .map(a=>[items.find(b=>b.provider==='baseline'&&b.records_hash===a.records_hash),a]).filter(([b])=>b);
  const pair=pairs[0];
  return el('section',{class:'panel comparison'},el('div',{class:'panel-heading'},
    el('h2',{},icon('chart-histogram'),'Model comparison'),run),
    el('p',{class:'hint'},'Compare models on 24 synthetic cases from Peru. Results apply only to the sample.'),
    !ready?el('p',{class:'hint'},'Prepare local MiniLM weights before running the comparison.'):null,
    pair?el('div',{},el('h3',{},`${pair[1].name} · ${pair[1].records} records`),
      dataTable(['Model','Precision','Recall','Relevance F1','Exact span F1'],pair.map(r=>[
        r.provider==='minilm'?'Hybrid MiniLM':'Lexicon',percentage(r.relevance.precision),percentage(r.relevance.recall),
        percentage(r.relevance.f1),percentage(r.spans.f1)]))):null);
}
