// "Up next" on the watch page: order, the card at the end, Play next, and the page without recommend.js.
// (cd docs && python3 -m http.server 8815) & then: node devtools/ui_checks/up_next_check.js <screenshot folder>
const { chromium } = require('playwright');
(async () => { const b = await chromium.launch(process.env.HTTPS_PROXY?{proxy:{server:process.env.HTTPS_PROXY,bypass:'127.0.0.1'}}:{});
 const B='http://127.0.0.1:8815/', O=process.argv[2]+'/'; const c = await b.newContext({ignoreHTTPSErrors:true,viewport:{width:1280,height:900}});
 const p = await c.newPage(); p.on('pageerror',e=>console.log('ERR',e.message));
 const list=()=>p.evaluate(()=>[...document.querySelectorAll('.next article')].map(a=>a.querySelector('h3').textContent+' ['+a.querySelector('.cover span').textContent.replace('▶  ','')+']'));
 const end=()=>p.evaluate(()=>{const e=document.querySelector('.ending');return e.hidden?'hidden':e.innerText.replace(/\n+/g,' | ')+' -> '+e.querySelector('a').getAttribute('href')});
 const toEnd=async()=>{await p.evaluate(()=>{const v=document.querySelector('.store-video');v.muted=false;return v.play().catch(()=>{})});await p.waitForTimeout(600);await p.evaluate(()=>{const v=document.querySelector('.store-video');v.currentTime=v.duration-0.6});await p.waitForTimeout(3500);};
 await p.goto(B+'games.html'); await p.waitForTimeout(1500); console.log('library',await p.evaluate(()=>[...document.querySelectorAll('#readyShelf article')].slice(0,5).map(a=>a.querySelector('h3').textContent+'|'+a.querySelector('p').textContent.slice(0,30)+'|'+!!a.querySelector('.links')))); await p.click('article[data-store=supertuxkart-play] a.tile'); await p.waitForTimeout(3500); console.log("stk",await list());
 await toEnd(); console.log('end card',await end()); await p.screenshot({path:O+'end.png'});
 await p.click('.ending .btn-primary'); await p.waitForTimeout(3500); console.log('now',p.url().split('/').pop(), await p.evaluate(()=>{const v=document.querySelector('.store-video');return ['muted',v.muted,'paused',v.paused]})); console.log('seen moved back?',(await list()).slice(0,9).join(', '));
 await p.click('.store .rail button:has-text("Gameplay")').catch(()=>{}); await p.waitForTimeout(1500); console.log('after gameplay chosen',(await list())[0]);
 await p.goto(B+'games.html?watch=starcraft2-bot&clip=tutorial'); await p.waitForTimeout(3000); console.log('sc2',(await list()).slice(0,4)); await p.screenshot({path:O+'sc2n.png'});
 await p.goto(B+'games.html?watch=veloren-time'); await p.waitForTimeout(2000); console.log('veloren',(await list()).slice(0,3));
 await p.route('**/recommend.js',r=>r.abort()); await p.goto(B+'games.html?watch=supertuxkart-play'); await p.waitForTimeout(2000); console.log('without the file',(await list()).length);
 const m=await b.newContext({ignoreHTTPSErrors:true,viewport:{width:390,height:800}}); const q=await m.newPage(); await q.goto(B+'games.html?watch=supertuxkart-play&clip=tutorial'); await q.waitForTimeout(3000); await q.evaluate(()=>{const v=document.querySelector('.store-video');v.muted=false;v.dispatchEvent(new Event('ended'))}); await q.waitForTimeout(600); await q.screenshot({path:O+'phone.png'});
 await b.close(); })();
