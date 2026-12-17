const $=(s,r=document)=>r.querySelector(s);
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>`&#${c.charCodeAt(0)};`);
let LANG='ru';
const L=(ru,en)=>LANG==='ru'?ru:en;
const size=n=>n>=2**30?(n/2**30).toFixed(2)+' GB':(n/2**20).toFixed(1)+' MB';
const ready=fn=>window.pywebview&&window.pywebview.api?fn():window.addEventListener('pywebviewready',fn,{once:true});

// falling snow: three depths, 30 fps, stops while the window is hidden
(()=>{if(matchMedia('(prefers-reduced-motion: reduce)').matches)return;
const c=document.createElement('canvas');c.id='snow';c.setAttribute('aria-hidden','true');document.body.append(c);
const g=c.getContext('2d'), dot=document.createElement('canvas');dot.width=dot.height=32;
const d=dot.getContext('2d'), r=d.createRadialGradient(16,16,0,16,16,16);
r.addColorStop(0,'rgba(255,255,255,1)');r.addColorStop(.4,'rgba(197,209,221,.85)');r.addColorStop(1,'rgba(197,209,221,0)');d.fillStyle=r;d.fillRect(0,0,32,32);
const flakes=Array.from({length:130},(_,i)=>{const z=i<80?.35:i<118?.65:1;return{x:Math.random(),y:Math.random(),z,p:Math.random()*7,s:2+z*z*6+Math.random()*2}});
const fit=()=>{c.width=innerWidth;c.height=innerHeight};fit();addEventListener('resize',fit);
let last=0;const draw=t=>{requestAnimationFrame(draw);if(document.hidden||t-last<33)return;const dt=Math.min(t-last,60)/1000;last=t;
g.clearRect(0,0,c.width,c.height);for(const f of flakes){f.y+=dt*(.02+.055*f.z);f.x+=dt*(.006*f.z+Math.sin(t/1700+f.p)*.008);
if(f.y>1.02){f.y=-.02;f.x=Math.random()}if(f.x>1.02)f.x=-.02;g.globalAlpha=.25+f.z*.5;g.drawImage(dot,f.x*c.width,f.y*c.height,f.s,f.s)}};requestAnimationFrame(draw)})();
