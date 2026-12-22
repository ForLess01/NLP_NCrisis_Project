'use strict';

function fieldMap({points, mapped}) {
  const {t} = window.i18n;
  const image = svgEl('svg', {viewBox:'0 0 360 180',class:'atlas', 'aria-label':t('map.aria'),role:'img'});
  image.append(svgEl('image',{href:'/static/land.svg',width:360,height:180}));
  const groups = new Map();
  for (const p of points) {
    const key = `${p.lat},${p.lon}`;
    if (!groups.has(key)) groups.set(key,[]);
    groups.get(key).push(p);
  }
  const report = el('div',{class:'map-report','aria-live':'polite'});
  const picker = select([...groups].map(([key,rows]) => [key,`${rows[0].country || key} · ${rows[0].source_id}${rows.length>1?' +'+(rows.length-1):''}`]),'');
  picker.setAttribute('aria-label',t('map.pickerAria'));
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
      const isSelected = key===picker.value;
      marker.classList.toggle('selected',isSelected);
      if (isSelected) image.append(marker);
    }
    plus.disabled=zoom===8;
    minus.disabled=zoom===1;
  }
  function choose(key) {
    picker.value=key;
    const rows=groups.get(key);
    report.replaceChildren(...rows.map(row=>el('div',{class:'pin-row'},
      el('div',{},el('small',{},`${row.source_id} · ${row.event_time?.slice(0,10) || t('map.dateUnknown')}${row.synthetic?' · '+t('map.synthetic'):''}`),
        el('p',{},row.preview)),button(t('map.openSource'),()=>showDocument(row.id),true,'arrow-up-right'))));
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
  plus.setAttribute('aria-label',t('map.zoomInAria'));
  minus.setAttribute('aria-label',t('map.zoomOutAria'));
  picker.addEventListener('change',()=>choose(picker.value));
  if(points.length) choose(groups.keys().next().value);
  else report.append(el('p',{},t('map.empty')));
  return panel(t('map.title'),el('div',{class:'map-body'},
    el('div',{class:'map-canvas'},image,points.length?el('div',{class:'map-zoom'},plus,minus):null),
    report,mapped>points.length?el('small',{},t('map.showing',{shown:points.length,total:mapped})):null),
    points.length?picker:t('map.noneMeta'),'world');
}

const conversation={turns:[],context:[],busy:false,engine:null,language:'auto',generate:false,draft:''};

// Suggestions come only from stored data: top event types and countries of mapped reports.
function dataPrompts({event_types:kinds=[],points=[]}) {
  const {t,tEvent} = window.i18n;
  const countries=new Map();
  for(const p of points)if(p.country)countries.set(p.country,(countries.get(p.country)||0)+1);
  const top=[...countries].sort((a,b)=>b[1]-a[1]).slice(0,2).map(([c])=>t('assistant.prompt.country',{country:c}));
  return [...kinds.slice(0,2).map(k=>t('assistant.prompt.event',{event:tEvent(k.event_type)})),...top];
}

async function assistant() {
  const {t} = window.i18n;
  const overview=await api('/api/overview');
  const local=state.providers.find(p=>p.id==='minilm');
  const ready=local?.status==='ready';
  const engine=select([['minilm',t('assistant.minilmOpt')],['lexical',t('assistant.lexicalOpt')]],
    ready?(conversation.engine || 'minilm'):'lexical');
  engine.options[0].disabled=!ready;
  engine.onchange=()=>{conversation.engine=engine.value;};
  const language=select([['auto',t('assistant.matchQuestion')],['es','Español'],['en','English']],conversation.language);
  language.onchange=()=>{conversation.language=language.value;};
  const generate=el('input',{type:'checkbox'});
  generate.checked=conversation.generate;
  generate.disabled=!local?.generator;
  generate.onchange=()=>{conversation.generate=generate.checked;};
  const history=el('div',{class:'transcript',role:'log','aria-label':t('assistant.conversationAria')});
  const input=el('textarea',{maxlength:500,rows:2,required:'','aria-label':t('assistant.questionAria'),
    placeholder:t('assistant.questionPlaceholder')});
  input.value=conversation.draft;
  input.oninput=()=>{conversation.draft=input.value; send.disabled=conversation.busy || !input.value.trim();};
  const send=el('button',{type:'submit','aria-label':t('assistant.sendAria'),title:t('assistant.sendAria')},icon('arrow-up'));
  const reset=button(t('assistant.newConv'),()=>{
    conversation.context=[];conversation.turns=[];conversation.draft='';input.value='';paint();input.focus();
  },true,'message-plus');
  const suggest=q=>button(q,()=>{input.value=q;input.oninput();input.focus();},true,'arrow-up-right');
  const prompts=dataPrompts(overview);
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
      el('h2',{},overview.counts.mentions?t('assistant.startReady'):overview.counts.documents?t('assistant.startNeedsAnalysis'):t('assistant.startEmpty')),
      el('p',{class:'start-hint'},t('assistant.startHint')),
      overview.counts.mentions?(prompts.length?el('div',{class:'prompts'},prompts.map(suggest)):null):
        overview.counts.documents?el('div',{class:'prompts'},button(t('assistant.analyzeCta'),()=>location.hash='ingest',false,'player-play')):startLinks()));
    for(const {question,result,error} of conversation.turns) {
      history.append(el('div',{class:'question'},question));
      if(error) history.append(el('div',{class:'error-state'},error,suggest(question)));
      else if(!result) history.append(el('p',{class:'loading'},t('assistant.checking')));
      else {
        const citations=result.sources.map((s,i)=>el('button',{type:'button',class:'citation secondary',
          title:s.quote,onclick:()=>showDocument(s.document_id)},
          icon('file-text'),el('strong',{},`[${i+1}] ${s.source_id}`),
          el('small',{},`${s.language.toUpperCase()}${s.synthetic?' · '+t('map.synthetic'):''}`),icon('arrow-up-right')));
        history.append(el('article',{class:'reply'},el('div',{class:'reply-title'},
          el('img',{src:'/static/ncrisis.svg',alt:'',height:23,width:23}),el('strong',{},'NCrisis'),
          result.status!=='supported'?badge(result.status):null),
          el('p',{},result.answer),
          result.draft?el('div',{class:'translation'},el('small',{},t('assistant.qwenLabel')),el('p',{},result.draft)):null,
          result.draft_notice?el('small',{},result.draft_notice):null,
          el('div',{class:'citations'},citations),
          el('details',{},el('summary',{},t('assistant.searchDetails')),
            el('small',{},t('assistant.searchMeta',{engine:result.engine,searched:result.searched,truncated:result.truncated?t('assistant.mostRecent'):''})),
            result.sources.map((s,i)=>el('p',{class:'caption'},`[${i+1}] ${s.source_namespace}${s.cosine!==null?t('assistant.cosine',{value:s.cosine}):''}: ${s.quote}`)))));
      }
    }
    reset.hidden=!conversation.turns.length;
    reset.disabled=conversation.busy;
    input.disabled=conversation.busy;
    send.disabled=conversation.busy || !input.value.trim();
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
      const spanish=/[¿áéíóúñ]|\b(que|donde|cuantas|cuando|familias|ayuda|en|del|necesitan|agua|paso|terremoto|inundacion|tormenta)\b/i.test(question);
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
    el('summary',{},icon('adjustments-horizontal'),t('assistant.settings'),icon('chevron-down')),
    el('div',{class:'settings'},
      label(t('assistant.retrieval'),engine,ready?null:t('assistant.minilmMissing')),
      label(t('assistant.answerLang'),language),
      el('div',{},el('label',{class:'check'},generate,t('assistant.draftQwen')),
        el('small',{},local?.generator?t('assistant.qwenReadyHint'):t('assistant.qwenMissingHint')))));
  return el('section',{class:'chat-box panel'},
    el('div',{class:'chat-tools'},settings,reset),
    history,form);
}
