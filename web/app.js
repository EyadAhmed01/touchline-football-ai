'use strict';
const $=s=>document.querySelector(s);
let options,league='england',version=0;
function save(){try{localStorage.setItem('touchline-competition',league);}catch{}}
async function api(path){const r=await fetch('/api/'+path),d=await r.json();if(!r.ok)throw Error(d.error||'Data unavailable');return d;}
async function render(){
  const request=++version;window.LiveUI.cleanup();$('#error').hidden=true;
  const competition=options.competitions.find(x=>x.id===league);$('#title').textContent=competition.name;
  document.querySelectorAll('[data-league]').forEach(b=>b.classList.toggle('active',b.dataset.league===league));
  try{await window.LiveUI.render({scope:'world',league,season:options.season,provider:'auto',today:options.today,name:competition.name,isCurrent:()=>request===version});}
  catch(e){if(request===version){$('#error').hidden=false;$('#error').textContent=e.message;$('#content').innerHTML='<div class="no-data"><h2>Live data unavailable</h2><p>The server could not load verified provider records. Try Refresh matches later.</p></div>';}}
}
async function init(){
  try{options=await api('live/options');const saved=localStorage.getItem('touchline-competition');if(options.competitions.some(x=>x.id===saved))league=saved;
    const status=await api('live/status');$('#connection').textContent=status.api_football_configured?'FREE API CONNECTED':'API NOT CONFIGURED';
    document.querySelectorAll('[data-league]').forEach(b=>b.onclick=()=>{league=b.dataset.league;save();render();});await render();
  }catch(e){$('#error').hidden=false;$('#error').textContent=e.message;$('#content').innerHTML='<div class="no-data"><h2>Application unavailable</h2><p>Restart the local server and reload this page.</p></div>';}
}
init();
