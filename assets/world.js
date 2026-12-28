'use strict';
// Detect locations in the story, never use the location of the publisher as a proxy.
const ALIASES={
  US:'United States|American|Americans|Washington|New York|California|Texas|White House|Trump|USA|Federal Reserve|美方|美军|美联储|美国|白宫|特朗普|川普|华盛顿|纽约|加州|得克萨斯州|亚利桑那州|波士顿|佛罗里达州|洛杉矶|旧金山|芝加哥|五角大楼|Arizona|Florida|Chicago|Boston|Los Angeles|San Francisco|Pentagon|美中|中美|美日|日美|美韩|韩美',
  CN:'China|Chinese|Beijing|Shanghai|Guangzhou|Shenzhen|广州|深圳|广东省|海南省|福建省|四川省|新疆|西藏|重庆|中国|北京|上海|中方|中美|美中|中日|日中|中韩|韩中',
  JP:'Japanese|Tokyo|Osaka|Hokkaido|东京|大阪|日方|日元|日美|美日|日中|中日|高市早苗|北海道|日本|熊本|埼玉县|神奈川|冲绳|广岛|千叶县|京都府|长崎县|福岛县|静冈县|名古屋|横滨|鹿儿岛|札幌|Kumamoto|Fukushima|Okinawa|Yokohama|Nagoya',
  KR:'South Korea|South Korean|Seoul|Busan|韩国|韩方|韩美|美韩|韩日|韩中|中韩|韩军|韩总统|韩元|首尔|釜山|韩政府|韩新型|韩企|韩国人|仁川|济州岛|庆尚北道|大邱|尹锡悦|李在明',
  KP:'North Korea|North Korean|Pyongyang|朝鲜|北韩|平壤',
  SG:'Singaporean|狮城',TW:'Taiwan|Taiwanese|台湾|台北|台积电|Taipei',
  HK:'香港', MO:'澳门|Macau',
  GB:'United Kingdom|Britain|British|England|Scotland|Wales|London|英超|Premier League|曼彻斯特|爱丁堡|英方|伦敦|英格兰|苏格兰|英镑|英国',
  FR:'French|Paris|法兰西|巴黎|马克龙',DE:'German|Berlin|德方|柏林',IT:'Italian|Rome|罗马|米兰',
  ES:'Spanish|Madrid|马德里',CA:'Canadian|Ottawa|Toronto|渥太华|多伦多',AU:'Australian|Sydney|Melbourne|澳洲|澳大利亚|悉尼|墨尔本',
  RU:'Russian|Russia|Putin|Moscow|Kremlin|普京|莫斯科|俄乌|乌俄|俄方|俄军|俄罗斯|俄总统|克里姆林宫',
  UA:'Ukrainian|Kyiv|Zelensky|Zelenskyy|基辅|泽连斯基|泽伦斯基|俄乌|乌方|乌军',
  IL:'Israeli|Tel Aviv|Netanyahu|以军|内塔尼亚胡|特拉维夫|耶路撒冷',PS:'Gaza|Palestine|Palestinian|West Bank|加沙|巴勒斯坦|哈马斯',
  IR:'Iranian|Tehran|德黑兰',IQ:'Iraqi|Baghdad|巴格达',SY:'Syrian|Damascus|大马士革',LB:'Beirut|Lebanese|贝鲁特|黎巴嫩',
  AE:'UAE|Dubai|Abu Dhabi|阿拉伯联合酋长国|迪拜|阿布扎比',SA:'Saudi|Riyadh|利雅得|沙特',TR:'Turkish|Türkiye|Istanbul|伊斯坦布尔',
  CU:'Cuban|Havana|哈瓦那',MX:'Mexican',BR:'Brazilian|Rio de Janeiro|巴西|圣保罗',AR:'Argentinian|Argentine|布宜诺斯艾利斯',
  IN:'Indian|New Delhi|Mumbai|新德里|孟买',BD:'Bangladeshi|Dhaka|孟加拉|达卡',PK:'Pakistani|Islamabad|伊斯兰堡',
  ID:'Indonesian|Jakarta|印尼|雅加达',TH:'Bangkok|Thai|曼谷',PH:'Filipino|Manila|马尼拉',MY:'Malaysia|Malaysian|Kuala Lumpur|吉隆坡',
  VN:'Vietnamese|Hanoi|河内',MM:'Burma|Burmese',AF:'Afghan|Kabul|喀布尔',NP:'Nepalese|Kathmandu|加德满都',
  CH:'Swiss|Geneva|日内瓦',NL:'Dutch|Amsterdam|阿姆斯特丹',SE:'Swedish|Stockholm|斯德哥尔摩',FI:'Finnish|Helsinki|赫尔辛基',
  NO:'Norwegian|Oslo|奥斯陆',DK:'Danish|Copenhagen|哥本哈根',RS:'Serbian|Belgrade|贝尔格莱德',PL:'Polish|Warsaw|华沙',
  EG:'Egyptian|Cairo|开罗',NG:'Nigerian',ZA:'South African',SD:'Sudanese',KE:'Kenyan',VE:'Venezuelan',GL:'Greenland|格陵兰岛',
  CD:'刚果民主共和国|刚果金|DR Congo|DRC|Democratic Republic of the Congo|金沙萨|Kinshasa',CG:'刚果共和国|刚果布|Republic of the Congo|布拉柴维尔',
  CM:'Cameroonian|雅温得', MD:'Moldovan|摩尔多瓦', SO:'Somali|Somalia|摩加迪沙',BE:'Belgian|Brussels|布鲁塞尔', PT:'Portuguese|Lisbon|里斯本',NZ:'Auckland|纽西兰|奥克兰|惠灵顿'
};
const REGIONS=['亚洲','欧洲','北美洲','南美洲','非洲','大洋洲'];
const wide=[/亚洲|亚太|中东|东南亚|东亚|西亚|南亚|中亚|喜马拉雅|Himalaya|\b(?:Asia|Asian|Middle East)\b/i,/欧洲|欧盟|欧元区|\b(?:EU|Europe|European)\b/i,/北美洲|北美地区|加勒比|\bNorth America\b/i,/南美洲|南美地区|\bSouth America\b/i,/非洲|刚果|\bCongo\b|\bAfric(?:a|an)\b/i,/大洋洲|南太平洋|澳新|\bOceania\b/i];
const rules=Object.entries(PLACES).map(([k,p])=>{
  let words=[p[0],p[1],...(ALIASES[k]||'').split('|')].filter(Boolean);
  const protect=s=>s.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
  const zh=words.filter(w=>/[\u4e00-\u9fff]/.test(w)).map(protect);
  const en=words.filter(w=>/^[a-z]/i.test(w)).map(protect);
  return [k,new RegExp(zh.join('|')),new RegExp('\\b(?:'+en.join('|')+')\\b','i')];
});
const locationCache=new WeakMap();
function placesFor(a){
  if(locationCache.has(a))return locationCache.get(a);
  let t=[a.title,a.summary?.replace(/^韩联社\S{1,8}?\d+月\d+日电\s*/,''),a.original,a.originalText].filter(Boolean).join(' ').replace(/\d{1,2}日(?=[美中韩方])/g,' ');
  let codes=new Set();
  if(/\b(?:U\.?S\.?A?|U\.S)\b/.test(t))codes.add('US');
  if(/\bU\.?K\b/.test(t))codes.add('GB');
  for(const [code,zh,en] of rules){
    if((code==='IN'&&/印度尼西亚|印度洋/.test(t)&&!(/印度(?!尼西亚|洋)/.test(t)||en.test(t)))||
       (code==='RU'&&/白俄罗斯/.test(t)&&!(/(?<!白)俄罗斯/.test(t)||en.test(t)))||
       (code==='SD'&&/南苏丹/.test(t)&&!(/(?<!南)苏丹/.test(t)||/(?<!South )\bSudan\b/i.test(t)))||
       (code==='CO'&&/哥伦比亚广播|哥伦比亚大学/.test(t))||
       (code==='ML'&&/索马里|马里兰/.test(t))||
       (code==='GN'&&/赤道几内亚|新几内亚/.test(t)))continue;
    if(code==='CG'&&/Democratic Republic of the Congo/i.test(t))continue;
    if(zh.test(t)||en.test(t))codes.add(code);
  }
  const regions=new Set([...codes].map(k=>PLACES[k][2]));
  wide.forEach((re,i)=>{if(re.test(t))regions.add(REGIONS[i])});
  if(!regions.size)regions.add('其他');
  const result={codes:[...codes],regions:[...regions]};
  locationCache.set(a,result);
  return result
}

let region='',nation='',outlet='',chronological=false;
// Keep time bands small. Repeated coverage stays accessible without crowding the first screen.
function worldOrder(rows){
  if(chronological||outlet)return rows;
  const result=[],queue=rows.slice(),geokey=a=>placesFor(a).codes.slice().sort().join()||a.source;
  while(queue.length&&result.length<160){
    const recent=result.slice(-4);
    const rank=x=>(recent.some(r=>geokey(x)===geokey(r))?9:0)
        +(recent.slice(-2).some(a=>a.source===x.source)?4:0)
        +(x.headlineOnly||!x.summary?5:x.original?1:0)+(x.image?0:1);
    let best=0,score=rank(queue[0]);
    for(let i=1;i<18&&i<queue.length&&queue[0].ts-queue[i].ts<5400&&score>0;i++){
      const candidate=rank(queue[i])+(queue[0].ts-queue[i].ts)/2400;
      if(candidate<score){best=i;score=candidate}
    }
    result.push(queue.splice(best,1)[0])
  }
  return result.concat(queue)
}
function resetWorld(){region=nation=outlet='';chronological=false}
function geoTotals(rows){
  const sums={};
  for(const a of rows)for(const k of placesFor(a).codes)sums[k]=(sums[k]||0)+1;
  return Object.entries(sums).filter(([k])=>!region||region===PLACES[k][2]).sort((a,b)=>b[1]-a[1]||PLACES[a[0]][0].localeCompare(PLACES[b[0]][0],'zh'))
}
function mapArea(counts){
  const stats=Object.fromEntries(counts),max=counts[0]?.[1]||1;
  const land=Object.entries(PLACES).map(([k,[name,,group,x,y,d]])=>{
    const n=stats[k]||0,level=nation===k?5:n?Math.min(4,1+Math.floor(3*Math.sqrt(n/max))):0;
    const shape=d||`M${x} ${y}h.05`;
    return `<path d="${shape}" class="level${level}" ${n?`data-country="${k}"`:''}><title>${name} ${n} 篇</title></path>`
  }).join('');
  const marked=nation?[nation]:counts.slice(0,6).map(([id])=>id);
  return `<svg class="geoMap" viewBox="-8 -3 370 162" role="img" aria-label="按报道涉及的国家和地区分布，深色代表报道较多">
    <g stroke-width="1.74" stroke-linecap="round" fill="none">${land}</g>
    ${marked.map(k=>`<g transform="translate(${PLACES[k][3]} ${PLACES[k][4]})" data-country="${k}"><title>${PLACES[k][0]} ${stats[k]||0} 篇</title><circle r="7" fill="var(--blue)" fill-opacity=".17"/><circle r="3.4" stroke="var(--surface)" stroke-width="1.3" fill="var(--blue)"/></g>`).join('')}
    </svg>`
}
function geoSidebar(counts){
  const max=counts[0]?.[1]||1;
  return `<aside class="geoSide"><h2>报道分布</h2>${mapArea(counts)}
    <div class="ranking">${counts.slice(0,9).map(([k,n])=>`<button data-country="${k}" aria-pressed="${nation===k}"><span>${PLACES[k][0]}</span>
    <svg viewBox="0 0 120 6" preserveAspectRatio="none" aria-hidden="true"><rect width="120" height="6" rx="3" fill="var(--rail)"/><rect width="${(n*120/max).toFixed(1)}" height="6" rx="3" fill="currentColor"/></svg><b>${n}</b></button>`).join('')}</div>
    </aside>`
}
function locationLabel(a){
  const g=placesFor(a);
  const sortedCodes=[...g.codes].sort((a,b)=>Number(b===nation)-Number(a===nation)||Number(PLACES[b][2]===region)-Number(PLACES[a][2]===region));
  return sortedCodes.length?sortedCodes.slice(0,2).map(k=>PLACES[k][0]).join('、'):g.regions[0]==='其他'?a.section:g.regions[0]
}
const viaName=a=>esc(srcName(a.source))+(a.via?' ('+esc(a.via)+')':'');
function worldRow(a){
  return `<article class="row worldRow ${a.image?'haspic':''}">
  ${a.image?`<div class="thumb">${image(a)}</div>`:''}
  <div class="copy">
  <div class="meta"><span class="publisher">${viaName(a)}</span><span>${esc(locationLabel(a))}</span><time>${ago(a.ts)}</time></div>
  <h2><button class="stretch" data-article="${a.id}">${esc(a.title)}</button></h2>
  ${a.summary?`<p>${esc(a.summary)}</p>`:''}
  <div class="originLine">${a.original?`<small>${a.headlineOnly?'标题译文':'机器翻译'}</small>`:!a.summary?'<small>仅标题</small>':''}
    <a target="_blank" rel="noopener noreferrer" href="${esc(a.url)}">${a.via?.includes('刊载')?'查看转载原文':'查看原文'} ${icon('external')}</a>
  </div></div>${mark(a)}</article>`
}
function worldPage(items){
  let rows=items.filter(a=>state.sources[a.source]?.world&&a.ts>=state.now-7*86400);
  const sources=Object.keys(state.sources).filter(k=>state.sources[k].world&&state.sources[k].enabled);
  if(!sources.includes(outlet))outlet='';
  if(outlet)rows=rows.filter(a=>a.source===outlet);
  if(filter){
    const tokens=filter.toLowerCase().split(/\s+/);
    rows=rows.filter(a=>tokens.every(t=>[a.title,a.summary,a.original,a.originalText,srcName(a.source),...placesFor(a).codes.map(k=>PLACES[k][0])].join(' ').toLowerCase().includes(t)))
  }
  const categories=['',...REGIONS,'其他'];
  const regional=rows.filter(a=>!region||placesFor(a).regions.includes(region));
  const countries=geoTotals(regional);
  const options=countries.slice();
  if(nation&&!countries.some(([k])=>k===nation))options.push([nation,0]);
  const list=worldOrder(regional.filter(a=>!nation||placesFor(a).codes.includes(nation)));
  const noItems=state.busy?'正在更新全球新闻…':!sources.length?'尚未启用海外来源':!rows.length&&!outlet&&!filter?'最近 7 天暂无报道':'没有符合条件的报道';
  return `<section class="global">
    <div class="worldHead"><h1>全球新闻</h1>${refreshButton()}
    <div class="worldTools"><span>${list.length} 篇</span>${region||nation||outlet||filter?'<button data-act="resetWorld">重置</button>':''}
    ${!outlet?`<button class="sort" data-act="worldSort" aria-pressed="${chronological}" aria-label="${chronological?'切换综合排序':'切换时间排序'}">${icon('sort')}${chronological?'最新':'综合'}</button>`:''}</div>
    <div class="pickers">
      <label><select aria-label="国家或地区" id="country"><option value="">全部国家和地区</option>${options.map(([k,n])=>`<option value="${k}" ${k===nation?'selected':''}>${PLACES[k][0]} (${n})</option>`).join('')}</select>${icon('right')}</label>
      <label><select aria-label="媒体来源" id="outlet"><option value="">全部媒体</option>${sources.map(k=>`<option value="${esc(k)}" ${k===outlet?'selected':''}>${esc(srcName(k))}</option>`).join('')}</select>${icon('right')}</label>
    </div></div>
    <div class="worldNav"><div class="topics" aria-label="地区">${categories.map(g=>`<button data-region="${g}" aria-pressed="${region===g}">${g||'全部'}</button>`).join('')}</div></div>
    <div class="grid worldColumns"><div class="worldList">${list.slice(0,visible).map(worldRow).join('')||empty(noItems,sources.length?'<button data-act="resetWorld">查看全部</button>':'<button data-act="sources">管理订阅源</button>')}
    ${list.length>visible?'<button class="more" data-act="more">加载更多</button>':''}</div>
    ${countries.length?geoSidebar(countries):''}</div>
  </section>`
}
function pickCountry(code){
  nation=code===nation?'':code;visible=15;paint();window.scrollTo(0,0)
}
document.addEventListener('change',e=>{
  if(e.target.id==='country'){nation=e.target.value;visible=15;paint()}
  if(e.target.id==='outlet'){outlet=e.target.value;visible=15;paint()}
});
document.addEventListener('click',e=>{
  if(e.target.closest('[data-act="worldSort"]')){chronological=!chronological;visible=15;paint();return}
  const b=e.target.closest('[data-country],[data-region],[data-act="resetWorld"]');if(!b)return;
  if(b.dataset.country)return pickCountry(b.dataset.country);
  if(b.dataset.act==='resetWorld'){resetWorld();query.value=filter=''}
  else{region=b.dataset.region;nation=''}
  visible=15;paint();
  const tab=document.querySelector('.worldNav [aria-pressed=true]');
  tab?.scrollIntoView({inline:'nearest',block:'nearest'})
});
