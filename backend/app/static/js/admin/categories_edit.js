document.addEventListener(
    "DOMContentLoaded",
    async () => {

        await loadCategory();
        document.getElementById("name").addEventListener("input",syncCategoryStation);

    }
);



async function loadCategory(){

    try {

        const response = await fetch(
            `/api/categories/${categoryId}`
        );


        if(!response.ok){

            throw new Error(
                "No se pudo cargar la categoría"
            );

        }


        const category = await response.json();
        const stationsResponse=await fetch("/api/stations/");
        if(!stationsResponse.ok)throw Error("No se pudieron cargar las estaciones");
        const select=document.getElementById("station");
        select.replaceChildren(new Option("Sin estación",""));
        (await stationsResponse.json()).filter(s=>s.active||s.id===category.station_id).forEach(s=>select.add(new Option(s.name,s.id)));
        select.value=category.station_id||"";


        document.getElementById("name").value =
            category.name;


        document.getElementById("description").value =
            category.description ?? "";


        document.getElementById("display_order").value =
            category.display_order;


        document.getElementById("color").value =
            category.color;


        document.getElementById("icon").value =
            category.icon;


        document.getElementById("active").value =
            category.active;



        syncCategoryStation();
        updatePreview();


    }
    catch(error){

        console.error(error);

    }

}



function updatePreview(){

    document.getElementById("previewName").innerText =
        document.getElementById("name").value;


    document.getElementById("previewDescription").innerText =
        document.getElementById("description").value;


    document.getElementById("previewIcon").innerText =
        document.getElementById("icon").value;


    document.getElementById("previewHeader").style.background =
        document.getElementById("color").value;

}
document
    .getElementById("categoryEditForm")
    .addEventListener(
        "submit",
        async function(event){

            event.preventDefault();


            const data = {

                name:
                    document.getElementById("name").value,


                description:
                    document.getElementById("description").value,


                color:
                    document.getElementById("color").value,


                icon:
                    document.getElementById("icon").value,


                display_order:
                    Number(
                        document.getElementById("display_order").value
                    ),


                active:
                    document.getElementById("active").value === "true",
                station_id: isDirectBeverageName(document.getElementById("name").value) ? null : (document.getElementById("station").value || null)

            };



            try {


                const response = await fetch(
                    `/api/categories/${categoryId}`,
                    {

                        method: "PUT",

                        headers: {
                            "Content-Type": "application/json"
                        },

                        body: JSON.stringify(data)

                    }
                );



                if(!response.ok){

                    const result = await response.json().catch(()=>({}));
                    throw new Error(result.detail || "Error actualizando categoría");

                }



                alert(
                    "Categoría actualizada correctamente"
                );


                window.location.href =
                    "/admin/menu/categories";


            }
            catch(error){

                console.error(error);

                alert(
                    error.message || "No se pudo actualizar la categoría"
                );

            }


        }
    );