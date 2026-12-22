async function loadCategories() {
    const response=await fetch("/api/categories/");
    if(!response.ok)throw Error("No fue posible cargar las categorías.");
    const categories=await response.json();
    const select=document.getElementById("category");
    select.replaceChildren(new Option("Selecciona una categoría",""));
    categories.forEach(category=>{
        const option=new Option((category.icon||"")+" "+category.name,category.id);
        option.dataset.categoryName=category.name;
        select.add(option);
    });
}
