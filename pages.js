// GitHub Pages build only. UI writes stay in this browser, scoped to this site path.
(() => {
  const prefix='zhiliu:'+new URL('./',location.href).pathname+':';
  const read=(key,other)=>JSON.parse(localStorage.getItem(prefix+key)||'null')??other;
  const write=(key,value)=>localStorage.setItem(prefix+key,JSON.stringify(value));
  const download=async path=>{
    const r=await fetch('./'+path,{cache:'no-cache'});
    if(!r.ok)throw Error('找不到更新的新闻快照');
    return r.json()
  };
  let snapshot=null, visible=null, dates=[], list=[], seen=new Map(), editions=new Map();
  function filtered(items){
    const output=[];
    for(const a of items){
      const picked=[a,...a.more].filter(t=>visible.has(t.source));
      if(picked.length){
        const row={...picked[0],more:picked.slice(1)};
        output.push(row);seen.set(row.id,row)
      }
    }
    return output
  }
  async function refresh(){
    const payload=await download('news.json');
    snapshot=payload;
    editions.clear();
    compute()
  }
  function compute(){
    const off=new Set(read('off',[]));
    visible=new Set(Object.keys(snapshot.sources).filter(k=>!off.has(k)));
    if(!visible.size)visible=new Set(Object.keys(snapshot.sources));
    seen=new Map();
    list=filtered(snapshot.items);
    dates=snapshot.dates.filter(d=>snapshot.available[d].some(key=>visible.has(key)))
  }
  function status(){
    const sources=Object.fromEntries(Object.entries(snapshot.sources).map(([k,a])=>[k,{...a,enabled:visible.has(k)}]));
    return {sources,today:new Date(Date.now()+28800000).toISOString().slice(0,10),now:Math.floor(Date.now()/1000),
      busy:false,done:0,total:0,updated:snapshot.updated}
  }
  window.newsSnapshot=async (path,post)=>{
    if(!snapshot||path==='refresh'||path==='status')await refresh();
    const {pathname,searchParams}=new URL(path,'https://example.invalid/');
    const saved=read('favorites',[]);
    switch(pathname){
      case '/news':{
        const ids=new Set(list.flatMap(a=>[a,...a.more].map(t=>t.id)));
        const tail=saved.filter(a=>!ids.has(a.id));
        return {...status(),dates,items:[...list,...tail],saved:saved.map(a=>a.id)}
      }
      case '/brief':{
        const date=searchParams.get('date');
        if(!dates.includes(date))return {date,count:0,sources:0,raw:0,items:[]};
        if(!editions.has(date))editions.set(date,await download('days/'+date+'.json'));
        const ed=editions.get(date);
        let result=filtered(ed.items);
        if(visible.size!==Object.keys(snapshot.sources).length){
          const keep=new Set(result.map(x=>x.id));
          const extra=filtered(ed.extra).filter(x=>!keep.has(x.id));
          result=result.concat(extra).slice(0,10);
        }
        const publishers=Object.keys(ed.totals).filter(k=>visible.has(k));
        return {date,items:result,sources:publishers.length,raw:publishers.reduce((n,k)=>n+ed.totals[k],0)}
      }
      case '/favorite':{
        const fresh=saved.filter(a=>a.id!==post.id);
        if(post.value){
          const a=seen.get(post.id);
          if(!a)throw Error('新闻已更新，请刷新页面');
          fresh.unshift({...a,more:[]})
        }
        try{write('favorites',fresh)}catch{throw Error('浏览器存储已满，请整理收藏')}
        break
      }
      case '/sources':
        write('off',Object.keys(snapshot.sources).filter(k=>!post.enabled.includes(k)));compute();break
    }
    return status()
  }
})();
