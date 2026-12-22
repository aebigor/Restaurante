async function loadStations(){
    const response=await fetch("/api/stations/");
    if(!response.ok)throw Error("No fue posible cargar las estaciones.");
    const select=document.getElementById("station");
    select.replaceChildren(new Option("Sin estación (solo bebidas)",""));
    (await response.json()).filter(station=>station.active!==false).forEach(station=>select.add(new Option(station.name,station.id)));
}
