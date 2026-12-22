(() => {
    "use strict";
    const $ = id => document.getElementById(id);
    const token = localStorage.getItem("token");
    if (!token) { window.location.replace("/admin/login"); return; }
    let report = null, page = 0, requestSeq = 0, closureSeq = 0;
    const PAGE_SIZE = 25;
    const moneyFormatter = new Intl.NumberFormat("es-CO", {style:"currency",currency:"COP",minimumFractionDigits:0,maximumFractionDigits:2});
    const dateFormatter = new Intl.DateTimeFormat("es-CO",{day:"2-digit",month:"short",year:"numeric",timeZone:"UTC"});
    const timeFormatter = new Intl.DateTimeFormat("es-CO",{dateStyle:"short",timeStyle:"short",timeZone:"America/Bogota"});
    const weekdayFormatter = new Intl.DateTimeFormat("es-CO",{weekday:"long",day:"2-digit",month:"short",timeZone:"UTC"});
    const esc = value => String(value ?? "—").replace(/[&<>"']/g, ch => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[ch]));
    const money = value => value === null || value === undefined ? "—" : moneyFormatter.format(Number(value));
    const date = value => value ? dateFormatter.format(new Date(value+"T00:00:00Z")) : "—";
    const stamp = value => value ? timeFormatter.format(new Date(value)) : "—";
    const shortId = value => value ? String(value).slice(0,8).toUpperCase() : "—";
    const number = value => `<td class="number">${esc(money(value))}</td>`;
    const empty = (n,msg="No hay registros en este período.") => `<tr><td class="account-empty" colspan="${n}">${esc(msg)}</td></tr>`;
    const difference = value => `<td class="number ${value == null ? "" : Number(value)<0 ? "account-negative":"account-positive"}">${esc(money(value))}</td>`;
    const query = day => day ? "?week="+encodeURIComponent(day) : "";
    const status = (msg,error=false) => { $("accountStatus").textContent=msg; $("accountStatus").classList.toggle("error", error); };
    async function api(path) {
        const response=await fetch(path,{headers:{Authorization:"Bearer "+token},cache:"no-store"});
        if (!response.ok) {
            let detail;
            try { detail=(await response.json()).detail; } catch (_) {}
            if (response.status===401) throw new Error("Sesión vencida o inválida. Vuelve a iniciar sesión.");
            throw new Error(typeof detail==="string" ? detail : "No se pudo consultar el reporte ("+response.status+").");
        }
        return response;
    }
    function paymentRow(p) {
        return `<tr><td>${esc(stamp(p.paid_at))}</td><td title="${esc(p.id)}">${esc(shortId(p.id))}<small class="sub" title="${esc(p.register_id)}">Caja ${esc(shortId(p.register_id))} · ${esc(p.register_status==="CLOSED"?"Cerrada":p.register_status==="OPEN"?"Abierta":p.register_status||"—")}</small></td><td>${esc(p.table!=null ? (p.channel==="Para llevar" ? "Para llevar · Mesa "+p.table : "Mesa "+p.table) : p.channel)}</td><td>${esc(p.cashier)}</td><td>${esc(p.method_label)}</td><td>${esc(p.reference || "—")}</td>${number(p.amount)}</tr>`;
    }
    function movementRow(m) {
        return `<tr><td>${esc(stamp(m.created_at))}</td><td>${esc(m.cashier)}</td><td>${esc(m.reason || m.type)}</td><td>${esc(m.recipient || "—")}</td>${number(m.amount)}</tr>`;
    }
    function renderSales() {
        if (!report) return;
        const search=$("salesSearch").value.trim().toLocaleLowerCase("es");
        const rows=report.payments.filter(p => [p.id,p.register_id,p.channel,p.table!=null?"Mesa "+p.table:"",p.cashier,p.method_label,p.reference].some(v=>String(v??"").toLocaleLowerCase("es").includes(search)));
        const pages=Math.max(1,Math.ceil(rows.length/PAGE_SIZE));
        page=Math.min(Math.max(0,page),pages-1);
        $("salesRows").innerHTML=rows.slice(page*PAGE_SIZE,(page+1)*PAGE_SIZE).map(paymentRow).join("") || empty(7,search?"No hay resultados para esta búsqueda.":undefined);
        $("salesPageLabel").textContent=rows.length?`${page*PAGE_SIZE+1}–${Math.min((page+1)*PAGE_SIZE,rows.length)} de ${rows.length} cobros`:"0 cobros";
        $("salesPrev").disabled=page===0; $("salesNext").disabled=page>=pages-1;
    }
    function render(data) {
        $("weekDate").value=data.start;
        $("weekPeriod").textContent=date(data.start)+" – "+date(data.end);
        for(const [id,key] of [["totalAmount","total"],["cashAmount","cash"],["cardAmount","card"],["transferAmount","transfer"],["otherAmount","other"]]) $(id).textContent=money(data.totals[key]);
        $("totalCount").textContent=data.totals.count+" cobros registrados";
        $("withdrawalsAmount").textContent=money(data.withdrawals);
        $("dailyRows").innerHTML=data.days.map(d=>`<tr><td>${esc(weekdayFormatter.format(new Date(d.date+"T00:00:00Z")))}</td><td class="number">${esc(d.count)}</td>${number(d.total)}</tr>`).join("");
        $("methodRows").innerHTML=data.methods.map(m=>`<tr><td>${esc(m.label)}</td><td class="number">${esc(m.count)}</td>${number(m.amount)}</tr>`).join("")||empty(3);
        $("closureCount").textContent="("+data.closures.length+")";
        $("closureRows").innerHTML=data.closures.map(c=>`<tr><td><strong>${esc(shortId(c.id))}</strong><span class="sub">${esc(c.cashier)}</span></td><td>${esc(stamp(c.opened_at))}<span class="sub">Cierre: ${esc(stamp(c.closed_at))}</span></td>${number(c.total)}${number(c.week_total)}${number(c.expected_cash)}${number(c.counted_cash)}${difference(c.difference)}<td><button class="account-btn secondary" type="button" data-register="${esc(c.id)}">Ver cierre</button></td></tr>`).join("")||empty(8,"No hubo cierres de caja en esta semana.");
        $("withdrawalRows").innerHTML=data.movements.map(movementRow).join("")||empty(5);
        page=0; renderSales();
    }
    async function load(day) {
        const seq=++requestSeq;
        status("Cargando ventas…"); $("downloadExcel").disabled=true; $("reportContent").hidden=true; report=null;
        try {
            const response=await api("/api/accounting/weekly"+query(day));
            const data=await response.json();
            if (seq!==requestSeq) return;
            report=data; render(data); $("reportContent").hidden=false; $("downloadExcel").disabled=false;
            status("Actualizado a las "+new Intl.DateTimeFormat("es-CO",{timeStyle:"short",timeZone:"America/Bogota"}).format(new Date())+".");
        } catch (err) { if(seq===requestSeq) status(err.message,true); }
    }
    function shiftWeek(days) {
        const day=$("weekDate").value;
        if(!day) return;
        const next=new Date(day+"T00:00:00Z");
        next.setUTCDate(next.getUTCDate()+days);
        const iso=next.toISOString().slice(0,10);
        if(iso<"1900-01-01"||iso>"9998-12-31") return;
        $("weekDate").value=iso; load(iso);
    }
    $("weekDate").addEventListener("change",()=>{if($("weekDate").value&&$("weekDate").checkValidity()) load($("weekDate").value);});
    $("prevWeek").addEventListener("click",()=>shiftWeek(-7)); $("nextWeek").addEventListener("click",()=>shiftWeek(7));
    $("currentWeek").addEventListener("click",()=>load(null)); $("refreshWeekly").addEventListener("click",()=>load($("weekDate").value||null));
    $("salesSearch").addEventListener("input",()=>{page=0;renderSales();});
    $("salesPrev").addEventListener("click",()=>{page--;renderSales();}); $("salesNext").addEventListener("click",()=>{page++;renderSales();});
    $("accountLogout").addEventListener("click",()=>{localStorage.removeItem("token");localStorage.removeItem("user");window.location.replace("/admin/login");});
    $("downloadExcel").addEventListener("click",async()=>{
        if(!report) return;
        const selected=report, seq=requestSeq;
        $("downloadExcel").disabled=true; $("downloadExcel").textContent="Preparando Excel…";
        try {
            const r=await api("/api/accounting/weekly/excel"+query(selected.start));
            const link=document.createElement("a"); const url=URL.createObjectURL(await r.blob());
            link.href=url; link.download="Ventas_"+selected.start+"_a_"+selected.end+".xlsx";
            document.body.appendChild(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
            if(seq===requestSeq)status("Excel semanal descargado.");
        } catch(err){if(seq===requestSeq)status(err.message,true);}
        finally{$("downloadExcel").textContent="↓ Descargar Excel semanal";$("downloadExcel").disabled=!report;}
    });
    const dialog=$("closureDialog");
    $("closeClosure").addEventListener("click",()=>dialog.close());
    dialog.addEventListener("close",()=>{closureSeq++;});
    $("closureRows").addEventListener("click",async event=>{
        const button=event.target.closest("button[data-register]");
        if(!button||!report) return;
        const seq=++closureSeq, week=report.start, id=button.dataset.register;
        $("closureDetail").textContent="Cargando cierre…";dialog.showModal();
        try{
            const response=await api("/api/accounting/closures/"+encodeURIComponent(id)+query(week));
            const d=await response.json(); if(seq!==closureSeq||!dialog.open)return;
            const c=d.closure;
            const fields=[["Total turno",c.total],["Venta en semana",c.week_total],["Base inicial",c.opening_amount],["Efectivo",c.cash],["Tarjeta",c.card],["Transferencias",c.transfer],["Otros medios",c.other],["Retiros",c.withdrawals],["Esperado registrado",c.expected_cash],["Efectivo contado",c.counted_cash],["Diferencia",c.difference],["Esperado recalculado",c.computed_expected]];
            $("closureDetail").innerHTML=`<p class="account-note">Caja ${esc(c.id)} · ${esc(c.cashier)}<br>Apertura: ${esc(stamp(c.opened_at))} · Cierre: ${esc(stamp(c.closed_at))}</p><div class="account-detail-grid">${fields.map(([k,v])=>`<div><span>${esc(k)}</span><strong>${esc(money(v))}</strong></div>`).join("")}</div>${c.reconciliation_difference!=null&&Number(c.reconciliation_difference)!==0?`<p class="account-note account-negative">Diferencia entre efectivo esperado registrado y recalculado: ${esc(money(c.reconciliation_difference))}</p>`:""}${c.edited_at?`<p class="account-note">Corrección: ${esc(stamp(c.edited_at))} · ${esc(c.edited_by)} · ${esc(c.edit_reason)}</p>`:""}<h3>Cobros del turno (${esc(c.count)})</h3><div class="account-table-wrap"><table class="account-table"><thead><tr><th>Fecha</th><th>Cobro</th><th>Origen</th><th>Cajero</th><th>Método</th><th>Referencia</th><th class="number">Importe</th></tr></thead><tbody>${d.payments.map(paymentRow).join("")||empty(7)}</tbody></table></div><h3>Retiros del turno</h3><div class="account-table-wrap"><table class="account-table"><thead><tr><th>Fecha</th><th>Cajero</th><th>Motivo</th><th>Beneficiario</th><th class="number">Importe</th></tr></thead><tbody>${d.movements.map(movementRow).join("")||empty(5)}</tbody></table></div>`;
        }catch(err){if(seq===closureSeq)$("closureDetail").textContent=err.message;}
    });
    (async()=>{
        try{
            const response=await api("/auth/me");const {user}=await response.json();
            if(!["Administrador","Contador"].includes(user?.role))throw new Error("No tienes permiso para consultar contabilidad.");
            $("accountUser").textContent=(user.full_name||user.email||"")+" · "+user.role;
            $("adminBack").hidden=user.role!=="Administrador";
            await load(null);
        }catch(err){status(err.message,true);$("refreshWeekly").disabled=true;}
    })();
})();
