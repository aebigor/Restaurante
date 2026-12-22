const assert=require("node:assert/strict"),fs=require("node:fs"),vm=require("node:vm");
const source=fs.readFileSync("app/static/js/kitchen/index.js","utf8");
const code=source.slice(source.indexOf("function courseTimer("),source.indexOf("async function markSoupReady"));
let elapsed=119;
function classes(){return {values:new Set(),toggle(k,b){b?this.values.add(k):this.values.delete(k);}};}
function makeTimer(limit,automatic){
 const target={classList:classes(),textContent:""},state={textContent:""};
 const panel={classList:classes(),querySelector(s){return s===".prep-target"?target:state;}};
 return {dataset:{created:"2026-12-18T00:00:00",limit:String(limit),auto:String(automatic)},closest(){return panel;},target,state,panel};
}
const soup=makeTimer(2,true),main=makeTimer(10,false);
const root={innerHTML:""};
const sandbox={document:{querySelectorAll(){return [soup,main];},getElementById(){return root;}},elapsedFrom(){return elapsed;},fmt(v){return String(v);},escapeHtml(v){return String(v??"");},items:[]};
vm.createContext(sandbox);vm.runInContext(code,sandbox);
sandbox.tickTimers();assert.match(soup.target.textContent,/Restan 1/);assert.match(main.target.textContent,/Restan 481/);
elapsed=120;sandbox.tickTimers();assert.equal(soup.state.textContent,"AVISANDO AL MESERO");assert.equal(main.panel.classList.values.has("overdue"),false);
elapsed=135;sandbox.tickTimers();assert.equal(soup.panel.classList.values.has("overdue"),true);assert.match(soup.target.textContent,/Aviso pendiente/);
elapsed=599;sandbox.tickTimers();assert.equal(main.panel.classList.values.has("overdue"),false);
elapsed=600;sandbox.tickTimers();assert.equal(main.panel.classList.values.has("overdue"),true);assert.equal(main.target.textContent,"ATRASADO 0");
elapsed=615;sandbox.tickTimers();assert.equal(main.target.textContent,"ATRASADO 15");
main.dataset.limit="0";sandbox.tickTimers();assert.equal(main.panel.classList.values.has("overdue"),false);
soup.dataset.auto="false";elapsed=120;sandbox.tickTimers();assert.equal(soup.target.textContent,"ATRASADO 0");
// Actual renderer: selected soup visible only while pending, side notes retained.
const item={id:"queue",order_id:"order",dispatch_id:"dispatch",table:1,name:"Corriente",quantity:1,preparation_time:10,created_at:"2026-12-18T00:00:00",soup_status:"PENDING",soup_name:"Sopa de verduras",soup_preparation_time:2,soup_auto_ready:true,notes:"Sopa: Sopa de verduras · Fuerte: Pollo · Adicionales: Arroz"};
sandbox.items=[item];sandbox.render();
assert.match(root.innerHTML,/SOPA · Sopa de verduras/);assert.match(root.innerHTML,/data-limit="2"/);assert.match(root.innerHTML,/data-limit="10"/);assert.match(root.innerHTML,/Adicionales: Arroz/);assert.match(root.innerHTML,/SOPA LISTA/);
item.soup_status="READY";sandbox.render();assert.doesNotMatch(root.innerHTML,/SOPA LISTA|Sopa de verduras|data-limit="2"/);assert.match(root.innerHTML,/BANDEJA LISTA|Adicionales: Arroz/);
console.log("OK: cronómetros 2/10 min, transición en 120/600 s, aviso automático, modo manual y render sin sopa resuelta");
