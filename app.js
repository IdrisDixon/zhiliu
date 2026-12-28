'use strict';
const $ = s => document.querySelector(s);
const $$ = s => [...document.querySelectorAll(s)];
const esc = v => String(v ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const glyphs = {
  search:'<circle cx="10.5" cy="10.5" r="6.8"/><path d="m16 16 5 5"/>',
  rss:'<path d="M4 4a16 16 0 0 1 16 16M4 11a9 9 0 0 1 9 9"/><circle cx="5" cy="19" r="1.4" fill="currentColor"/>',
  moon:'<path d="M20.6 14.1A9 9 0 0 1 9.9 3.4 8.8 8.8 0 1 0 20.6 14.1Z"/>',
  sun:'<circle cx="12" cy="12" r="4"/><path d="M3 12H1m21 0h-2M12 1v2m0 18v2M4 4l2 2m12 12 2 2M4 20l2-2M18 6l2-2"/>',
  mark:'<path d="M6.5 3h11A1.5 1.5 0 0 1 19 4.5V21l-7-4.7L5 21V4.5A1.5 1.5 0 0 1 6.5 3Z"/>',
  left:'<path d="m15 5-7 7 7 7"/>',right:'<path d="m9 5 7 7-7 7"/>',up:'<path d="m5 15 7-7 7 7"/>',
  arrow:'<path d="M4 12h16m-6-6 6 6-6 6"/>', external:'<path d="M6 18 18 6M7 6h11v11"/>',
  close:'<path d="M5 5l14 14M5 19 19 5"/>',
  refresh:'<path d="M20.5 11a8.5 8.5 0 0 0-15-4L3 10m0-6v6h6m-5.5 3a8.5 8.5 0 0 0 15 4l2.5-3m0 6v-6h-6"/>',
  focus:'<path d="M3 9V5a2 2 0 0 1 2-2h4m6 0h4a2 2 0 0 1 2 2v4m0 6v4a2 2 0 0 1-2 2h-4m-6 0H5a2 2 0 0 1-2-2v-4"/><circle cx="12" cy="12" r="4"/>',
  flash:'<path d="M14 2 4 14h7l-1 8 10-12h-7Z"/>',
  download:'<path d="M12 3v12m-5-5 5 5 5-5M4 15v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4"/>',
  calendar:'<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M7 3v4m10-4v4"/>',
  copy:'<rect x="8" y="8" width="12" height="13" rx="2"/><path d="M15 8V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h3"/>',
  sort:'<path d="M3 6h18M3 12h12M3 18h7"/>',
  news:'<path d="M6 18V4h15v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8h3m4 0h7m-7 4h7m-7 4h4"/>'
};
const icon = k => `<svg viewBox="0 0 24 24" width="20" height="20" fill="none" aria-hidden="true" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round">${glyphs[k]}</svg>`;
const main=$('#main'), modal=$('#modal'), query=$('#query');
let state, brief, dateChoice='', section='全部', visible=15, slide=0, byDate=false, filter='', feedKey='', cache=new Map(), timer, loadID=0, requested=false;
const page=()=>['#world','#saved','#brief'].includes(location.hash)?location.hash.slice(1):'home';
function clock(ts){return new Date((ts+28800)*1000).toISOString().slice(11,16)}
function ymd(ts){return new Date((ts+28800)*1000).toISOString().slice(0,10)}
function dateCN(date,year=true){
  const [y,m,d]=date.split('-');
  return (year?y+'年':'')+(+m)+'月'+(+d)+'日　星期'+'日一二三四五六'[new Date(date).getUTCDay()];
}
function ago(ts){
  const delta=Math.max(0, (Date.now()/1000)-ts);
  if(delta<60)return '刚刚';
  if(delta<3600)return Math.floor(delta/60)+' 分钟前';
  if(delta<86400)return Math.floor(delta/3600)+' 小时前';
  return ymd(ts).slice(5).replace('-','/')+' '+clock(ts)
}
function notify(msg){
  let n=$('#toast'); if(modal.open)modal.append(n);else document.body.append(n);
  n.textContent=msg;n.hidden=false;clearTimeout(timer);timer=setTimeout(()=>n.hidden=true,2400)
}
function theme(dark){
  document.documentElement.dataset.theme=dark?'dark':'light';
  $('#theme').innerHTML=icon(dark?'sun':'moon');
  $('#theme').ariaLabel=$('#theme').title=dark?'切换日间模式':'切换夜间模式';
  $('meta[name="theme-color"]').content=dark?'#10131a':'#ffffff'
}
async function api(path,post){
  if(window.newsSnapshot)return window.newsSnapshot(path,post);
  const r=await fetch('/api/'+path,post?{method:'POST',headers:{'Content-Type':'application/json','X-Zhiliu':'1'},body:JSON.stringify(post)}:{});
  const payload=await r.json();
  if(!r.ok)throw Error(payload.error);
  return payload
}
const srcName=key=>state.sources[key]?.name||key;
const isSaved=a=>[a,...(a.more||[])].some(t=>state.saved.includes(t.id));
function mark(a){
  let on=isSaved(a),label=on?'取消收藏':'收藏';
  return `<button class="square bookmark ${on?'marked':''}" data-save="${a.id}" title="${label}" aria-pressed="${on}" aria-label="${label}">${icon('mark')}</button>`
}
function image(a,hero=false){
  if(!a.image)return '';
  return `<img class="photograph" src="${esc(a.image)}" alt="" referrerpolicy="no-referrer" ${hero?'fetchpriority="high"':'loading="lazy"'}>`
}
function meta(a){
  const n = new Set([a,...(a.more||[])].map(x=>x.source)).size;
  return `<div class="meta"><span class="publisher">${viaName(a)}</span><span>${esc(a.section)}</span><time>${ago(a.ts)}</time>${n>1?`<span class="related">${n} 家报道</span>`:''}</div>`
}
function row(a){
  return `<article class="row ${a.image?'haspic':''}">
    ${a.image?`<div class="thumb">${image(a)}</div>`:''}
    <div class="copy">${meta(a)}
    <h2><button class="stretch" data-article="${a.id}">${esc(a.title)}</button></h2>
    ${a.summary?`<p>${esc(a.summary)}</p>`:''}</div>${mark(a)}</article>`
}
function focusNews(items){
  const pool=items.filter(a=>a.image&&a.summary&&a.title.length<42&&a.source!=='bbc');
  const newest=pool[0]?.ts||0;
  const lead=pool.find(a=>newest-a.ts<36000&&a.url.includes('photo.cctv.com')&&a.title.length<=28);
  const picked=lead?[lead]:[];
  for(const it of pool){
    if(picked.length===5)break;
    if(!picked.some(x=>x.section===it.section||x.image===it.image))picked.push(it);
  }
  return picked.length?picked:items.slice(0,5)
}
function renderHero(){
  const list=focusNews(homeItems());
  if(!list.length||!$('.hero'))return;
  slide=(slide+list.length)%list.length;
  const a=list[slide];
  $('.hero').innerHTML=`${image(a,true)}<div class="shade"></div>
    <div class="focusTag">${icon('focus')}${ymd(a.ts)===state.today?'今日焦点':'近期焦点'}</div>${mark(a)}
    <div class="heroCopy">
      <div class="heroMeta">${viaName(a)}<i></i>${ago(a.ts)}</div>
      <h1><button class="stretch" data-article="${a.id}">${esc(a.title)}</button></h1>
    </div>
    ${list.length>1?`<div class="heroFoot">
    <div class="pages">${list.map((x,i)=>`<button data-page="${i}" aria-label="查看第${i+1}条焦点" aria-pressed="${i===slide}"></button>`).join('')}</div>
    <div class="step"><button data-dir="-1" aria-label="上一条">${icon('left')}</button><button data-dir="1" aria-label="下一条">${icon('right')}</button></div></div>`:''}`
}
function briefPreview(){
  let list=brief.items.slice(0,3);
  return `<aside class="preview">
  <div><h2>${brief.date===state.today?'今日简报':'每日简报'}</h2>
  <div class="calendar">${dateCN(brief.date)}</div></div>
  <ol>${list.map((a,i)=>`<li><button data-article="${a.id}"><b>0${i+1}</b><span>${esc(a.title)}</span></button></li>`).join('')}</ol>
  <a href="#brief">查看完整简报 ${icon('arrow')}</a></aside>`
}
const activeItems=()=>state.items.filter(a=>state.sources[a.source]?.enabled);
function homeItems(){
  const active=activeItems(), domestic=active.filter(a=>!state.sources[a.source].globalOnly);
  return domestic.length?domestic:active
}
function refreshButton(){
  return `<button class="refresh ${state.busy?'rotating':''}" data-act="refresh" title="刷新全部新闻" aria-label="刷新全部新闻" ${state.busy?'disabled':''}>${icon('refresh')}<span>${state.busy?'更新中':state.updated?clock(state.updated)+' 更新':'获取新闻'}</span></button>`
}
function timeline(items){
  const recent=items.filter(a=>a.ts>state.now-86400);
  const rows=(recent.length?recent:items).filter(a=>!feedKey||a.source===feedKey).slice(0,9);
  return `<aside class="wire"><div class="wirehead"><h2>${icon('flash')}${recent.length?'24小时快讯':'最近快讯'}</h2>${refreshButton()}</div>
    <ol>${rows.map(a=>`<li><time>${ymd(a.ts)===state.today?'':ymd(a.ts).slice(5)+' '}${clock(a.ts)}</time>
    <button data-article="${a.id}">${esc(a.title)}</button></li>`).join('')}</ol></aside>`
}
function dateSelect(){
  return `<label class="datepick">${icon('calendar')}<select aria-label="简报日期" id="date">${state.dates.map(d=>`<option value="${d}" ${d===brief.date?'selected':''}>${dateCN(d)}</option>`).join('')}</select></label>`
}
function daily(){
  const entries=brief.items.map((a,i)=>`<article class="entry"><span class="num">${String(i+1).padStart(2,'0')}</span><div>${meta(a)}
    <h2><button class="stretch" data-article="${a.id}">${esc(a.title)}</button></h2>
    <p>${esc(a.summary)}</p></div>${mark(a)}</article>`).join('');
  return `<section class="reading">
    <div class="readerHead"><div><h1>每日简报</h1><p>从 ${brief.sources} 家媒体的 ${brief.raw} 篇报道中选出 ${brief.items.length} 条</p></div>
    <div class="actions">${dateSelect()}<button class="square" title="导出 Markdown" aria-label="导出 Markdown" data-act="download">${icon('download')}</button></div></div>
    ${entries||empty('这天没有可用的新闻')}</section>`
}
function empty(text,action=''){
  return `<div class="empty">${icon('news')}<p>${text}</p>${action}</div>`
}
function sorted(items){
  if(byDate||feedKey)return items;
  // Interleave publishers and subjects within recent time bands.
  const queue=[...items],out=[];
  while(queue.length&&out.length<150){
    const last=out[out.length-1];
    let at=queue.findIndex((a,i)=>i<40&&a.ts>queue[0].ts-5400&&(section!=='全部'||a.section!==last?.section)&&a.source!==last?.source&&a.summary&&a.image&&a.title.length<=43);
    out.push(queue.splice(at<0?0:at,1)[0])
  }
  return out.concat(queue)
}
function listHTML(items){
  return items.slice(0,visible).map(row).join('')+(items.length>visible?'<button class="more" data-act="more">加载更多</button>':'')
}
function feed(items){
  const topics=['全部','国内','国际','科技','财经','商业','社会','文化','体育'];
  let shown=items.filter(a=>(section==='全部'||a.section===section)&&(!feedKey||a.source===feedKey));
  const tags=topics.filter(x=>x==='全部'||items.some(a=>a.section===x)||section===x);
  return `<section class="feed">
    <div class="feedhead"><div class="topics">${tags.map(t=>`<button data-section="${t}" aria-pressed="${section===t}">${t}</button>`).join('')}</div>
    <button class="sort" data-act="sort" aria-pressed="${byDate}" aria-label="${byDate?'切换综合排序':'切换时间排序'}">${icon('sort')}${byDate?'最新':'综合'}</button></div>
    ${feedKey?`<button class="tag" data-act="clearFeed">${esc(srcName(feedKey))} ${icon('close')}</button>`:''}
    ${shown.length?listHTML(sorted(shown)):empty('没有匹配的报道','<button data-act="clearFeed">查看全部</button>')}
    </section>`
}
function search(){
  let tokens=filter.toLowerCase().split(/\s+/);
  let items=activeItems().filter(a=>[a,...a.more].some(b=>tokens.every(t=>[b.title,b.summary,b.original,b.originalText,srcName(b.source),b.section].join(' ').toLowerCase().includes(t))));
  return `<section class="reading"><div class="readerHead"><div><h1>搜索结果</h1><p>最近 7 天，${items.length} 条</p></div><button class="btn" data-act="clearSearch">退出搜索</button></div>
  ${listHTML(items)||empty('没有找到匹配的新闻，试试其他关键词')}</section>`
}
function savedPage(){
  const entries=state.items.filter(isSaved).sort((a,b)=>rank(a)-rank(b));
  function rank(a){return Math.min(...[a,...a.more].map(x=>state.saved.indexOf(x.id)).filter(i=>i>=0))}
  return `<section class="reading"><div class="readerHead"><h1>我的收藏</h1><span>${entries.length} 条</span></div>${listHTML(entries)||empty('点击新闻旁的书签，保存感兴趣的报道。','<a href="#home">浏览首页</a>')}</section>`
}
function paint(){
  if(!state||!brief)return;
  const entries=page()==='world'?[...brief.items,...state.items]:[...state.items,...brief.items];
  cache=new Map(entries.map(a=>[a.id,a]));
  $$('nav a').forEach(a=>a.toggleAttribute('aria-current',(!filter||page()==='world')&&a.hash==='#'+page()));
  let out='';
  const items=page()==='home'?homeItems():activeItems();
  document.title=page()==='world'?'全球新闻 - 知流':'知流';
  query.placeholder=page()==='world'?'搜索全球新闻':'搜索新闻';
  const problems=Object.values(state.sources).filter(x=>x.enabled&&x.problems.length);
  if(problems.length)out+=`<button class="issue" data-act="sources">${problems.length} 家媒体未完整更新，已保留上次内容。查看详情</button>`;
  if(page()==='world')out+=worldPage(items);
  else if(filter)out+=search();
  else if(page()==='saved')out+=savedPage();
  else if(!items.length&&brief.items.length)out+=daily();
  else if(!items.length&&!brief.items.length)out+=empty(state.busy?'正在获取第一批新闻…':'没有可用的近期新闻',refreshButton()+'<button data-act="sources">管理订阅源</button>');
  else if(page()==='brief')out+=daily();
  else out+=`<div class="grid lead"><section class="hero" aria-label="今日焦点"></section>${briefPreview()}</div>
    <div class="grid body">${feed(items)}${timeline(items)}</div>`;
  const before=$('.topics')?.scrollLeft;
  main.innerHTML=out;
  renderHero();
  if($('.topics'))$('.topics').scrollLeft=before||0;
  if(window.newsSnapshot){
    document.querySelectorAll('.refresh').forEach(b=>b.title=b.ariaLabel='重新读取已发布的新闻')
  }
  updateProgress()
}
function updateProgress(){
  $$('.refresh').forEach(b=>{
    b.disabled=state.busy;b.classList.toggle('rotating',state.busy);
    b.querySelector('span').textContent=state.busy?(state.total?`更新 ${state.done}/${state.total}`:'更新中'):state.updated?clock(state.updated)+' 更新':'获取新闻'
  })
}
let checkTimer;
async function watch(){
  clearTimeout(checkTimer);
  if(!state)return;
  try{
    const st=await api('status');
    if(!st.busy&&(state.busy||st.updated!==state.updated||st.today!==state.today)){
      await load();
      if(requested){
        requested=false;
        const errors=Object.values(state.sources).filter(s=>s.enabled&&s.problems.length);
        notify(errors.length?'部分栏目未更新，请检查订阅源':'已更新')
      }
      return
    }
    if(st.busy&&state.done<st.done&&!state.items.length){await load();return}
    Object.assign(state,st);updateProgress()
  }catch{if(requested)notify('连接中断，请检查本地服务')}
  checkTimer=setTimeout(watch,state.busy?850:(window.newsSnapshot?600000:30000))
}
async function load(){
  const ticket=++loadID;
  try{
    const st=await api('news');
    const date=(page()==='brief'&&st.dates.includes(dateChoice)&&dateChoice)||st.dates[0]||st.today;
    const ed=await api('brief?date='+encodeURIComponent(date));
    if(ticket!==loadID)return;
    state=st;brief=ed;
    if(!state.sources[feedKey]?.enabled)feedKey='';
    paint();
    clearTimeout(checkTimer);checkTimer=setTimeout(watch,state.busy?850:(window.newsSnapshot?600000:30000))
  }catch{
    if(state)notify('无法更新，本页内容已保留');
    else main.innerHTML=empty('无法连接本地服务，请重新启动知流。','<button data-act="retry">重试</button>')
  }
}
function openDialog(body,kind,title){
  if($('#toast'))document.body.append($('#toast'));
  modal.className=kind;modal.setAttribute('aria-label',title);
  modal.innerHTML=`<button class="square close" aria-label="关闭" data-act="close">${icon('close')}</button>${body}`;
  if(!modal.open)modal.showModal();
  modal.scrollTop=0
}
function detail(id){
  const a=cache.get(id);if(!a)return;
  openDialog(`<div class="detail">
    ${meta(a)}<h2>${esc(a.title)}</h2>
    <time>${ymd(a.ts)}　${clock(a.ts)}</time>
    ${a.image?`<div class="wide">${image(a)}</div>`:''}
    <p>${esc(a.summary||'该来源仅提供标题，请打开原文阅读。')}</p>
    ${a.original?`<div class="original"><small>${a.headlineOnly?'来源未提供可用导语，以上为标题译文':'机器翻译，以下为原文'}</small>
    ${a.original!==a.title?`<b lang="en">${esc(a.original)}</b>`:''}
    ${a.originalText?`<span lang="en">${esc(a.originalText)}</span>`:''}
    ${a.discussion?`<a href="${esc(a.discussion)}" target="_blank" rel="noopener noreferrer">${esc(a.interaction)} ${icon('external')}</a>`:''}
    </div>`:''}
    <div class="actions"><a class="btn primary" target="_blank" rel="noopener noreferrer" href="${esc(a.url)}">阅读原文 ${icon('external')}</a>${mark(a)}<button class="square" data-copy="${id}" aria-label="复制原文链接" title="复制原文链接">${icon('copy')}</button></div>
    ${a.more.length?`<div class="coverage"><h3>相关报道</h3>${a.more.map(b=>`<a href="${esc(b.url)}" target="_blank" rel="noopener noreferrer"><strong>${esc(srcName(b.source))}</strong>　${esc(b.title)} ${icon('external')}</a>${b.summary?`<p>${esc(b.summary)}</p>`:''}`).join('')}</div>`:''}
  </div>`,'articleModal','新闻详情')
}
function sources(){
  openDialog(`<form id="subs"><h2>订阅源<button type="button" class="addFeed" data-act="newSource">添加 RSS</button></h2>
    <div class="sourceList">${Object.entries(state.sources).filter(([k,a])=>!a.hidden).map(([k,a])=>`<div class="sourceRow">
      <div><a href="${esc(a.url)}" target="_blank" rel="noopener noreferrer">${esc(a.name)} ${icon('external')}</a>
        <small class="${a.problems.length?'warn':''}">${esc(a.problems.join('，')||(a.updated?ago(a.updated)+'更新':'尚未更新'))}</small></div>
      ${a.count&&a.enabled?`<button type="button" data-feed="${esc(k)}" aria-label="只看${esc(a.name)}">只看此源</button>`:''}
      ${a.custom?`<button type="button" class="remove" data-delete="${esc(k)}" aria-label="移除${esc(a.name)}">移除</button>`:''}
      <input type="checkbox" role="switch"  aria-label="订阅${esc(a.name)}" value="${esc(k)}" ${a.enabled?'checked':''}></div>`).join('')}
    </div><div class="actions"><button type="button" class="btn" data-act="selectAll">全部订阅</button><button type="submit" class="btn primary">保存</button></div>
  </form>`,'prefs','管理订阅源')
}
function newSource(){
  openDialog(`<form id="rssForm"><h2>添加订阅源</h2>
    <label>RSS 或 Atom 地址<input name="url" type="url" placeholder="https://example.com/feed.xml" required maxlength="2048"></label>
    <label>媒体名称<input name="name" placeholder="默认显示网站域名" maxlength="35"></label>
    <label>新闻分类<select name="section">${['科技','国内','国际','财经','商业','社会','文化','体育'].map(x=>'<option>'+x+'</option>').join('')}</select></label>
    <div class="actions"><button class="btn" type="button" data-act="sources">返回</button><button class="btn primary" type="submit">添加订阅</button></div>
  </form>`,'prefs','添加订阅源')
}
async function save(id){
  const a=cache.get(id);if(!a)return;
  const on=!isSaved(a);
  const ids=on?[id]:[a,...a.more].map(i=>i.id).filter(k=>state.saved.includes(k));
  for(const key of ids){
    await api('favorite',{id:key,value:on});
    state.saved=state.saved.filter(s=>s!==key);
    if(on)state.saved.unshift(key)
  }
  if(page()==='saved')paint();
  $$('[data-save]').filter(b=>b.dataset.save===id).forEach(b=>b.outerHTML=mark(a));
  notify(on?'已收藏':'已取消收藏')
}
function download(){
  const text=['# '+brief.date+' 每日简报',...brief.items.flatMap(a=>['## '+a.title,a.summary,...[a,...a.more].map(b=>'['+srcName(b.source)+']('+b.url+')')])].join('\n\n');
  const a=document.createElement('a');a.download='知流-'+brief.date+'.md';
  a.href=URL.createObjectURL(new Blob([text],{type:'text/markdown'}));
  a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000)
}
function reset(){
  resetWorld();
  section='全部';visible=15;feedKey='';slide=0;dateChoice='';query.value=filter='';$('#toast').hidden=true;
}
async function route(){
  reset();window.scrollTo(0,0);
  if(modal.open)modal.close();
  if(brief&&brief.date!==state.dates[0])await load();else paint()
}
document.addEventListener('click',async event=>{
  const b=event.target.closest('button,a');if(!b)return;
  const d=b.dataset;
  try{
    if(b.hash&&b.origin===location.origin&&b.hash==='#'+page()){
      event.preventDefault();await route();return
    }
    if(d.delete){
      if(!b.dataset.ready){b.textContent='确认移除';b.dataset.ready=1;return}
      await api('remove',{id:d.delete});dateChoice='';await load();sources();return
    }
    if(d.article)return detail(d.article);
    if(d.save)return await save(d.save);
    if(d.copy){await navigator.clipboard.writeText(cache.get(d.copy).url);notify('链接已复制');return}
    if(d.dir||d.page){
      slide=d.dir?slide+Number(d.dir):Number(d.page);renderHero();
      if(event.detail===0)$(d.dir?'[data-dir="'+d.dir+'"]':'[data-page="'+d.page+'"]')?.focus();
      return
    }
    if(d.section){section=d.section;visible=15;paint();const tab=$('.topics [aria-pressed=true]');if(tab&&tab.offsetLeft+tab.offsetWidth>tab.parentElement.getBoundingClientRect().right+tab.parentElement.scrollLeft)tab.scrollIntoView({inline:'nearest',block:'nearest'});return}
    if(d.feed){
      modal.close();reset();
      if(state.sources[d.feed]?.globalOnly){
        outlet=d.feed;
        if(page()!=='world')history.pushState(null,'','#world');
        await load();window.scrollTo(0,0);return
      }
      feedKey=d.feed;
      if(page()!=='home'){
        history.pushState(null,'','#home');await load()
      }else paint();
      $('.feed')?.scrollIntoView({block:'start'});return
    }
    switch(d.act){
      case 'retry':await load();break;
      case 'close':modal.close();break;
      case 'more':visible+=20;paint();break;
      case 'sort':byDate=!byDate;visible=15;paint();break;
      case 'clearFeed':section='全部';feedKey='';paint();break;
      case 'clearSearch':query.value=filter='';paint();break;
      case 'newSource':newSource();break;
      case 'sources':sources();break;
      case 'selectAll':$$('#subs input').forEach(b=>b.checked=true);break;
      case 'download':download();break;
      case 'refresh':
        b.disabled=true;
        if(window.newsSnapshot){
          await api('refresh',{});await load();notify('已读取最新发布的版本');return
        }
        Object.assign(state,await api('refresh',{}));requested=true;
        updateProgress();await watch();break;
    }
  }catch(e){b.disabled=false;notify(e.message)}
});
modal.addEventListener('submit',async event=>{
  event.preventDefault();
  if(event.target.id==='rssForm'){
    const b=event.target.querySelector('button[type=submit]');
    try{
      b.disabled=true;b.textContent='读取中…';
      const data=Object.fromEntries(new FormData(event.target));
      const result=await api('add',data);await load();
      if(modal.open&&event.target.isConnected)sources();
      notify('已添加，收录 '+result.count+' 篇')
    }catch(e){notify(e.message)}
    finally{b.disabled=false;b.textContent='添加订阅'}
    return
  }
  let enabled=$$('#subs input:checked').map(x=>x.value);
  if(!enabled.length)return notify('请保留至少一个新闻源');
  try{
    const st=await api('sources',{enabled});
    feedKey='';section='全部';slide=0;dateChoice='';await load();modal.close();
    notify(st.busy?'订阅已保存，正在更新':'订阅已保存')
  }catch(e){notify(e.message)}
});
modal.addEventListener('click',e=>{
  const r=modal.getBoundingClientRect();
  if(e.target===modal&&(e.clientX<r.x||e.clientX>r.right||e.clientY<r.y||e.clientY>r.bottom))modal.close()
});
modal.addEventListener('close',()=>{if($('#toast'))document.body.append($('#toast'))});
document.addEventListener('change',e=>{if(e.target.id==='date'){dateChoice=e.target.value;load()}});
query.oninput=()=>{filter=query.value.trim();visible=15;window.scrollTo(0,0);paint()};
document.addEventListener('keydown',e=>{
  if(modal.open)return;
  if(e.key==='/'&&!e.ctrlKey&&!e.metaKey&&document.activeElement!==query){e.preventDefault();query.focus()}
  if(e.key==='Escape'){query.value=filter='';query.blur();paint()}
});
document.addEventListener('error',e=>{
  if(e.target.tagName!=='IMG')return;
  const el=e.target.parentElement;
  if(el.classList.contains('thumb'))el.closest('.row').classList.remove('haspic');
  if(el.classList.contains('hero'))e.target.remove();
  else if(el.classList.contains('wide')||el.classList.contains('thumb'))el.remove()
},true);
let touch;
main.addEventListener('touchstart',e=>{touch=e.target.closest('.hero')?e.touches[0]:null},{passive:true});
main.addEventListener('touchend',e=>{
  if(!touch)return;
  const dx=e.changedTouches[0].clientX-touch.clientX,dy=e.changedTouches[0].clientY-touch.clientY;
  if(Math.abs(dx)>48&&Math.abs(dx)>Math.abs(dy)*1.5){slide+=dx>0?-1:1;renderHero()}
  touch=null
},{passive:true});
$('#theme').onclick=()=>{let next=document.documentElement.dataset.theme!=='dark';theme(next);localStorage.setItem('theme',next?'dark':'light')};
$('#manage').onclick=()=>state&&sources();
$('#top').onclick=()=>window.scrollTo(0,0);
window.addEventListener('scroll',()=>$('#top').hidden=window.scrollY<600,{passive:true});
window.addEventListener('hashchange',route);
$$('[data-icon]').forEach(x=>x.innerHTML=icon(x.dataset.icon));
theme(localStorage.getItem('theme')==='dark');
load();
