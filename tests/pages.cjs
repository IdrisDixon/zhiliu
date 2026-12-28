// Exercise a repository-style URL with no application server and no external network.
const {chromium}=require('playwright');
const {createServer}=require('node:http'), fs=require('fs'), path=require('path'), {once}=require('events');
const assert=require('node:assert/strict');
const failures=[],types={'.js':'text/javascript','.css':'text/css','.html':'text/html','.svg':'image/svg+xml','.json':'application/json'};
let browser;
const server=createServer((req,res)=>{
  const pathname=new URL(req.url,'http://localhost').pathname;
  const file=pathname.slice(8)||'index.html';
  if(!pathname.startsWith('/zhiliu/')||file.includes('..')||!fs.existsSync('dist/'+file)||req.method!=='GET'){
    failures.push(req.url);res.writeHead(404);res.end();return
  }
  res.setHeader('Content-Type',types[path.extname(file)]+'; charset=utf-8');res.end(fs.readFileSync('dist/'+file))
});
(async()=>{
  server.listen(0,'127.0.0.1');await once(server,'listening');
  browser=await chromium.launch();
  const p=await browser.newPage({viewport:{width:390,height:844}});
  p.on('pageerror',e=>failures.push(e.message));p.setDefaultTimeout(5500);
  const click=x=>p.locator(x).first().click(),wait=x=>p.locator(x).first().waitFor();
  await p.route('https://**/*',r=>r.abort());
  await p.goto('http://127.0.0.1:'+server.address().port+'/zhiliu/');await wait('.hero h1');
  await click('.hero .bookmark');await wait('.hero .marked');
  await click('nav a[href="#saved"]');await wait('.row');await p.reload();await wait('.row');
  await click('#manage');assert.equal(await p.locator('.addFeed').isVisible(),false);
  await click('[value="cctv"]');await click('#subs button[type=submit]');
  await p.locator('dialog').waitFor({state:'hidden'});
  await click('nav a[href="#home"]');await wait('.hero h1');
  await p.reload();await wait('.hero h1');
  assert.ok(!(await p.locator('.row .publisher').allTextContents()).includes('央视网'));
  await click('.preview a');await wait('.entry');
  await p.selectOption('#date',{index:1});await p.waitForFunction(()=>document.querySelector('#date').options[1].hasAttribute('selected'));
  await click('.entry h2 button');await wait('dialog[open] .detail');await p.keyboard.press('Escape');
  await click('nav a[href="#home"]');await wait('.hero h1');
  await click('.refresh');await wait('#toast');
  await p.fill('#query','科技');await wait('.row');
  await require('./world.cjs')(p);
  assert.deepEqual(failures,[]);
  console.log('ok static assets, relative paths, no backend, saved stories, subscriptions, date, details, search and refresh')
})().catch(e=>{console.error(e);process.exitCode=1}).finally(async()=>{if(browser)await browser.close();server.close()})
