// Shared by the live server (isolated data) and the static project-path test.
const assert=require('node:assert/strict');
module.exports=async function verifyWorld(p){
  const first=s=>p.locator(s).first();
  const click=s=>first(s).click(), wait=s=>first(s).waitFor();
  const home=()=>click('nav [href="#home"]');
  const count=async()=>parseInt(await first('.worldTools span').innerText(),10);
  const checkWidth=async()=>assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await click('nav [href="#world"]');await wait('.worldRow');
  const total=await count();
  assert.ok(total>15);
  assert.equal(await first('nav a[aria-current]').textContent(),'全球新闻');
  assert.ok(await p.locator('#outlet option').count()>=17);
  assert.ok(await p.locator('#country option').count()>3);
  assert.equal(await p.locator('[data-region]').count(),8);
  assert.ok(await p.evaluate(()=>Array.from(document.querySelectorAll('.worldRow')).every(row=>{
    const a=row.querySelector('.originLine a');
    return /^https?:/.test(a.href)&&a.target==='_blank'&&a.rel.includes('noopener')
  })));
  await click('.worldList .more');assert.ok(await p.locator('.worldRow').count()>15);
  await click('[data-act=worldSort]');assert.equal(await first('.worldTools .sort').innerText(),'最新');
  const old=p.viewportSize();
  for(const width of [320,375,390,768,900,1024,1360]){
    await p.setViewportSize({width,height:898});await checkWidth();
    assert.ok(await first('.worldNav .topics').evaluate(e=>e.scrollWidth<=e.clientWidth+1));
  }
  await click('.ranking button[data-country]');const nation=await p.inputValue('#country');
  assert.ok(nation);assert.ok(await count()<total);
  await click('.worldTools [data-act=resetWorld]');
  await click('[data-region="欧洲"]');assert.ok(await count()>0);
  assert.equal(await p.locator('#country option[value=JP]').count(),0);
  await click('[data-region="亚洲"]');
  await p.selectOption('#country','JP');
  assert.ok(await count()>0);
  assert.ok((await p.locator('.worldRow .meta span:nth-child(2)').allTextContents()).every(t=>t.includes('日本')));
  await p.selectOption('#outlet','nhk');assert.ok(await count()>0);
  assert.ok((await p.locator('.worldRow .publisher').allTextContents()).every(t=>t==='NHK'));
  await p.fill('#query','THIS-WILL-NOT-MATCH-44559597');await wait('.empty');
  assert.equal(await p.inputValue('#country'),'JP');assert.equal(await p.inputValue('#outlet'),'nhk');
  await click('.worldTools [data-act=resetWorld]');assert.equal(await count(),total);
  await p.selectOption('#outlet','bbcworld');await wait('.worldRow');
  const url=await first('.worldRow .originLine a').getAttribute('href');
  assert.match(await first('.worldRow p').textContent(),/[\u4e00-\u9fff]/);
  await click('.worldRow h2 button');await wait('.detail .original');
  assert.match(await first('.detail .original').innerText(),/[a-z]{3}/i);
  assert.equal(await first('dialog .actions a').getAttribute('href'),url);
  const original=await first('.detail .original b').innerText();
  await p.keyboard.press('Escape');
  await p.fill('#query',original);assert.ok(await count()>0);
  await click('.worldRow .bookmark');await wait('.worldRow .marked');
  await click('nav [href="#saved"]');await wait('.reading .row .marked');
  await click('.row .marked');await wait('#toast');
  await p.setViewportSize(old);
  await click('#manage');await click('[data-feed=bbcworld]');await wait('.worldRow');
  assert.equal(await p.inputValue('#outlet'),'bbcworld');
  await p.reload();await wait('.worldRow');
  assert.equal(await p.inputValue('#outlet'),'');
  await home();await wait('.hero');
  console.log('ok global news, region, country, publisher, filters, search, translation, original, saved, responsive widths');
};
