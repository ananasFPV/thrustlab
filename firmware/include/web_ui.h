#pragma once
// Single-page UI served by the ESP32 (works offline, no external libraries). Phone connects to Wi-Fi "ThrustLab".
const char INDEX_HTML[] PROGMEM = R"HTML(<!doctype html><html lang="uk"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>ThrustLab</title>
<style>
body{font-family:system-ui,sans-serif;margin:0;background:#15171b;color:#eceef2}
header{padding:12px 16px;background:#e8560c;font-weight:700;display:flex;justify-content:space-between}
.g{display:grid;grid-template-columns:repeat(auto-fill,minmax(140px,1fr));gap:8px;padding:12px}
.t{background:#23262d;border-radius:10px;padding:10px}.t b{display:block;font-size:24px}.t span{color:#9aa0aa;font-size:12px}
.c{padding:0 12px}canvas{width:100%;height:220px;background:#1c1f25;border-radius:10px}
button,input{font-size:16px;margin:4px;padding:10px 14px;border-radius:8px;border:0}
button{background:#2f333b;color:#fff}.go{background:#1f9d55}.stop{background:#d01f1f}
#st{font-size:13px}
</style></head><body>
<header><span>ThrustLab</span><span id="st">…</span></header>
<div class="g" id="tiles"></div>
<div class="c"><canvas id="ch" width="800" height="300"></canvas></div>
<div class="c">
 <button class="stop" onclick="api('stop')">STOP</button>
 <button onclick="api('tare')">Тара</button>
 <button class="go" onclick="api('start?end='+end.value+'&step='+step.value)">Авто-тест</button>
 до <input id="end" type="number" value="100" style="width:70px">% крок <input id="step" type="number" value="5" style="width:60px">%
 <a href="/api/results.csv"><button>CSV</button></a><button onclick="api('reset')">Скинути аварію</button>
 <div>Ручний газ: <input id="thr" type="range" min="0" max="100" value="0" style="width:60%"> <b id="thrv">0%</b>
 <label><input type="checkbox" id="man"> ручний режим</label></div>
</div>
<script>
const F=[['g','Тяга','г'],['A','Струм','А'],['V','Напруга','В'],['We','Ел. потужність','Вт'],['rpm','Оберти','RPM'],
['Nm','Момент','Н·м'],['Wm','Мех. потужність','Вт'],['gW','Ефективність','г/Вт'],['eff','ККД мотора',''],
['Tm','Темп. мотора','°C'],['vib','Вібрація','g']];
tiles.innerHTML=F.map(f=>`<div class=t><span>${f[1]}</span><b id=v_${f[0]}>–</b><span>${f[2]}</span></div>`).join('');
const H=[];const api=p=>fetch('/api/'+p);
thr.oninput=()=>thrv.textContent=thr.value+'%';
function draw(){const c=ch.getContext('2d'),w=ch.width,h=ch.height;c.clearRect(0,0,w,h);
 const S=[['g','#e8560c',5000],['A','#3fa7ff',60],['rpm','#1fd18a',40000]];
 S.forEach(([k,col,mx])=>{c.strokeStyle=col;c.lineWidth=2;c.beginPath();
  H.forEach((s,i)=>{const x=i/(300-1)*w,y=h-(s[k]/mx)*h;i?c.lineTo(x,y):c.moveTo(x,y)});c.stroke()});
 c.fillStyle='#9aa0aa';c.fillText('тяга (0–5 кг)  струм (0–60 А)  RPM (0–40k)',8,14)}
async function tick(){try{const r=await (await fetch('/api/live')).json();const s=r.s;
 F.forEach(f=>{const v=s[f[0]];document.getElementById('v_'+f[0]).textContent=(v==null||isNaN(v))?'–':(f[0]=='eff'?(v*100).toFixed(0)+'%':+v.toFixed(f[0]=='Nm'?3:1))});
 st.textContent=r.mode+(r.armed?' · ARMED':' · safe')+(r.reason?' · '+r.reason:'')+' · крок '+r.step;
 H.push(s);if(H.length>300)H.shift();draw();
 if(man.checked)api('manual?thr='+thr.value);}catch(e){st.textContent='немає зв’язку'}}
setInterval(tick,100);
</script></body></html>)HTML";
