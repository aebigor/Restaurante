// Test selection, read-only requests, HTML escaping, pagination and closure detail.
const fs = require("node:fs");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const elements = new Map();
const element = id => {
    if (!elements.has(id)) elements.set(id, {
        id, disabled:false, hidden:false, value:"", textContent:"", innerHTML:"",
        classList:{toggle(){}}, handlers:{}, open:false,
        addEventListener(name, fn){this.handlers[name]=fn;},
        showModal(){this.open=true;}, close(){this.open=false;this.handlers.close?.();},
        checkValidity(){return true;}
    });
    return elements.get(id);
};
const calls=[];
const payment = {
    id:"payment001",register_id:"turn001",register_status:"CLOSED",table:1,channel:"Mesa",
    paid_at:"2026-12-18T12:00:00-05:00",cashier:"<img src=x onerror=alert(1)>",
    method_label:"Nequi",reference:"REF",amount:10000
};
const closure = {
    id:"turn001",cashier:"Cajero",opened_at:payment.paid_at,closed_at:payment.paid_at,total:10000,week_total:10000,
    cash:0,card:0,transfer:10000,other:0,expected_cash:0,counted_cash:0,difference:0,count:1,opening_amount:0,withdrawals:0,
    computed_expected:0,reconciliation_difference:0
};
const data = {
    start:"2026-12-14",end:"2026-12-20",totals:{total:300000,cash:0,card:0,transfer:300000,other:0,count:30},
    days:[{date:"2026-12-18",total:300000,count:30}],methods:[{label:"Nequi",amount:300000,count:30}],
    withdrawals:0,movements:[],closures:[closure],payments:Array.from({length:30},(_,i)=>({...payment,id:"payment"+i}))
};
const mockFetch = async (url,opts)=>{
    calls.push(url);
    assert.equal(opts.headers.Authorization,"Bearer test-token");
    assert.equal(opts.method,undefined);
    let result=url==="/auth/me"?{user:{role:"Contador",full_name:"Cuenta de prueba"}}:
        url.includes("/closures/")?{closure,payments:[payment],movements:[]}:data;
    return {ok:true,json:async()=>result};
};
(async()=>{
    vm.runInNewContext(fs.readFileSync("app/static/js/accounting/index.js","utf8"),{
        document:{getElementById:element},fetch:mockFetch,
        localStorage:{getItem:()=> "test-token",removeItem(){}},
        window:{location:{replace(){throw Error("Unexpected redirect");}}},Intl,Date,console
    });
    await new Promise(resolve=>setImmediate(resolve));
    assert.equal(element("weekDate").value,"2026-12-14");
    assert.equal(element("downloadExcel").disabled,false);
    assert.equal(element("adminBack").hidden,true);
    assert.match(element("salesRows").innerHTML,/&lt;img/);
    assert.doesNotMatch(element("salesRows").innerHTML,/<img/);
    assert.equal(element("salesPageLabel").textContent,"1–25 de 30 cobros");
    element("salesNext").handlers.click();
    assert.equal(element("salesPageLabel").textContent,"26–30 de 30 cobros");
    element("salesSearch").value="sin coincidencias";
    element("salesSearch").handlers.input();
    assert.match(element("salesRows").innerHTML,/No hay resultados/);
    await element("closureRows").handlers.click({target:{closest:()=>({dataset:{register:"turn001"}})}});
    assert.match(element("closureDetail").innerHTML,/Cobros del turno/);
    assert.ok(calls.includes("/api/accounting/closures/turn001?week=2026-12-14"));
    element("prevWeek").handlers.click();
    await new Promise(resolve=>setImmediate(resolve));
    assert.ok(calls.includes("/api/accounting/weekly?week=2026-12-07"));
    console.log("OK: interfaz contable, autorización, paginación, búsqueda, detalle y cambio de semana");
})().catch(e=>{console.error(e);process.exitCode=1;});
