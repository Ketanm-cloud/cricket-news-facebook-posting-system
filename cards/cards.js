const {chromium}=require('playwright'),fs=require('fs');
const T={blue:['#0a3a9e','#ffffff','#ffb15c'],green:['#0c4a30','#ffffff','#f2d16b'],red:['#8f1d22','#ffffff','#ffd9a8'],night:['#14182b','#ffffff','#f5c542'],cream:['#f1ead9','#1d2a22','#a8272d']};
const art={
ball:`<circle cx="300" cy="300" r="290" fill="#a8272d"/><g fill="none" stroke="#f4e3c8"><path d="M205 30Q330 300 205 570M265 14Q395 300 265 586" stroke-width="6"/><path d="M235 22Q362 300 235 578" stroke-width="30" stroke-dasharray="6 16"/></g>`,
stumps:`<g transform="translate(20 110) scale(.8)"><g fill="#e9c98f"><rect x="150" y="90" width="44" height="600" rx="20"/><rect x="278" y="90" width="44" height="600" rx="20"/><rect x="406" y="90" width="44" height="600" rx="20"/></g><g fill="#c99b55"><rect x="140" y="62" width="160" height="26" rx="13" transform="rotate(-14 220 75)"/><rect x="306" y="40" width="160" height="26" rx="13" transform="rotate(18 386 53)"/></g></g>`,
field:`<ellipse cx="300" cy="300" rx="292" ry="292" fill="#2f8a53"/><ellipse cx="300" cy="300" rx="270" ry="270" fill="none" stroke="#fff" stroke-width="5"/><ellipse cx="300" cy="300" rx="150" ry="165" fill="#3a9a60" stroke="#fff" stroke-width="4" stroke-dasharray="14 12"/><rect x="272" y="205" width="56" height="190" fill="#dcc08a"/><path d="M264 228h72M264 372h72" stroke="#fff" stroke-width="5"/>`,
bat:`<g transform="rotate(28 300 300)"><rect x="278" y="-20" width="44" height="190" rx="20" fill="#22304f"/><path d="M240 210Q240 165 278 158H322Q360 165 360 210V590Q360 630 300 630T240 590Z" fill="#e6c68c"/><path d="M300 175V622" stroke="#c9a262" stroke-width="7"/></g>`};
const esc=s=>String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;');
const font=w=>fs.readFileSync(`node_modules/@fontsource/barlow-condensed/files/barlow-condensed-latin-${w}-normal.woff2`).toString('base64');
(async()=>{
const posts=JSON.parse(fs.readFileSync(process.argv[2])),b=await chromium.launch(),p=await b.newPage({viewport:{width:1080,height:1350}});
const ff=[500,800].map(w=>`@font-face{font-family:B;font-weight:${w};src:url(data:font/woff2;base64,${font(w)})}`).join('');
for(const [i,c] of posts.entries()){const [bg,ink,hi]=T[c.theme];
const rows=c.rows.map(r=>`<div class="row"><span>${esc(r[0])}</span><b>${esc(r[1])}</b></div>`).join('');
if(c.photo)await p.setContent(`<style>${ff}*{box-sizing:border-box;margin:0}body{width:1080px;height:1350px;background:${bg};color:${ink};font:500 46px/1.15 B,"Noto Sans",sans-serif;display:flex;flex-direction:column;overflow:hidden}
.ph{flex:1;min-height:0;background:url(data:image/jpeg;base64,${fs.readFileSync(c.photo).toString('base64')}) ${c.pos||'50% 20%'}/cover}
.mid{padding:36px 60px 28px}h1{font-weight:800;font-size:68px;line-height:1;text-wrap:balance}#hero{font-weight:800;line-height:.95;white-space:nowrap;color:${hi};width:max-content;margin:8px 0 18px}
.row{display:flex;justify-content:space-between;gap:32px;align-items:baseline;border-top:3px solid ${ink}40;padding:12px 0}.row b{font-weight:800;text-align:right}
.f{display:flex;justify-content:space-between;align-items:baseline;gap:24px;font-size:26px;margin-top:10px}.f b{font-weight:800;font-size:40px}</style>
<div class="ph"></div><div class="mid"><h1>${esc(c.title)}</h1><div id="hero">${esc(c.hero)}</div>${rows}<div class="f"><b>Ketya</b><span>${esc(c.credit)}</span></div></div>`);
else await p.setContent(`<style>${ff}*{box-sizing:border-box;margin:0}body{width:1080px;height:1350px;background:${bg};color:${ink};font:500 48px/1.15 B,"Noto Sans",sans-serif;padding:72px;display:flex;flex-direction:column;overflow:hidden;position:relative}
svg{position:absolute;right:-110px;top:-70px;width:620px;height:620px;overflow:visible}.top{position:relative;font-weight:800;font-size:44px}
.mid{position:relative;margin-top:auto}h1{font-weight:800;font-size:84px;line-height:1;max-width:936px;text-wrap:balance}#hero{font-weight:800;line-height:.95;white-space:nowrap;color:${hi};width:max-content;margin:12px 0 28px;font-variant-numeric:lining-nums}
.row{display:flex;justify-content:space-between;gap:32px;align-items:baseline;border-top:3px solid ${ink}40;padding:20px 0;font-size:52px}.row b{font-weight:800;text-align:right}
.foot{position:relative;margin-top:16px;font-size:36px;opacity:.8}</style>
<svg viewBox="0 0 600 600">${art[c.art]}</svg><div class="top">Ketya</div>
<div class="mid"><h1>${esc(c.title)}</h1><div id="hero">${esc(c.hero)}</div>${rows}</div><div class="foot">${esc(c.foot||'')}</div>`);
await p.evaluate(async m=>{await document.fonts.ready;const h=document.getElementById('hero');h.style.fontSize='100px';h.style.fontSize=Math.min(m,100*936/h.offsetWidth)+'px'},c.photo?210:400);
await p.evaluate(()=>document.fonts.ready);
const bad=await p.evaluate(()=>[...document.querySelectorAll('.mid *,.foot')].some(e=>{const r=e.getBoundingClientRect();return r.right>1025||r.bottom>1330||r.top<330||e.scrollWidth>e.clientWidth+2}));
await p.screenshot({path:`card-${i+1}.png`});console.log(`card-${i+1}.png`,bad?'CHECK LAYOUT: text too long':'ok')}
await b.close()})();
