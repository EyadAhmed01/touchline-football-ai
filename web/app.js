'use strict';
const $=s=>document.querySelector(s);
let view='scout',version=0;
function save(){try{localStorage.setItem('touchline-lab-view',view);}catch{}}
async function render(){const request=++version,isTactics=view==='tactics';$('#error').hidden=true;$('#title').textContent=isTactics?'Tactics Lab':'Current Scout';$('#connection').textContent=isTactics?'SCENARIO MODEL':'FPL CURRENT';$('#notice').textContent=isTactics?'Manager planning model with explicit structural assumptions and no result prediction.':'Current Premier League player records with transparent role-fit analytics.';document.querySelectorAll('[data-view]').forEach(b=>b.classList.toggle('active',b.dataset.view===view));try{if(isTactics)window.Labs.renderTactics();else await window.Labs.renderScout();}catch(e){if(request===version){$('#error').hidden=false;$('#error').textContent=e.message;$('#content').innerHTML='<div class="no-data"><h2>Workspace unavailable</h2><p>'+String(e.message||'Data unavailable').replace(/[&<>"']/g,'')+'</p></div>';}}}
function init(){const saved=localStorage.getItem('touchline-lab-view');if(['scout','tactics'].includes(saved))view=saved;document.querySelectorAll('[data-view]').forEach(b=>b.onclick=()=>{view=b.dataset.view;save();render();});render();}
init();
