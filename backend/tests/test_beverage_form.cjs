const assert=require("node:assert/strict"),fs=require("node:fs"),vm=require("node:vm");
const name={value:"Bebidas"},station={value:"station-1",disabled:false,required:true},time={disabled:false},category={selectedOptions:[{dataset:{categoryName:"Bebidas frías"}}]};
const elements={name,station,preparation_time:time,category};
const context={document:{getElementById:id=>elements[id]}};
vm.createContext(context);vm.runInContext(fs.readFileSync("app/static/js/admin/beverage-routing.js","utf8"),context);
context.syncCategoryStation();assert.equal(station.value,"");assert.equal(station.disabled,true);
context.syncProductStation();assert.equal(station.required,false);assert.equal(time.disabled,true);
category.selectedOptions[0].dataset.categoryName="Picadas";context.syncProductStation();assert.equal(station.disabled,false);assert.equal(station.required,true);assert.equal(time.disabled,false);
console.log("OK: categoría de bebidas sin estación; los productos preparados mantienen estación obligatoria");
