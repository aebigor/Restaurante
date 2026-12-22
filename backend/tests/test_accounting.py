"""Pure accounting and native Excel regression checks; no production database needed."""
import importlib.util
import unittest
from types import SimpleNamespace
from datetime import date, datetime, timezone
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from openpyxl import load_workbook

MODULE_DIR = Path(__file__).resolve().parents[1] / "app" / "modules" / "accounting"

def load_module(name):
    spec = importlib.util.spec_from_file_location("test_" + name, MODULE_DIR / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

r = load_module("report")
x = load_module("excel")
D = Decimal

class AccountingTests(unittest.TestCase):
    def setUp(self):
        self.monday, self.sunday, self.start, self.end = r.week_bounds(date(2026, 12, 18))
        self.previous = self.start.replace(hour=4, minute=59)
        self.cash = self.payment("cash", "CASH", "15000.50", self.start)
        self.nequi = self.payment("nequi", "TRANSFER_NEQUI", "10000", self.start)
        self.card = self.payment("card", "CARD", "20000", self.start)
        self.outside = self.payment("old", "CASH", "5000", self.previous)
        self.all_payments = [self.outside, self.cash, self.nequi, self.card]
        self.week_payments = [self.cash, self.nequi, self.card]
        self.movements = [dict(id="w1",register_id="turn1",type="WITHDRAWAL",amount=D("2000"),created_at=r.local_datetime(self.start),cashier="Cajero",recipient="Proveedor",reason="Insumos")]
        self.register = SimpleNamespace(id="turn1",opened_by_user=SimpleNamespace(full_name="Cajero"),opened_at=self.previous,closed_at=self.start,
            opening_amount=D("10000"),expected_cash=D("28000.50"),closing_amount=D("27900.50"),difference=D("-100"),
            closing_amount_edited_at=None,closing_amount_edited_by_user=None,closing_amount_edit_reason=None)
        self.closure = r.closure_summary(self.register,self.all_payments,self.movements,self.week_payments)

    def payment(self, id, method, amount, paid):
        return dict(id=id,register_id="turn1",register_status="CLOSED",session_id="session",order_id=None,
            channel="Mesa",table=1,cashier="Cajero",paid_at=r.local_datetime(paid),method=method,method_label=r.METHOD_LABELS.get(method,method),
            amount=D(amount),received=D(amount),change=D("0"),reference="=1+1")

    def report(self, empty=False):
        p=[] if empty else self.week_payments
        m=[] if empty else self.movements
        return dict(start=self.monday,end=self.sunday,payments=p,movements=m,totals=r.totals(p),days=r.daily_summary(p,self.monday),
            methods=r.summarize_methods(p),withdrawals=r.sum_withdrawals(m),closures=[] if empty else [self.closure],
            closure_payments=[] if empty else [dict(v,in_week=v in p) for v in self.all_payments],
            closure_movements=[] if empty else [dict(v,in_week=True) for v in m])

    def test_week_boundaries_colombia(self):
        self.assertEqual(self.monday,date(2026,12,14))
        self.assertEqual(self.sunday,date(2026,12,20))
        self.assertEqual(self.start,datetime(2026,12,14,5,tzinfo=timezone.utc))
        self.assertEqual(self.end,datetime(2026,12,21,5,tzinfo=timezone.utc))
        self.assertFalse(r.in_window(self.previous,self.start,self.end))
        self.assertTrue(r.in_window(self.start,self.start,self.end))
        self.assertFalse(r.in_window(self.end,self.start,self.end))

    def test_decimal_week_totals(self):
        totals=r.totals(self.week_payments)
        self.assertEqual(totals["total"],D("45000.50"))
        self.assertEqual(totals["cash"],D("15000.50"))
        self.assertEqual(totals["transfer"],D("10000"))
        self.assertEqual(totals["card"],D("20000"))
        self.assertEqual(totals["count"],3)
        days=r.daily_summary(self.week_payments,self.monday)
        self.assertEqual(len(days),7)
        self.assertEqual(days[0]["total"],totals["total"])
        self.assertEqual(days[-1]["count"],0)
        self.assertEqual(r.totals([self.payment("other","OTHER","1",self.start)])["other"],D("1"))

    def test_full_shift_and_withdrawals(self):
        c=self.closure
        self.assertEqual(c["total"],D("50000.50"))
        self.assertEqual(c["week_total"],D("45000.50"))
        self.assertEqual(c["computed_expected"],D("28000.50"))
        self.assertEqual(c["reconciliation_difference"],D("0"))
        self.assertEqual(c["difference"],D("-100"))
        self.register.expected_cash=None
        self.assertIsNone(r.closure_summary(self.register,[],[],[])["expected_cash"])

    def test_xlsx_valid_numeric_dates_and_safe_strings(self):
        workbook=load_workbook(BytesIO(x.build_workbook(self.report())))
        self.assertEqual(workbook.sheetnames,["Resumen","Ventas semana","Cierres","Retiros semana","Cobros de cierres","Retiros de cierres"])
        self.assertEqual(workbook["Resumen"]["G12"].value,45000.5)
        sales=workbook["Ventas semana"]
        self.assertEqual(sales["E5"].value,15000.5)
        self.assertEqual(sales["E5"].data_type,"n")
        self.assertEqual(sales["B5"].value,datetime(2026,12,14,0,0))
        self.assertEqual(sales["K5"].value,"=1+1")
        self.assertEqual(sales["K5"].data_type,"s")
        self.assertEqual(workbook["Cierres"]["E5"].value,50000.5)
        self.assertEqual(workbook["Cierres"]["F5"].value,45000.5)
        self.assertEqual(workbook["Cobros de cierres"]["P5"].value,"No")
        self.assertEqual(workbook["Cobros de cierres"]["P6"].value,"Sí")

    def test_empty_week(self):
        workbook=load_workbook(BytesIO(x.build_workbook(self.report(empty=True))))
        self.assertEqual(workbook["Resumen"]["G12"].value,0)
        self.assertEqual(workbook["Ventas semana"]["A5"].value,"Sin registros")
        self.assertEqual(workbook["Cierres"]["A5"].value,"Sin registros")

if __name__ == "__main__":
    unittest.main()
