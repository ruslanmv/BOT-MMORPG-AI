// The consent bar as a visitor sees it: ruslanmv.com is answered from the local docs folder, Google is faked.
// Usage: node devtools/ui_checks/consent_ui.js <folder for screenshots>
const {chromium,devices}=require('playwright'),fs=require('fs'),path=require('path');
const D=path.join(__dirname,'../../docs/'),U='https://ruslanmv.com/BOT-MMORPG-AI/',S=process.argv[2];
const T={'.html':'text/html','.js':'text/javascript','.css':'text/css','.json':'application/json','.webp':'image/webp','.jpg':'image/jpeg','.png':'image/png','.svg':'image/svg+xml'};
let bad=0;const ok=(n,v)=>{console.log((v?'ok   ':'FAIL ')+n);if(!v)bad++};
(async()=>{const b=await chromium.launch();
async function visitor(o={}){const c=await b.newContext(o);const g=[],e=[];
 if(o.gpc)await c.addInitScript(()=>Object.defineProperty(navigator,'globalPrivacyControl',{value:true}));
 await c.route('**/*',r=>{const u=new URL(r.request().url());
  if(/google/.test(u.hostname)){g.push(u.href);return r.fulfill({contentType:'text/javascript',body:'document.cookie="_ga=GA1.1.1;path=/;domain=.ruslanmv.com;max-age=999";document.cookie="_ga_88=x;path=/;domain=.ruslanmv.com;max-age=999";'})}
  if(u.href.startsWith(U)){let f=D+decodeURIComponent(u.pathname.slice('/BOT-MMORPG-AI/'.length)||'index.html');return fs.existsSync(f)?r.fulfill({contentType:T[path.extname(f)]||'application/octet-stream',body:fs.readFileSync(f)}):r.fulfill({status:404,body:''})}
  return r.abort()});
 const p=await c.newPage();p.on('pageerror',x=>e.push(String(x)));return{c,p,g,e}}
const ga=async c=>(await c.cookies(U)).filter(x=>x.name.startsWith('_ga')).length, open=(p,f)=>p.goto(U+f,{waitUntil:'load'});
{const{c,p,g,e}=await visitor({viewport:{width:1360,height:850}});await open(p,'games.html');await p.waitForTimeout(800);
 ok('asks first, Google not loaded, no cookie',await p.locator('#count-bar').isVisible()&&!g.length&&!await ga(c));await p.screenshot({path:S+'/c-d.png'});
 const w=await p.locator('#count-bar button').evaluateAll(x=>x.map(b=>[b.offsetWidth,b.offsetHeight,getComputedStyle(b).backgroundColor].join()));ok('No and OK look the same',w[0]===w[1]);
 await p.click('#count-bar [data-say=no]');await open(p,'index.html');await p.waitForTimeout(400);ok('No: stays off, not asked again',!await p.locator('#count-bar').count()&&!g.length&&!await ga(c));
 await open(p,'privacy.html');ok('privacy says not counted',/not counted/.test(await p.textContent('#count-now')));await p.screenshot({path:S+'/p-d.png',fullPage:true});
 await p.click('#count-choice [data-say=yes]');await p.waitForTimeout(400);ok('OK later: Google loaded once',g.length===1&&await ga(c)===2);
 await open(p,'games.html');await p.waitForTimeout(400);ok('OK is remembered',g.length===2&&!await p.locator('#count-bar').count());
 const h=await p.evaluate(()=>{const a=document.querySelector('a[href*="/releases"],a[href*="github.com"]');a.addEventListener('click',e=>e.preventDefault());a.click();return dataLayer.map(x=>x[1])});ok('clicks counted after OK '+h.slice(-1),/_click/.test(h.join()));
 await open(p,'privacy.html');await p.click('#count-choice [data-say=no]');ok('changed to No: cookies gone, counting off',!await ga(c)&&await p.evaluate(()=>window['ga-disable-G-88BDP322XW']===true));
 ok('no page errors '+e,!e.length)}
for(const f of['index','games','premium','benchmarks','roadmap','planned','privacy']){const{p,e}=await visitor(devices['iPhone 13']);await open(p,f+'.html');await p.waitForTimeout(500);
 const r=await p.evaluate(()=>{const b=document.getElementById('count-bar').getBoundingClientRect();return[document.documentElement.scrollWidth<=innerWidth,b.left>=0&&b.right<=innerWidth&&b.bottom<=innerHeight,Math.round(b.height)]});ok('phone '+f+' bar '+r[2]+'px '+e,r[0]&&r[1]&&!e.length);if(f==='index')await p.screenshot({path:S+'/c-p.png'})}
{const{p,g}=await visitor({gpc:true});await open(p,'index.html');await p.waitForTimeout(400);ok('Global Privacy Control = No',!g.length&&!await p.locator('#count-bar').count())}
await b.close();process.exit(bad?1:0)})();
