import unittest
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from types import SimpleNamespace
from fastapi import HTTPException
# Import the isolated rules without triggering the project's DB setup.
from importlib.util import spec_from_file_location, module_from_spec
import sys
from pathlib import Path
def load(name, path):
    spec = spec_from_file_location(name, Path(__file__).resolve().parents[1] / path)
    module = module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module
rules = load("isolated_workflow", "app/modules/waiter/workflow.py")
resolve_selection, is_beverage, waiter_managed, preparation_minutes, TAKEAWAY_FEE = (rules.resolve_selection, rules.is_beverage, rules.waiter_managed, rules.preparation_minutes, rules.TAKEAWAY_FEE)
DishOptionGroup = load("isolated_dish_schemas", "app/modules/dishes/schemas.py").DishOptionGroup

GROUPS = [
    {"name": "Principio", "required": True, "multiple": False, "options": [{"name": "Lentejas", "extra": 0}, {"name": "Frijoles", "extra": 0}]},
    {"name": "Fuerte", "required": True, "multiple": False, "options": [{"name": "Pollo", "extra": 0}, {"name": "Res", "extra": 2000}]},
    {"name": "Extras", "required": False, "multiple": True, "options": [{"name": "Arroz", "extra": 1000}, {"name": "Carne", "extra": 5000}]}
]
class WorkflowTests(unittest.TestCase):
    def test_configured_lunch(self):
        extra, notes = resolve_selection(GROUPS, {"Principio":["Lentejas"], "Fuerte":["Res"], "Extras":["Arroz", "Carne"]})
        self.assertEqual(extra, Decimal("8000"))
        self.assertIn("Principio: Lentejas", notes)
        self.assertIn("Extras: Arroz, Carne", notes)

    def test_daily_menu_change_rejects_stale_selection(self):
        with self.assertRaises(HTTPException):
            resolve_selection(GROUPS, {"Principio":["Pasta"], "Fuerte":["Pollo"]})

    def test_required_single_choice(self):
        for selections in [{}, {"Principio":["Lentejas","Frijoles"],"Fuerte":["Pollo"]}, {"Principio":["Lentejas"],"Fuerte":["Pollo"],"Extras":["Carne","Carne"]}]:
            with self.subTest(selections=selections), self.assertRaises(HTTPException):
                resolve_selection(GROUPS,selections)

    def test_regular_dish_unchanged(self):
        self.assertEqual(resolve_selection([], {}, "Sin sal"), (Decimal(0), "Sin sal"))

    def test_beverage_routing_and_snapshot(self):
        beverage=SimpleNamespace(category=SimpleNamespace(name="Bebidas frías"), preparation_time=10)
        dish=SimpleNamespace(category=SimpleNamespace(name="Picadas"),preparation_time=15)
        self.assertTrue(is_beverage(beverage))
        self.assertFalse(is_beverage(dish))
        self.assertTrue(waiter_managed(SimpleNamespace(waiter_managed=True,dish=None,product=dish)))
        self.assertFalse(waiter_managed(SimpleNamespace(waiter_managed=False,dish=beverage,product=None)))
        self.assertEqual(preparation_minutes(SimpleNamespace(preparation_minutes=10,dish=dish,product=None)),10)

    def test_default_soup_options_and_required(self):
        dish=SimpleNamespace(soup_first=True,customization=GROUPS)
        groups=rules.effective_customization(dish)
        self.assertEqual([x["name"] for x in groups[0]["options"]],["Sopa de verduras","Sopa de pasta"])
        choices={"Sopa":["Sopa de pasta"],"Principio":["Lentejas"],"Fuerte":["Pollo"]}
        self.assertEqual(rules.selected_soup(groups,choices),"Sopa de pasta")
        self.assertIn("Sopa: Sopa de pasta",rules.resolve_selection(groups,choices)[1])
        del choices["Sopa"]
        with self.assertRaises(HTTPException): rules.resolve_selection(groups,choices)

    def test_daily_soup_group_retains_custom_options(self):
        groups=[{"name":"Sopas","required":False,"multiple":True,"options":[{"name":"Ajiaco","extra":0}]}]
        normalized=rules.effective_customization(SimpleNamespace(soup_first=True,customization=groups))
        self.assertTrue(normalized[0]["required"])
        self.assertFalse(normalized[0]["multiple"])
        self.assertEqual(normalized[0]["options"][0]["name"],"Ajiaco")

    def test_soup_auto_deadline_and_manual(self):
        start=datetime(2026,12,18,12,0,tzinfo=timezone.utc)
        item=SimpleNamespace(soup_status="PENDING",soup_preparation_minutes=2,soup_auto_ready=True,dish=None)
        self.assertFalse(rules.soup_due(item,start,start+timedelta(seconds=119)))
        self.assertTrue(rules.soup_due(item,start,start+timedelta(seconds=120)))
        self.assertTrue(rules.release_soup(item,"AUTO",start+timedelta(seconds=120)))
        self.assertEqual(item.soup_status,"READY")
        self.assertEqual(item.soup_ready_method,"AUTO")
        self.assertFalse(rules.release_soup(item,"MANUAL"))
        self.assertFalse(rules.soup_due(item,start,start+timedelta(seconds=121)))
        item.soup_status="PENDING";item.soup_auto_ready=False
        self.assertFalse(rules.soup_due(item,start,start+timedelta(minutes=30)))
        self.assertTrue(rules.release_soup(item,"MANUAL"))

    def test_legacy_soup_fallback(self):
        item=SimpleNamespace(soup_status="PENDING",soup_preparation_minutes=None,soup_auto_ready=None,dish=SimpleNamespace(soup_preparation_time=2,soup_auto_ready=True))
        self.assertEqual(rules.soup_minutes(item),2)
        self.assertTrue(rules.soup_automatic(item))

    def test_beverage_category_names(self):
        for name in ["BEBIDAS", "Bebidas/frías", "Gaseosas", "Jugo", "Agua"]:
            self.assertTrue(rules.is_beverage_category_name(name),name)
        self.assertFalse(rules.is_beverage_category_name("Adicionales"))

    def test_fee_literal(self):
        self.assertEqual(TAKEAWAY_FEE, Decimal("1000"))

    def test_duplicate_options_rejected(self):
        with self.assertRaises(ValueError):
            DishOptionGroup(name="Extras",options=[{"name":"Arroz"},{"name":"arroz"}])

if __name__ == "__main__":
    unittest.main()
