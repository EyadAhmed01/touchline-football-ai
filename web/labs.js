'use strict';
window.Labs=(()=>{
  const q=s=>document.querySelector(s),esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const formations={
    '4-3-3':{width:8,midfield:8,rest:7,press:8,box:6,shape:'4-3-3',note:'Natural width and a three-player midfield; the single pivot needs protection.'},
    '4-2-3-1':{width:7,midfield:8,rest:8,press:7,box:7,shape:'4-2-3-1',note:'A stable double pivot with a clear player between the lines.'},
    '3-4-2-1':{width:8,midfield:7,rest:8,press:7,box:8,shape:'3-4-2-1',note:'Wing-backs provide width while two attacking midfielders occupy half-spaces.'},
    '4-4-2':{width:8,midfield:6,rest:7,press:7,box:8,shape:'4-4-2',note:'Two forwards threaten the box; central midfield can be outnumbered.'},
    '3-5-2':{width:6,midfield:9,rest:8,press:6,box:8,shape:'3-5-2',note:'Central superiority and two forwards, with width dependent on wing-backs.'}
  };
  const styles={Balanced:{width:0,midfield:0,rest:0,press:0,box:0},Possession:{width:1,midfield:2,rest:1,press:0,box:-1},Direct:{width:0,midfield:-1,rest:0,press:-1,box:2},Counter:{width:0,midfield:-1,rest:2,press:-1,box:2},'High press':{width:0,midfield:1,rest:-2,press:3,box:1},'Low block':{width:-1,midfield:0,rest:3,press:-3,box:-1}};
  const coords={
    '4-3-3':[[50,90],[18,72],[40,75],[60,75],[82,72],[50,56],[30,48],[70,48],[18,22],[50,15],[82,22]],
    '4-2-3-1':[[50,90],[18,72],[40,75],[60,75],[82,72],[38,55],[62,55],[20,34],[50,31],[80,34],[50,14]],
    '3-4-2-1':[[50,90],[28,73],[50,76],[72,73],[12,50],[38,53],[62,53],[88,50],[35,31],[65,31],[50,13]],
    '4-4-2':[[50,90],[18,72],[40,75],[60,75],[82,72],[18,48],[40,52],[60,52],[82,48],[38,18],[62,18]],
    '3-5-2':[[50,90],[28,73],[50,76],[72,73],[12,48],[34,52],[50,43],[66,52],[88,48],[38,16],[62,16]]
  };
  const clamp=n=>Math.max(0,Math.min(100,Math.round(n)));
  function profile(formation,style){const f=formations[formation],s=styles[style];return Object.fromEntries(['width','midfield','rest','press','box'].map(k=>[k,f[k]+s[k]]));}
  function matchup(ownF,ownS,oppF,oppS){const a=profile(ownF,ownS),b=profile(oppF,oppS);return {
    'Wide progression':clamp(50+(a.width-b.width)*7+(a.midfield-b.press)*2),
    'Central control':clamp(50+(a.midfield-b.midfield)*8),
    'Press resistance':clamp(50+(a.midfield+a.rest-b.press*1.6)*5),
    'Transition protection':clamp(50+(a.rest-b.box)*7-(ownS==='High press'?8:0)),
    'Box occupation':clamp(50+(a.box-b.rest)*7+(a.width-b.width)*2)
  };}
  function recommendations(ownF,ownS,oppF,oppS,scores){const r=[];
    if(oppF.startsWith('3-'))r.push('Pin the opponent wing-backs and attack the channels outside the three centre-backs. Keep cover behind both wide players.');
    if(oppF==='4-4-2')r.push('Use a third central midfielder or an inverting full-back to create a central overload, then switch beyond the compact midfield line.');
    if(oppS==='High press')r.push('Build with a spare player, position an outlet beyond the first line and use third-player combinations. Avoid repeated forced passes through the centre.');
    if(oppS==='Low block')r.push('Circulate patiently, hold width and prioritise cut-backs over hopeful crosses. Keep at least three players protecting the counter.');
    if(oppS==='Counter')r.push('Secure rest defence before committing both full-backs or wing-backs, and counter-press immediately after central losses.');
    if(scores['Central control']<45)r.push('Central control is the weakest modeled area. Add a midfielder, invert a full-back or bypass the overload with earlier diagonal passes.');
    if(scores['Transition protection']<45)r.push('The setup is exposed in transition. Stagger the midfield, keep the far-side defender narrow and reduce simultaneous forward runs.');
    if(scores['Box occupation']<45)r.push('Box occupation is limited. Add a weak-side runner and time one midfielder’s arrival instead of placing every attacker on the last line.');
    if(!r.length)r.push('The matchup is balanced in this rule model. Preserve spacing, vary the pressing trigger and adjust after observing how the opponent defends the half-spaces.');
    return r.slice(0,4);
  }
  function pitch(formation,label){return `<div><h3>${esc(label)} · ${esc(formation)}</h3><div class="mini-pitch">${coords[formation].map((p,i)=>`<span style="left:${p[0]}%;top:${p[1]}%">${i+1}</span>`).join('')}</div></div>`;}
  function renderTactics(){
    q('#content').innerHTML=`<div class="hero"><div><span class="eyebrow">TACTICS LAB / HYPOTHESIS ENGINE</span><h2>Test a structure against an opponent.</h2><p>Compare spatial trade-offs and receive an auditable game-plan hypothesis.</p></div><span class="badge">NO RESULT PREDICTION</span></div><div class="panel"><div class="lab-controls"><label>YOUR FORMATION<select id="own-f">${Object.keys(formations).map(x=>`<option>${x}</option>`).join('')}</select></label><label>YOUR APPROACH<select id="own-s">${Object.keys(styles).map(x=>`<option>${x}</option>`).join('')}</select></label><label>OPPONENT FORMATION<select id="opp-f">${Object.keys(formations).map(x=>`<option>${x}</option>`).join('')}</select></label><label>OPPONENT APPROACH<select id="opp-s">${Object.keys(styles).map(x=>`<option>${x}</option>`).join('')}</select></label><button class="primary" id="run-tactic">Analyze matchup</button></div><p class="muted">This is a deterministic coaching sandbox. Scores measure its stated formation/style assumptions, not win probability or validated match performance.</p></div><div id="tactic-output" class="section-space"></div>`;
    q('#opp-f').value='4-2-3-1';q('#opp-s').value='High press';
    const run=()=>{const of=q('#own-f').value,os=q('#own-s').value,pf=q('#opp-f').value,ps=q('#opp-s').value,s=matchup(of,os,pf,ps),recs=recommendations(of,os,pf,ps,s);const candidates=Object.keys(styles).map(style=>{const m=matchup(of,style,pf,ps);return {style,score:Math.round(Object.values(m).reduce((a,b)=>a+b,0)/5)};}).sort((a,b)=>b.score-a.score);
      q('#tactic-output').innerHTML=`<div class="pitch-grid">${pitch(of,'Your structure')}${pitch(pf,'Opponent')}</div><div class="grid section-space"><div class="panel"><h2>Matchup map</h2>${Object.entries(s).map(([k,v])=>`<div class="axis"><label>${esc(k)}<strong>${v}/100</strong></label><div><i style="width:${v}%"></i></div></div>`).join('')}<p class="muted">50 is neutral within this rule set. Values compare structural attributes only.</p></div><div class="panel"><h2>Recommended approach</h2><p><strong>${esc(candidates[0].style)}</strong> scores highest for ${esc(of)} against ${esc(pf+' / '+ps)} in this sandbox.</p><ol class="recommendations">${recs.map(x=>`<li>${esc(x)}</li>`).join('')}</ol></div></div><div class="panel section-space"><h2>Approach comparison</h2><div class="approach-list">${candidates.map((x,i)=>`<div><span>${i+1}. ${esc(x.style)}</span><strong>${x.score}/100</strong></div>`).join('')}</div><details><summary>Model assumptions</summary><p>${esc(formations[of].note)} ${esc(formations[pf].note)}</p><p>Formation and style attributes are expert-authored design assumptions. The model has no player quality, fatigue, score state, opponent personnel, set pieces or tracking data.</p></details></div>`;};q('#run-tactic').onclick=run;run();
  }
  const scoutRoles={
    'Goal threat':{xg:.40,goals:.25,threat:.20,points:.15},
    'Creator':{xa:.40,assists:.25,creativity:.25,xgi:.10},
    'All-round attacker':{xgi:.35,points:.25,influence:.20,threat:.20}
  };
  const statusNames={a:'Available',d:'Doubtful',i:'Injured',s:'Suspended',u:'Unavailable',n:'Not available'};
  const fmt=(v,d=2)=>v===null||v===undefined?'—':Number(v).toFixed(d).replace(/\.00$/,'');
  function standardize(rows,features){
    const stats={};
    features.forEach(k=>{const values=rows.map(r=>r.rates[k]).filter(Number.isFinite),mean=values.reduce((a,b)=>a+b,0)/(values.length||1),variance=values.reduce((a,b)=>a+(b-mean)**2,0)/(values.length||1);stats[k]={mean,sd:Math.sqrt(variance)||1};});
    return stats;
  }
  function sourceStrip(payload){const source=payload.sources?.[0]||{};return `<div class="source-strip ${payload.stale?'stale':''}"><div class="source-head"><strong>${payload.stale?'Cached player data':'Current player data'} · ${esc(payload.provider_name)}</strong><span>Retrieved ${esc(new Date(payload.fetched_at).toLocaleString())}</span></div><a href="${esc(source.source_url)}" target="_blank" rel="noreferrer">Open provider record</a><details><summary>Coverage and limitations</summary><p>${esc(payload.coverage)}</p><ul>${(payload.limitations||[]).map(x=>`<li>${esc(x)}</li>`).join('')}</ul></details></div>`;}
  function playerReport(p,role,score){const t=p.totals,r=p.rates,status=statusNames[p.status]||p.status||'Unknown';return `<div class="panel report-card"><div class="report-head"><div><span class="eyebrow">SOURCE-GROUNDED PLAYER CARD</span><h2>${esc(p.name)}</h2><p>${esc(p.team)} · ${esc(p.position)} · ${p.minutes} minutes</p></div><span class="pill">${esc(status)}</span></div><p><strong>${esc(role)} fit: ${Math.round(score)}</strong> within the selected Premier League cohort. This relative score is calculated from the per-90 provider fields shown below; it is not a transfer verdict or performance forecast.</p><div class="evidence-grid"><div><span>Goals / 90</span><strong>${fmt(r.goals)}</strong></div><div><span>Assists / 90</span><strong>${fmt(r.assists)}</strong></div><div><span>xG / 90</span><strong>${fmt(r.xg)}</strong></div><div><span>xA / 90</span><strong>${fmt(r.xa)}</strong></div><div><span>Total goals</span><strong>${fmt(t.goals,0)}</strong></div><div><span>Total assists</span><strong>${fmt(t.assists,0)}</strong></div><div><span>Form</span><strong>${fmt(p.form)}</strong></div><div><span>FPL price</span><strong>£${fmt(p.price,1)}m</strong></div><div><span>Selected</span><strong>${fmt(p.selected_by_percent,1)}%</strong></div></div>${p.news?`<p class="availability"><strong>Provider availability note:</strong> ${esc(p.news)}</p>`:''}<p class="muted">Fantasy Premier League fields are used exactly as supplied. Availability text is provider information and may change.</p></div>`;}
  async function renderScout(){
    q('#content').innerHTML='<div class="no-data"><h2>Loading current players…</h2><p>Connecting to the official Fantasy Premier League public feed.</p></div>';
    const response=await fetch('/api/scout/players');let payload;
    try{payload=await response.json();}catch{throw new Error('The player provider returned an unreadable response.');}
    if(!response.ok)throw new Error(payload.error||'Current player data is unavailable.');
    const all=payload.data||[];if(!all.length)throw new Error('The player provider returned no player records.');
    const teams=[...new Set(all.map(p=>p.team))].sort(),positions=[...new Set(all.map(p=>p.position))].sort();
    q('#content').innerHTML=`<div class="hero"><div><span class="eyebrow">SCOUT LAB / CURRENT PROVIDER DATA</span><h2>Rank and compare Premier League players.</h2><p>Every card is calculated from current Fantasy Premier League records with visible filters and scoring weights.</p></div><span class="badge">${all.length} PLAYERS</span></div>${sourceStrip(payload)}<div class="panel"><div class="lab-controls"><label>ROLE MODEL<select id="scout-role">${Object.keys(scoutRoles).map(x=>`<option>${x}</option>`).join('')}</select></label><label>POSITION<select id="scout-position"><option value="">All positions</option>${positions.map(x=>`<option>${esc(x)}</option>`).join('')}</select></label><label>CLUB<select id="scout-team"><option value="">All clubs</option>${teams.map(x=>`<option>${esc(x)}</option>`).join('')}</select></label><label>MINIMUM MINUTES<input id="scout-minutes" type="number" min="0" step="90" value="180"></label><label>PLAYER SEARCH<input id="scout-search" type="search" placeholder="Name"></label><button class="primary" id="run-scout">Update ranking</button></div><p class="muted">Fit scores are relative z-scores within the filtered cohort. Low-minute players can produce unstable per-90 values, so the default minimum is 180 minutes.</p></div><div id="scout-output" class="section-space"></div>`;
    const run=()=>{const role=q('#scout-role').value,weights=scoutRoles[role],features=Object.keys(weights),position=q('#scout-position').value,team=q('#scout-team').value,minMinutes=Math.max(0,Number(q('#scout-minutes').value)||0),search=q('#scout-search').value.trim().toLowerCase();let rows=all.filter(p=>(!position||p.position===position)&&(!team||p.team===team)&&p.minutes>=minMinutes&&features.every(k=>Number.isFinite(p.rates[k])));const stats=standardize(rows,features);rows=rows.map(p=>({...p,fit:features.reduce((sum,k)=>sum+weights[k]*(p.rates[k]-stats[k].mean)/stats[k].sd,0)})).sort((a,b)=>b.fit-a.fit);const spread=Math.max(1,...rows.map(x=>Math.abs(x.fit)));rows.forEach((x,i)=>{x.fitScore=Math.round(50+45*x.fit/spread);x.rank=i+1;});const shown=rows.filter(p=>!search||p.name.toLowerCase().includes(search)||p.team.toLowerCase().includes(search)).slice(0,75);
      q('#scout-output').innerHTML=rows.length?`<div class="panel"><div class="panel-top"><div><h2>${esc(role)} ranking</h2><p>${rows.length} eligible players · showing ${shown.length}</p></div><span class="pill">RELATIVE COHORT SCORE</span></div>${shown.length?`<div class="table-wrap"><table><thead><tr><th>#</th><th>Player</th><th>Club</th><th>Pos</th><th>Minutes</th><th>Goals</th><th>Assists</th><th>xG</th><th>xA</th><th>Fit</th></tr></thead><tbody>${shown.map(p=>`<tr><td>${p.rank}</td><td><button class="player-link" data-player="${esc(p.id)}">${esc(p.name)}</button></td><td>${esc(p.team)}</td><td>${esc(p.position)}</td><td>${p.minutes}</td><td>${fmt(p.totals.goals,0)}</td><td>${fmt(p.totals.assists,0)}</td><td>${fmt(p.totals.xg)}</td><td>${fmt(p.totals.xa)}</td><td><strong>${p.fitScore}</strong></td></tr>`).join('')}</tbody></table></div>`:'<div class="empty">No players match the search.</div>'}<details><summary>Scoring weights</summary><p>${Object.entries(weights).map(([k,v])=>`${esc(k)} ${Math.round(v*100)}%`).join(' · ')}. Each per-90 feature is standardized across the eligible filtered cohort before weighting.</p></details></div><div id="player-report" class="section-space"></div>`:`<div class="no-data"><h2>No eligible players</h2><p>Reduce the minimum minutes or change the club and position filters.</p></div>`;
      document.querySelectorAll('[data-player]').forEach(button=>button.onclick=()=>{const p=rows.find(x=>x.id===button.dataset.player);q('#player-report').innerHTML=playerReport(p,role,p.fitScore);q('#player-report').scrollIntoView({behavior:'smooth',block:'start'});});
    };
    q('#run-scout').onclick=run;q('#scout-search').oninput=run;q('#scout-position').onchange=run;q('#scout-team').onchange=run;q('#scout-role').onchange=run;run();
  }
  return {renderTactics,renderScout};
})();
