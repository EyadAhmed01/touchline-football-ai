/* Current data workspace. All requests are made through the local provider gateway. */
window.LiveUI = (() => {
  const q = s => document.querySelector(s);
  const esc = v => String(v ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const n = (v,d=0) => v == null ? '—' : Number(v).toFixed(d);
  const table = (headers,rows) => `<div class="table-wrap"><table><thead><tr>${headers.map(h=>`<th>${esc(h)}</th>`).join('')}</tr></thead><tbody>${rows.map(r=>`<tr>${r.map(c=>`<td>${c ?? '—'}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
  const stamp = value => {if(!value)return 'Not supplied';const date=new Date(value);return Number.isNaN(date.getTime())?esc(value):date.toLocaleString('en-GB',{timeZone:'Africa/Cairo',dateStyle:'medium',timeStyle:'short'})+' Cairo';};
  const score = v => v == null ? '–' : esc(v);
  const hero = (k,title,subtitle,badge) => `<div class="hero"><div><span class="eyebrow">${esc(k)}</span><h2>${esc(title)}</h2><p>${esc(subtitle)}</p></div><span class="badge">${esc(badge)}</span></div>`;
  let cfg, timer, sequence=0, pool=[], selectedPlayer='', playerPage=1;
  const state={selectedMatch:'',selectedProvider:'auto'};
  const common=()=>({scope:cfg.scope,league:cfg.league,season:cfg.season,provider:cfg.provider});
  async function call(path,params={}) {
    const response=await fetch('/api/'+path+'?'+new URLSearchParams({...common(),...params}));
    const data=await response.json();if(!response.ok){const error=Error(data.error||'Data unavailable');error.code=data.code;throw error;}return data;
  }
  function cleanup(){clearTimeout(timer);sequence++;}
  function on(selector,handler){const node=q(selector);if(node)node.onclick=handler;}
  function empty(message){return `<div class="no-data"><h2>Data availability</h2><p>${esc(message)}</p></div>`;}
  function provenance(result){return `<div class="source-strip ${result.stale?'stale':''}"><div class="source-head"><strong>${result.stale?'⚠ Cached · provider unavailable':'◌ '+esc(result.provider_name)}</strong><span>Retrieved ${stamp(result.fetched_at)}</span></div>${result.connection_notice?'<div class="text-warn">'+esc(result.connection_notice)+'</div>':''}<div>${esc(result.coverage||'Real provider data; coverage may vary.')}</div><details><summary>Freshness, sources & limits</summary><ul>${(result.limitations||[]).map(l=>`<li>${esc(l)}</li>`).join('')}${(result.sources||[]).map(s=>`<li><a href="${esc(s.source_url)}" target="_blank" rel="noreferrer">Provider response ↗</a> · retrieved ${stamp(s.fetched_at)} · ${s.age_seconds}s old${s.stale?' · STALE':''}${s.error?' · '+esc(s.error.message):''}</li>`).join('')}</ul><p>Retrieval time is not the provider’s last observation time. Refresh does not guarantee new records.</p></details></div>`;}
  function fixtureCard(r){return `<button class="fixture-card" data-fixture="${esc(r.id)}" data-provider="${esc(r.provider||'auto')}"><div class="fixture-top"><span>${esc(r.round||'Fixture')} · ${esc(r.provider||'')}</span><span class="${r.is_live?'live-tag':''}">${r.is_live?'● ':''}${esc(r.status_text)}${r.elapsed!=null?' · '+n(r.elapsed)+'′':''}</span></div><div class="fixture-team"><span>${esc(r.home.name)}</span><strong>${score(r.home_score)}</strong></div><div class="fixture-team"><span>${esc(r.away.name)}</span><strong>${score(r.away_score)}</strong></div><div class="fixture-bottom"><span>${stamp(r.kickoff)}</span><span>Match details ↗</span></div></button>`;}
  function bindFixtures(provider){document.querySelectorAll('[data-fixture]').forEach(b=>b.onclick=()=>{state.selectedMatch=b.dataset.fixture;state.selectedProvider=b.dataset.provider||provider;cfg.onPage('tactics',state.selectedMatch);});}

  async function matches(){
    const token=sequence;
    q('#content').innerHTML=hero(cfg.scope==='egypt'?'EGYPT / الدوري المصري الممتاز':'WORLD / MATCH CENTRE','Follow the game, with its source.','Fixtures, score updates and match details in one place. Times are shown in Cairo.','FREE DATA ONLY')+`<div class="toolbar"><label>MATCH DATE<input id="match-date" type="date" value="${esc(cfg.today)}"></label><button class="outline" data-date-shift="-1">Yesterday</button><button class="primary" data-date-shift="0">Today</button><button class="outline" data-date-shift="1">Tomorrow</button><button class="outline" id="refresh-fixtures">Refresh matches ↻</button><label class="watch-label"><input id="watch" type="checkbox" checked> Auto refresh while this page is visible</label><span id="refresh-status" class="muted"></span></div><div id="fixtures-data"></div>`;
    let loading=false;
    const update=async()=>{
      if(loading||token!==sequence||!cfg.isCurrent())return;if(document.hidden){timer=setTimeout(update,60000);return;}loading=true;clearTimeout(timer);
      q('#refresh-fixtures').disabled=true;
      try{
        const result=await call('live/fixtures',{date:q('#match-date').value});
        if(token!==sequence||!cfg.isCurrent())return;
        const live=result.data.filter(r=>r.is_live).length;
        const selected=result.selected_date||q('#match-date').value,isToday=selected===cfg.today;
        const freshness=isToday?(result.live_capable?'Today’s status feed refreshes every 90 seconds within the free daily budget':'This provider does not guarantee a live-status field'):'Historical/future date; live polling is disabled.';
        q('#fixtures-data').innerHTML=provenance(result)+`<div class="inline-actions muted"><span>${result.data.length} matches on ${esc(selected)}${isToday?' · '+live+' provider-confirmed live':''}</span><span>${freshness}</span></div><div class="match-grid section-space">${result.data.length?result.data.map(fixtureCard).join(''):empty('No matches were returned for this date. Choose Yesterday, Today, Tomorrow or another calendar date.')}</div>`;
        bindFixtures(result.provider);q('#refresh-status').textContent='Next refresh: '+result.auto_refresh_seconds+'s';
        if(q('#watch').checked)timer=setTimeout(()=>{if(!document.hidden)update();else timer=setTimeout(update,result.auto_refresh_seconds*1000);},result.auto_refresh_seconds*1000);
      }catch(e){if(token===sequence){q('#fixtures-data').innerHTML=empty(e.message);q('#refresh-status').textContent='Automatic refresh paused after provider error.';}}
      finally{loading=false;if(token===sequence&&q('#refresh-fixtures'))q('#refresh-fixtures').disabled=false;}
    };
    on('#refresh-fixtures',update);document.querySelectorAll('[data-date-shift]').forEach(button=>button.onclick=()=>{const d=new Date(cfg.today+'T12:00:00Z');d.setUTCDate(d.getUTCDate()+Number(button.dataset.dateShift));q('#match-date').value=d.toISOString().slice(0,10);update();});
    q('#match-date').onchange=update;q('#watch').onchange=()=>{clearTimeout(timer);if(q('#watch').checked)update();};await update();
  }

  async function standings(){
    const token=sequence;
    const result=await call('live/standings');if(token!==sequence||!cfg.isCurrent())return;
    q('#content').innerHTML=hero('LEAGUE / TABLE',cfg.scope==='egypt'?'Egyptian Premier League':'The league picture.','Provider tables retain their groups and update timestamps.','SEASON '+cfg.season+'/'+String(cfg.season+1).slice(2))+provenance(result)+`<div class="panel"><h2>Standings · ${result.data.length} rows returned</h2><p class="muted">${esc(result.coverage)} A partial table is not a full-league ranking.</p>${result.data.length?table(['#','Club','P','W','D','L','GF','GA','GD','Pts','Form','Group','Provider updated'],result.data.map(r=>[n(r.rank),esc(r.team),n(r.played),n(r.won),n(r.draw),n(r.lost),n(r.gf),n(r.ga),n(r.gd),`<strong>${n(r.points)}</strong>`,`<span class="form-dots">${esc(r.form||'—')}</span>`,esc(r.group||'—'),esc(r.updated_at||'Not supplied')])):empty('The provider has no table records for this league-season.')}</div>`;
  }

  async function clubs(){
    const token=sequence;
    const result=await call('live/teams');if(token!==sequence||!cfg.isCurrent())return;
    q('#content').innerHTML=hero('CLUBS / RECRUITMENT CONTEXT','Know the clubs. Trace the moves.','League-scoped clubs and provider-reported transfer history.','REAL API DATA')+provenance(result)+`<div class="panel"><h2>Clubs in this feed</h2>${table(['Club','Venue','Founded'],result.data.map(r=>[esc(r.name),esc(r.venue||'Not supplied'),n(r.founded)]))}</div><div class="panel section-space"><h2>Transfer history</h2><p class="muted">Uses the server data connection. Historical reported moves; no invented fees or availability estimates.</p><div class="toolbar"><label>LEAGUE CLUB<select id="transfer-team">${result.data.filter(t=>t.api_id||result.provider==='api-football').map(t=>`<option value="${esc(t.api_id||t.id)}">${esc(t.name)}</option>`).join('')||'<option value="">Sync recent match players to map clubs</option>'}</select></label><button class="primary" id="load-transfers">Load transfer history</button></div><div id="transfer-data"></div></div>`;
    on('#load-transfers',async()=>{if(!q('#transfer-team').value){q('#transfer-data').innerHTML=empty('Sync recent match players in Recruitment lab to link current league clubs to transfer-history records.');return;}try{const d=await call('live/transfers',{team:q('#transfer-team').value});if(token!==sequence||!cfg.isCurrent())return;const recent=d.data.slice(0,100);q('#transfer-data').innerHTML=provenance(d)+(recent.length?`<p class="muted">Showing the newest ${recent.length} of ${d.data.length} provider records.</p>`+table(['Player','Date','From','To','Reported type / fee'],recent.map(t=>[esc(t.player),esc(t.date),esc(t.from),esc(t.to),esc(t.type||'Not supplied')])):empty('No transfer records returned.'));}catch(e){if(token===sequence&&cfg.isCurrent())q('#transfer-data').innerHTML=empty(e.message);}});
  }

  async function detail(){
    const token=sequence;
    if(!state.selectedMatch){q('#content').innerHTML=empty('Choose a match from the Match centre to inspect its API statistics.');q('#content').innerHTML+='<button class="primary section-space" id="open-matches">Open Match centre ↗</button>';on('#open-matches',()=>cfg.onPage('live'));return;}
    const result=await call('live/match',{id:state.selectedMatch,provider:state.selectedProvider||cfg.provider});if(token!==sequence||!cfg.isCurrent())return;
    const d=result.data,r=d.fixture;
    const stats={};for(const team of d.statistics||[]){for(const s of team.statistics||[]){if(!stats[s.type])stats[s.type]=[];stats[s.type].push({team:team.team.name,value:s.value});}}
    const events=(d.events||[]).map(e=>[esc(e.time?.elapsed==null?'—':e.time.elapsed+'′'+(e.time.extra?' +'+e.time.extra:'')),esc(e.team?.name),esc(e.player?.name),esc(e.type),esc(e.detail)]);
    const goals=r.goals||[];
    const claims=Object.entries(stats).filter(([k])=>['Total Shots','Shots on Goal','Ball Possession','Passes accurate','Total passes','expected_goals'].includes(k)).map(([k,values])=>`<div class="insight"><p>${values.map(v=>`${esc(v.team)}: ${esc(v.value??'not supplied')}`).join(' · ')} — ${esc(k)}.</p><small>Fixture ${esc(r.id)} · provider match statistic · retrieved ${stamp(result.fetched_at)}</small></div>`).join('');
    const participants=(d.players||[]).flatMap(t=>(t.players||[]).filter(p=>Number(p.statistics?.[0]?.games?.minutes)>0).map(p=>{const s=p.statistics?.[0]||{};return [esc(t.team?.name),esc(p.player?.name),n(s.games?.minutes),n(s.games?.rating,2),n(s.goals?.total),n(s.goals?.assists),n(s.shots?.total)];}));
    q('#content').innerHTML=`<div class="inline-actions"><button class="outline" id="back-matches">← Match centre</button><button class="outline" id="refresh-detail">Refresh details ↻</button></div><div class="score-hero section-space"><span class="eyebrow">${esc(r.status_text)}${r.elapsed!=null?' · '+r.elapsed+'′':''}</span><h2>${esc(r.home.name)} vs ${esc(r.away.name)}</h2><div class="score">${score(r.home_score)} : ${score(r.away_score)}</div><p class="muted">${stamp(r.kickoff)} · ${esc(r.venue||'Venue not supplied')}</p></div>${provenance(result)}<div class="grid"><div class="panel"><h2>Match statistics</h2>${Object.keys(stats).length?Object.entries(stats).map(([k,values])=>`<div class="compare-bar"><strong>${esc(values.find(v=>v.team===r.home.name)?.value??'—')}</strong><span>${esc(k)}</span><strong>${esc(values.find(v=>v.team===r.away.name)?.value??'—')}</strong></div>`).join(''):'<p class="muted">This free source does not supply detailed match statistics. Scores do not imply possession, xG, pass maps or tactical shape.</p>'}</div><div class="panel"><h2>Grounded match observations</h2>${claims||'<p class="muted">No statistical narrative is generated because the provider supplied no detailed observations.</p>'}${(d.unavailable||[]).map(x=>`<div class="insight"><p>${esc(x)}</p></div>`).join('')}</div></div>${participants.length?`<div class="panel section-space"><h2>Player match observations</h2><p class="muted">Provider-reported participants with recorded minutes; also available as a labeled sample in Recruitment lab.</p>${table(['Club','Player','Minutes','Rating','Goals','Assists','Shots'],participants)}</div>`:''}<div class="panel section-space"><h2>Match timeline</h2>${events.length?table(['Minute','Club','Player','Event','Detail'],events):goals.length?table(['Minute','Scorer','Score'],goals.map(g=>[n(g.matchMinute),esc(g.goalGetterName),`${score(g.scoreTeam1)} : ${score(g.scoreTeam2)}`])):'<p class="muted">No event timeline supplied.</p>'}</div>${(d.lineups||[]).length?`<div class="two section-space">${d.lineups.map(l=>`<div class="panel"><h2>${esc(l.team?.name)}</h2><p class="muted">${esc(l.formation||'Formation not supplied')} · ${esc(l.coach?.name||'')}</p>${table(['#','Starter','Position'],(l.startXI||[]).map(x=>[esc(x.player?.number),esc(x.player?.name),esc(x.player?.pos)]))}</div>`).join('')}</div>`:''}`;
    on('#back-matches',()=>cfg.onPage('live'));on('#refresh-detail',()=>cfg.onPage('tactics',state.selectedMatch));
  }

  function cohortNote(info){const label=info.basis==='observed_matches'?`${info.loaded_player_team_rows} player-team records · ${info.sample_match_ids.length} observed matches · PARTIAL MATCH SAMPLE`:`${info.loaded_player_team_rows} player-team records loaded · ${info.loaded_league_pages.length}/${info.total_league_pages??'?'} league pages · ${info.complete?'All league pages loaded':'PARTIAL COHORT'}`;return `<div class="cohort-note">${label}<br>${esc(info.note)}${info.oldest_fetched_at?'<br>Oldest record retrieval: '+stamp(info.oldest_fetched_at):''}</div>`;}
  async function getPool(){const token=sequence,data=await call('live/cohort');if(token===sequence)pool=data.data;return data;}
  async function recruitment(){
    const token=sequence;
    const [initialData,availability]=await Promise.all([getPool(),call('live/coverage')]);let data=initialData;if(token!==sequence||!cfg.isCurrent())return;
    const seasonControls=availability.player_statistics?'<label>LOAD LEAGUE PAGE<input id="player-page" type="number" min="1" max="100" value="1"></label><button class="outline" id="load-players">Load / refresh player page</button><button class="outline" id="sync-players">Load next 5 missing pages</button><span class="muted">One provider request per uncached page · 20 players/page</span>':'<span class="muted">Full-season player pages are unavailable for this league-season on the free plan. Match samples remain available.</span>';
    q('#content').innerHTML=hero('CURRENT DATA / RECRUITMENT LAB','Discover a profile. Compare observed output.','Real season data or explicitly labeled match observations. Missing measures stay unavailable.','SEASON '+cfg.season)+`<div class="panel"><div class="toolbar"><button class="primary" id="sync-match-players">Sync live & recent match players ↻</button>${seasonControls}</div><div id="player-source"></div><div id="cohort-info">${cohortNote(data.cohort)}</div><div class="toolbar"><label>PROFILE<select id="live-profile"><option>Creator</option><option>Goal threat</option><option>Ball winner</option><option>Balanced</option></select></label><label>SIMILAR TO<select id="live-target"><option value="">Profile ranking</option></select></label><label>POSITION<select id="live-position"><option value="">All positions</option></select></label><label>EXCLUDE CLUB<select id="live-exclude"><option value="">No exclusion</option></select></label><label>MIN. MINUTES<input id="live-minutes" type="number" min="0" value="90"></label><button class="primary" id="live-rank">Build shortlist ↗</button></div><div class="toolbar"><label>SEARCH LOADED PLAYERS<input type="search" id="player-search" placeholder="Name or club"></label></div><div id="live-rank-results"></div></div>`;
    const fill=()=>{const eligible=pool.filter(p=>Number(p.minutes)>0),unique=new Map(eligible.map(p=>[p.id,p]));q('#live-target').innerHTML='<option value="">Profile ranking</option>'+[...unique.values()].map(p=>`<option value="${esc(p.id)}">${esc(p.name)} · ${esc(p.team)}</option>`).join('');q('#live-position').innerHTML='<option value="">All positions</option>'+[...new Set(eligible.map(p=>p.position))].sort().map(p=>`<option>${esc(p)}</option>`).join('');const teams=new Map(eligible.map(p=>[p.team_id,p.team]));q('#live-exclude').innerHTML='<option value="">No exclusion</option>'+[...teams].map(([id,name])=>`<option value="${esc(id)}">${esc(name)}</option>`).join('');};
    let ranked=[];
    const show=()=>{const term=q('#player-search').value.toLowerCase(),rows=ranked.filter(p=>(p.name+' '+p.team).toLowerCase().includes(term));q('#live-rank-results').innerHTML=rows.length?table(['Player / club','Position','Minutes','Fit z','Similarity','Goals /90','Assists /90','Evidence signals'],rows.map(r=>[`<button class="player-link" data-scout="${esc(r.id)}">${esc(r.name)} ↗</button><div class="muted">${esc(r.team)}</div>`,esc(r.position),n(r.minutes),n(r.fit,2),n(r.similarity,3),n(r.rates.goals,2),n(r.rates.assists,2),(r.reasons||[]).map(v=>`<span class="pill">${esc(v.metric.replaceAll('_',' '))} ${n(v.unit==='rating'?v.value:v.per90,2)} ${v.unit==='rating'?'rating':'/90'} · ${n(v.cohort_z,1)}z</span>`).join(' ')])):'<p class="muted">No eligible rows. Load player pages or lower the minutes threshold.</p>';document.querySelectorAll('[data-scout]').forEach(b=>b.onclick=()=>{selectedPlayer=b.dataset.scout;cfg.onPage('scout');});};
    const rank=async()=>{try{const result=await call('live/rank',{profile:q('#live-profile').value,target:q('#live-target').value,position:q('#live-position').value,exclude_team:q('#live-exclude').value,min_minutes:q('#live-minutes').value});if(token!==sequence||!cfg.isCurrent())return;ranked=result.data;q('#cohort-info').innerHTML=cohortNote(result.cohort)+`<p class="muted">Compared metrics: ${esc(result.features.join(', ')||'none')}. ${(result.excluded_missing_features||[]).length?'Missing metrics excluded: '+esc(result.excluded_missing_features.join(', '))+'.':''} Fit and similarity are relative scores, not probabilities or transfer-success forecasts.</p>`;show();}catch(e){if(token===sequence&&cfg.isCurrent())q('#live-rank-results').innerHTML=empty(e.message);}};
    on('#load-players',async()=>{q('#load-players').disabled=true;try{const result=await call('live/players',{page:q('#player-page').value});if(token!==sequence||!cfg.isCurrent())return;const refreshed=await getPool();if(token!==sequence||!cfg.isCurrent())return;q('#player-source').innerHTML=provenance(result);q('#cohort-info').innerHTML=cohortNote(refreshed.cohort);q('#player-page').value=Math.min(result.pagination.page+1,result.pagination.total_pages);fill();await rank();}catch(e){if(token===sequence&&cfg.isCurrent())q('#player-source').innerHTML=empty(e.message);}finally{if(token===sequence&&cfg.isCurrent()&&q('#load-players'))q('#load-players').disabled=false;}});
    on('#sync-players',async()=>{
      q('#sync-players').disabled=true;q('#load-players').disabled=true;
      try{
        for(let step=0;step<5;step++){
          data=await getPool();if(token!==sequence||!cfg.isCurrent())return;
          const info=data.cohort,total=info.total_league_pages||1;
          const next=Array.from({length:total},(_,i)=>i+1).find(p=>!info.loaded_league_pages.includes(p));
          if(next==null)break;
          q('#player-source').textContent='Loading league page '+next+' of '+(info.total_league_pages||'?')+'…';
          const loaded=await call('live/players',{page:next});if(token!==sequence||!cfg.isCurrent())return;
          q('#player-source').innerHTML=provenance(loaded);
          if(loaded.pagination.total_pages===1)break;
        }
      }catch(e){if(token===sequence&&cfg.isCurrent())q('#player-source').innerHTML=empty(e.message);}
      finally{
        if(token===sequence&&cfg.isCurrent()){
          data=await getPool();if(token!==sequence)return;q('#cohort-info').innerHTML=cohortNote(data.cohort);fill();await rank();
          q('#sync-players').disabled=false;q('#load-players').disabled=false;
        }
      }
    });
    on('#sync-match-players',async()=>{
      q('#sync-match-players').disabled=true;
      try{const result=await call('live/sync-matches',{limit:1});if(token!==sequence||!cfg.isCurrent())return;
        data=await getPool();if(token!==sequence)return;q('#player-source').innerHTML='<div class="source-strip">'+esc(result.note)+'<br>'+result.data.map(r=>`Fixture ${esc(r.fixture_id)} · ${r.player_rows} player records · retrieved ${stamp(r.fetched_at)}`).join('<br>')+(result.errors.length?'<br>'+esc(result.errors.map(x=>x.error).join('; ')):'')+'</div>';
        q('#cohort-info').innerHTML=cohortNote(data.cohort);fill();q('#live-minutes').value=60;q('#live-profile').value='Balanced';await rank();
      }catch(e){if(token===sequence)q('#player-source').innerHTML=empty(e.message);}
      finally{if(token===sequence&&q('#sync-match-players'))q('#sync-match-players').disabled=false;}
    });
    fill();if(data.cohort.basis==='observed_matches'){q('#live-minutes').value=60;q('#live-profile').value='Balanced';}on('#live-rank',rank);q('#player-search').oninput=show;
    if(pool.some(p=>Number(p.minutes)>0))await rank();else q('#live-rank-results').innerHTML=empty('Sync live/recent match players for a labeled current-match sample.');
  }

  async function scout(){
    const token=sequence;
    const data=await getPool();if(token!==sequence||!cfg.isCurrent())return;
    const observed=pool.filter(p=>Number(p.minutes)>0);
    if(!observed.length){q('#content').innerHTML=empty('Sync current match observations in Recruitment lab first, or load permitted season statistics.')+'<button id="recruit-cta" class="outline section-space">Open Recruitment lab ↗</button>';on('#recruit-cta',()=>cfg.onPage('recruit'));return;}
    const unique=[...new Map(observed.map(p=>[p.id,p])).values()];if(!unique.some(p=>p.id===selectedPlayer))selectedPlayer=unique[0].id;
    q('#content').innerHTML=`<div class="toolbar"><label>PLAYER<select id="live-scout-player">${unique.map(p=>`<option value="${esc(p.id)}">${esc(p.name)} · ${esc(p.team)}</option>`).join('')}</select></label><button class="primary" id="export-live-report">Export evidence JSON ↓</button></div>${cohortNote(data.cohort)}<div id="live-report"></div>`;q('#live-scout-player').value=selectedPlayer;let report;
    const update=async()=>{const id=q('#live-scout-player').value;try{const r=await call('live/report',{id});if(token!==sequence||!cfg.isCurrent()||q('#live-scout-player').value!==id)return;report=r;selectedPlayer=id;q('#live-report').innerHTML=`<div class="panel"><span class="eyebrow">${esc(cfg.scope.toUpperCase())} / SEASON ${cfg.season} DOSSIER</span><h2>${esc(r.player.name)}</h2><p class="muted">${esc(r.player.team)} · ${esc(r.player.position)} · season ${r.season}/${String(r.season+1).slice(2)}</p><p class="muted">${esc(r.method)}</p>${r.claims.map(c=>`<div class="report-claim"><p>${esc(c.text)}</p><div class="evidence">${esc(JSON.stringify(c.evidence))}</div></div>`).join('')}<h3>Interpretation limits</h3><ul class="muted">${r.limitations.map(l=>`<li>${esc(l)}</li>`).join('')}</ul></div>`;}catch(e){if(token===sequence&&cfg.isCurrent())q('#live-report').innerHTML=empty(e.message);}};
    q('#live-scout-player').onchange=update;on('#export-live-report',()=>{if(!report)return;const url=URL.createObjectURL(new Blob([JSON.stringify(report,null,2)],{type:'application/json'})),a=document.createElement('a');a.href=url;a.download=`touchline-${cfg.scope}-${cfg.league}-${selectedPlayer}.json`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);});await update();
  }

  async function models(){q('#content').innerHTML=hero('MODEL SCOPE / DATA CONTRACT','Use the model that the data supports.','Live aggregate statistics support season-profile ranking. Coordinate event models require historical event data.','NO INFERRED EVENT STREAMS')+`<div class="panel"><h2>Current API workspace</h2><p>The recruitment and similarity baselines compare observed per-90 goals, assists, shots, key passes, tackles, interceptions and dribbles where these fields are supplied. Reports cite each value and retrieval time.</p><p class="muted">The free current-data sources do not supply the coordinate pass/pressure streams used by the historical tactical and xG models. Missing coordinates, xG and off-ball shape are left unavailable.</p>${cfg.scope==='world'?'<button class="primary" id="research-models">Open historical model evaluation ↗</button>':'<p>Egypt mode stays restricted to Egyptian Premier League API records. The historical World Cup model is outside this scope.</p>'}</div>`;on('#research-models',cfg.onResearch);}

  async function render(configuration){cfg=configuration;const token=sequence;try{if(cfg.page==='live')await matches();else if(cfg.page==='standings')await standings();else if(cfg.page==='clubs')await clubs();else if(cfg.page==='tactics')await detail();else if(cfg.page==='recruit')await recruitment();else if(cfg.page==='scout')await scout();else await models();}catch(e){if(token===sequence&&cfg.isCurrent())q('#content').innerHTML=empty(e.message);}}
  return {render,cleanup,get selectedMatch(){return state.selectedMatch;},set selectedMatch(id){state.selectedMatch=id;if(!id)state.selectedProvider='auto';}};
})();
