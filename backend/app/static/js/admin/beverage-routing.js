function isDirectBeverageName(name){
    const value=String(name||"").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g,"").trim();
    return (value.match(/[a-z]+/g)||[]).some(word=>word.startsWith("bebida")) || ["gaseosas","jugos","cervezas","refrescos","agua","gaseosa","jugo","cerveza","refresco"].includes(value);
}
function syncCategoryStation(){
    const direct=isDirectBeverageName(document.getElementById("name").value);
    const station=document.getElementById("station");
    if(direct)station.value="";
    station.disabled=direct;
}
function productDirect(){
    return isDirectBeverageName(document.getElementById("category").selectedOptions[0]?.dataset.categoryName);
}
function syncProductStation(){
    const direct=productDirect();
    const station=document.getElementById("station");
    if(direct)station.value="";
    station.disabled=direct;
    station.required=!direct;
    const time=document.getElementById("preparation_time");
    time.disabled=direct;
}
