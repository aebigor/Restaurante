// Configuración diaria: un grupo puede exigir una elección o permitir varias.
document.addEventListener("DOMContentLoaded",()=>{
    document.getElementById("addDishOptionGroup")?.addEventListener("click",()=>addDishOptionGroup());
    document.getElementById("soupFirst")?.addEventListener("change",syncSoupSettings);
    if(document.getElementById("soupFirst"))syncSoupSettings();
});
function addDishOptionGroup(group={}){
    const root=document.getElementById("dishOptionGroups");
    if(root.children.length>=12){alert("Máximo 12 grupos por plato.");return;}
    const row=document.createElement("fieldset");row.className="campo";
    row.innerHTML=`<label>Nombre del grupo <input class="option-group-name" type="text" maxlength="40" required placeholder="Ej. Fuerte"></label>
    <label><input type="checkbox" class="option-group-required"> Elección obligatoria</label>
    <label><input type="checkbox" class="option-group-multiple"> Permitir varias opciones</label>
    <label>Opciones (una por línea, opcionalmente precio adicional separado por |)
    <textarea class="option-group-values" rows="4" required placeholder="Carne de res&#10;Pollo&#10;Carne doble | 5000"></textarea></label>
    <button type="button" class="btn-secondary">Eliminar grupo</button>`;
    row.querySelector(".option-group-name").value=group.name||"";
    row.querySelector(".option-group-required").checked=!!group.required;
    row.querySelector(".option-group-multiple").checked=!!group.multiple;
    row.querySelector(".option-group-values").value=(group.options||[]).map(o=>o.name+(o.extra?" | "+o.extra:"")).join("\n");
    row.querySelector("button").onclick=()=>row.remove();root.append(row);
}
function collectDishGroups(){
    return [...document.querySelectorAll("#dishOptionGroups fieldset")].map(row=>{
        const name=row.querySelector(".option-group-name").value.trim();
        const options=row.querySelector(".option-group-values").value.split(/\r?\n/).filter(l=>l.trim()).map(line=>{
            const parts=line.split("|");const name=parts[0].trim(),extra=parts.length===2?Number(parts[1].trim()):0;
            if(parts.length>2||!name||name.length>60||!Number.isInteger(extra)||extra<0||extra>1000000)throw Error("Revisa opciones y precios adicionales de "+name);
            return {name,extra};
        });
        if(!name||!options.length||options.length>30)throw Error("Cada grupo necesita nombre y de 1 a 30 opciones.");
        return {name,required:row.querySelector(".option-group-required").checked,multiple:row.querySelector(".option-group-multiple").checked,options};
    });
}

function syncSoupSettings(){
    const enabled=document.getElementById("soupFirst").checked;
    const settings=document.getElementById("soupSettings");
    settings.hidden=!enabled;
    settings.querySelectorAll("input").forEach(el=>el.disabled=!enabled);
    if(!enabled)return;
    const soupRow=[...document.querySelectorAll("#dishOptionGroups fieldset")].find(row=>["sopa","sopas","tipo de sopa"].includes(row.querySelector(".option-group-name").value.trim().toLowerCase()));
    if(!soupRow){
        addDishOptionGroup({name:"Sopa",required:true,multiple:false,options:[{name:"Sopa de verduras",extra:0},{name:"Sopa de pasta",extra:0}]});
    }else{
        soupRow.querySelector(".option-group-required").checked=true;
        soupRow.querySelector(".option-group-multiple").checked=false;
    }
}
