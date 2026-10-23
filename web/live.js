'use strict';
window.LiveUI=(()=>{
  const q=s=>document.querySelector(s),esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const score=v=>v==null?'–':esc(v);
  const stamp=value=>{if(!value)return 'Not supplied';const d=new Date(value);return Number.isNaN(d.getTime())?esc(value):d.toLocaleString('en-GB',{timeZone:'Africa/Cairo',dateStyle:'medium',timeStyle:'short'})+' Cairo';};
  let cfg,timer,sequence=0;
  const common=()=>({scope:'world',league:cfg.league,season:cfg.season,provider:'auto'});
  async function call(params={}){const r=await fetch('/api/live/fixtures?'+new URLSearchParams({...common(),...params})),d=await r.json();if(!r.ok)throw Error(d.error||'Data unavailable');return d;}
  function cleanup(){clearTimeout(timer);sequence++;}
  function provenance(r){return `<div class="source-strip ${r.stale?'stale':''}"><div class="source-head"><strong>${r.stale?'⚠ Cached provider response':'◌ '+esc(r.provider_name)}</strong> <span>Retrieved ${stamp(r.fetched_at)}</span></div><div>${esc(r.coverage)}</div><details><summary>Source and freshness</summary>${(r.sources||[]).map(s=>`<p><a href="${esc(s.source_url)}" target="_blank" rel="noreferrer">Provider request ↗</a> · ${s.age_seconds}s old${s.stale?' · stale':''}</p>`).join('')}<p>Scores and status are displayed exactly as supplied; they are never predicted.</p></details></div>`;}
  function card(r){return `<article class="fixture-card"><div class="fixture-top"><span>${esc(r.round||'Fixture')}</span><span class="${r.is_live?'live-tag':''}">${r.is_live?'● ':''}${esc(r.status_text)}${r.elapsed!=null?' · '+esc(r.elapsed)+'′':''}</span></div><div class="fixture-team"><span>${esc(r.home.name)}</span><strong>${score(r.home_score)}</strong></div><div class="fixture-team"><span>${esc(r.away.name)}</span><strong>${score(r.away_score)}</strong></div><div class="fixture-bottom"><span>${stamp(r.kickoff)}</span><span>${esc(r.venue||'Venue not supplied')}</span></div></article>`;}
  async function render(configuration){
    cleanup();cfg=configuration;const token=sequence;
    q('#content').innerHTML=`<div class="hero"><div><span class="eyebrow">${esc(cfg.name.toUpperCase())}</span><h2>Every provider-reported match for the selected day.</h2><p>Schedules, results and live score states. Times are converted to Cairo.</p></div><span class="badge">FREE DATA</span></div><div class="toolbar"><div class="selected-date"><span>SELECTED DATE</span><strong id="selected-date">${esc(cfg.today)}</strong></div><button class="outline" data-shift="-1">Yesterday</button><button class="primary" data-shift="0">Today</button><button class="outline" data-shift="1">Tomorrow</button><button class="outline" id="refresh">Refresh matches ↻</button><label class="watch-label"><input id="watch" type="checkbox" checked> Auto refresh today</label><span id="refresh-status" class="muted"></span></div><div id="fixtures"></div>`;
    let selectedDate=cfg.today;
    let loading=false;
    const update=async()=>{if(loading||token!==sequence||!cfg.isCurrent())return;loading=true;clearTimeout(timer);q('#refresh').disabled=true;
      try{const result=await call({date:selectedDate});if(token!==sequence||!cfg.isCurrent())return;const selected=result.selected_date,isToday=selected===cfg.today,live=result.data.filter(x=>x.is_live).length;
        q('#watch').disabled=!isToday;q('#refresh-status').textContent=isToday?'Next refresh: '+result.auto_refresh_seconds+'s':'Live refresh paused for this date';
        const matchWord=result.data.length===1?'match':'matches';
        q('#fixtures').innerHTML=provenance(result)+`<div class="inline-actions muted"><span><strong>${result.data.length}</strong> ${matchWord} on ${esc(selected)}${isToday?' · '+live+' live':''}</span><span>${esc(cfg.name)}</span></div><div class="match-grid section-space">${result.data.length?result.data.map(card).join(''):'<div class="no-data"><h2>No matches on this date</h2><p>The provider returned no '+esc(cfg.name)+' fixtures for '+esc(selected)+'. Choose another date.</p></div>'}</div>`;
        if(isToday&&q('#watch').checked)timer=setTimeout(update,result.auto_refresh_seconds*1000);
      }catch(e){if(token===sequence&&cfg.isCurrent()){q('#refresh-status').textContent='Refresh failed';q('#fixtures').innerHTML=`<div class="no-data"><h2>Provider unavailable</h2><p>${esc(e.message)} Try Refresh matches later.</p></div>`;}}
      finally{loading=false;if(token===sequence&&q('#refresh'))q('#refresh').disabled=false;}
    };
    document.querySelectorAll('[data-shift]').forEach(b=>b.onclick=()=>{const d=new Date(cfg.today+'T12:00:00Z');d.setUTCDate(d.getUTCDate()+Number(b.dataset.shift));selectedDate=d.toISOString().slice(0,10);q('#selected-date').textContent=selectedDate;update();});
    q('#refresh').onclick=update;q('#watch').onchange=()=>{clearTimeout(timer);if(q('#watch').checked&&!q('#watch').disabled)update();};await update();
  }
  return {render,cleanup};
})();
