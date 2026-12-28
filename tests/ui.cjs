// Run after refreshing the feeds. All writes use an isolated copy of the local database.
const {chromium}=require('playwright');
const {spawn,execFileSync}=require('child_process');
const {once}=require('events');
const fs=require('fs'),os=require('os'),path=require('path'),assert=require('node:assert/strict');
const dir=fs.mkdtempSync(path.join(os.tmpdir(),'zhiliu-'));
let proc,browser;
(async()=>{
  execFileSync('python3',['-c','import sqlite3,sys;sqlite3.connect("data/news.sqlite3").backup(sqlite3.connect(sys.argv[1]))',path.join(dir,'news.sqlite3')]);
  proc=spawn('python3',['app.py','--no-browser','--port','0','--data',dir,'--interval','0']);
  proc.stderr.on('data', b=>console.error(b.toString().slice(-500)));
  const url=String((await once(proc.stdout,'data'))[0]).match(/http:\S+/)[0];
  browser=await chromium.launch();
  const p=await browser.newPage({viewport:{width:1360,height:920},acceptDownloads:true});
  p.setDefaultTimeout(5500);
  const errors=[];
  p.on('pageerror',e=>errors.push(e.message));
  const L=s=>p.locator(s).first(),click=s=>L(s).click(), wait=s=>L(s).waitFor(), name=s=>L(s).textContent();
  const shot=async n=>{await p.waitForTimeout(360);await p.screenshot({path:'qa/'+n+'.png'})};
  await p.goto(url);await wait('.hero h1');
  const a=await name('.hero h1');
  await click('[data-dir="1"]');assert.notEqual(await name('.hero h1'),a);
  await click('[data-dir="-1"]');assert.equal(await name('.hero h1'),a);
  await click('.hero h1 button');await wait('.articleModal[open]');assert.equal(await name('.detail h2'),a);
  assert.match(await L('.detail a').getAttribute('href'),/^https?:/);
  await click('dialog .bookmark');await wait('dialog .marked');
  await p.keyboard.press('Escape');await click('a[href="#saved"]');
  await wait('.reading .row');assert.equal(await name('.row h2'),a);
  await p.reload();await wait('.reading .row');
  await click('.bookmark');await wait('.empty');console.log('ok story, slides, saved after reload');
  await click('nav a[href="#home"]');await click('[data-section="科技"]');await wait('.row');
  assert.equal(await name('.row .meta span:nth-child(2)'),'科技');
  await click('[data-act="sort"]');assert.equal(await name('.row .meta span:nth-child(2)'),'科技');
  const n = await p.locator('.row').count();
  await click('[data-act="more"]');assert.ok(await p.locator('.row').count()>n);
  await p.keyboard.press('/');assert.equal(await p.evaluate(()=>document.activeElement.id),'query');
  await p.fill('#query','不存在的检索词91101abcd');await wait('.empty');
  await p.fill('#query',a.slice(0,5));await wait('.row');assert.ok((await name('.row h2')).includes(a.slice(0,5)));
  await p.keyboard.press('Escape');await wait('.hero');
  await click('.preview a');await wait('.entry');
  await shot('digest');
  const lastDate=await L('#date').inputValue();await p.selectOption('#date',{index:1});
  await p.waitForFunction(d=>document.querySelector('#date option[selected]')?.value!==d,lastDate);
  const [download]=await Promise.all([p.waitForEvent('download'),click('[data-act="download"]')]);
  assert.ok(fs.readFileSync(await download.path(),'utf8').includes('https://'));
  console.log('ok categories, sort, load more, search, daily archive and export');
  await click('nav a[href="#home"]');await wait('.hero');
  await click('#theme');await p.reload();await wait('.hero');
  assert.equal(await L('html').getAttribute('data-theme'),'dark');await shot('night');await click('#theme');
  await click('#manage');await wait('#subs');await shot('sources');
  await click('.sourceRow input[value="it"]');await click('#subs button[type=submit]');await L('dialog').waitFor({state:'hidden'});
  await click('#manage');assert.ok(!await L('input[value="it"]').isChecked());
  await click('button[data-feed="bbc"]');await wait('.tag');assert.match(await name('.row .publisher'),/BBC/);
  await click('button[data-act="clearFeed"]');await click('#manage');await click('.addFeed');
  await p.fill('#rssForm [name=url]','https://127.0.0.1/rss');
  await click('#rssForm button[type=submit]');await wait('dialog #toast');assert.match(await name('#toast'),/公网/);
  if(process.env.LIVE){
    await p.fill('#rssForm [name=url]','https://www.leiphone.com/feed');
    await p.fill('#rssForm [name=name]','测试源');
    await click('#rssForm button[type=submit]');await L('[data-delete]').waitFor({timeout:15000});
    await click('[data-delete]');await click('[data-delete]');await L('[data-delete]').waitFor({state:'detached'});
    console.log('ok custom live HTTPS feed and removal');
  }
  await p.keyboard.press('Escape');
  console.log('ok theme, source filtering and invalid feed rejection');
  for(const width of [320,390,768,1024]){
    await p.setViewportSize({width,height:842});await p.waitForTimeout(100);
    assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    assert.ok(await p.evaluate(()=>document.querySelector('.preview li span').getBoundingClientRect().right<=document.querySelector('.preview').getBoundingClientRect().right));
  }
  await p.setViewportSize({width:390,height:844});await click('.row h2 button');await wait('dialog[open] .detail');
  await shot('reading');await p.keyboard.press('Escape');
  await p.route('https://**/*',r=>r.abort());
  await p.reload();await wait('.hero h1');await wait('.row h2');await p.waitForTimeout(500);
  assert.equal(await p.locator('.hero img').count(),0);
  await click('.hero h1 button');await wait('dialog[open] .detail');await p.keyboard.press('Escape');
  console.log('ok mobile, cached reading without external images');
  await require('./world.cjs')(p);
  assert.deepEqual(errors,[]);
})().catch(e=>{console.error(e);process.exitCode=1}).finally(async()=>{
  if(browser)await browser.close();
  if(proc)proc.kill('SIGINT');
  fs.rmSync(dir,{recursive:true,force:true})
})
