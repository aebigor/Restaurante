"""Generate a native XLSX export in the existing Python ERP runtime."""
from datetime import datetime, date
from decimal import Decimal
from io import BytesIO
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

COP_FORMAT = '"$" #,##0.00;[Red]("$" #,##0.00);"$" 0.00'
DATE_FORMAT = "dd/mm/yyyy"
DATETIME_FORMAT = "dd/mm/yyyy hh:mm:ss"
HEADER = "44251A"
RED = "9D261C"

PAYMENT_COLUMNS = [
    ("ID cobro", "id", 39), ("Fecha y hora (Bogotá)", "paid_at", 24), ("Método", "method_label", 22),
    ("Código método", "method", 24), ("Venta cobrada (COP)", "amount", 24), ("Recibido (COP)", "received", 22),
    ("Cambio (COP)", "change", 20), ("Canal", "channel", 16), ("Mesa", "table", 10),
    ("Cajero", "cashier", 30), ("Referencia", "reference", 32), ("ID caja", "register_id", 39),
    ("Estado caja", "register_status", 17), ("ID sesión", "session_id", 39), ("ID pedido online", "order_id", 39),
]
CLOSURE_COLUMNS = [
    ("ID caja", "id", 39), ("Responsable", "cashier", 30), ("Apertura", "opened_at", 24), ("Cierre", "closed_at", 24),
    ("Venta turno (COP)", "total", 23), ("Venta en semana (COP)", "week_total", 26),
    ("Efectivo", "cash", 20), ("Tarjeta", "card", 20), ("Transferencias", "transfer", 23), ("Otros", "other", 20),
    ("Cobros turno", "count", 17), ("Cobros semana", "week_count", 18), ("Base inicial", "opening_amount", 20),
    ("Retiros", "withdrawals", 20), ("Esperado registrado", "expected_cash", 23), ("Contado", "counted_cash", 20),
    ("Diferencia registrada", "difference", 23), ("Esperado recalculado", "computed_expected", 24),
    ("Diferencia conciliación", "reconciliation_difference", 26),
    ("Fecha corrección", "edited_at", 24), ("Corregido por", "edited_by", 30), ("Motivo corrección", "edit_reason", 40),
]
MOVEMENT_COLUMNS = [
    ("ID movimiento", "id", 39), ("Fecha y hora", "created_at", 24), ("Tipo", "type", 18),
    ("Monto (COP)", "amount", 20), ("Cajero", "cashier", 30), ("Beneficiario", "recipient", 30),
    ("Motivo", "reason", 40), ("ID caja", "register_id", 39),
]
DAILY_COLUMNS = [
    ("Día", "date", 15), ("Cobros", "count", 12), ("Efectivo", "cash", 21),
    ("Tarjeta", "card", 21), ("Transferencias", "transfer", 21), ("Otros", "other", 21), ("Total cobrado", "total", 23),
]


def write_cell(cell, value):
    if isinstance(value, datetime):
        # Excel stores naive local wall time. All report datetimes already are Bogotá.
        cell.value = value.replace(tzinfo=None)
        cell.number_format = DATETIME_FORMAT
    elif isinstance(value, date):
        cell.value = value
        cell.number_format = DATE_FORMAT
    elif isinstance(value, Decimal):
        cell.value = value
        cell.number_format = COP_FORMAT
    elif isinstance(value, str):
        # User-entered references/names must not become Excel formulas.
        cell.value = value
        cell.data_type = "s"
    elif isinstance(value, bool):
        cell.value = "Sí" if value else "No"
        cell.data_type = "s"
    else:
        cell.value = value
    cell.alignment = Alignment(vertical="center")


def sheet_table(ws, title, note, columns, rows, table_name):
    ws.sheet_view.showGridLines = False
    ws["A1"] = title
    ws["A1"].font = Font(name="Arial", size=16, bold=True, color=RED)
    ws["A2"] = note
    ws["A2"].font = Font(name="Arial", size=10, italic=True, color="666666")
    ws.merge_cells(start_row=1,start_column=1,end_row=1,end_column=max(2,len(columns)))
    ws.merge_cells(start_row=2,start_column=1,end_row=2,end_column=max(2,len(columns)))
    ws.row_dimensions[1].height = 25
    ws.row_dimensions[2].height = 22
    for i,(label,key,width) in enumerate(columns,1):
        cell=ws.cell(4,i,label)
        cell.fill=PatternFill("solid",fgColor=HEADER)
        cell.font=Font(name="Arial",bold=True,color="FFFFFF",size=10)
        cell.alignment=Alignment(wrap_text=True,vertical="center")
        ws.column_dimensions[get_column_letter(i)].width=width
    ws.row_dimensions[4].height=30
    for number,row in enumerate(rows,5):
        for i,(_,key,_) in enumerate(columns,1):
            cell=ws.cell(number,i)
            write_cell(cell,row.get(key))
            cell.font=Font(name="Arial",size=10,color="222222")
        ws.row_dimensions[number].height=16
    if rows:
        ref=f"A4:{get_column_letter(len(columns))}{4+len(rows)}"
        table=Table(displayName=table_name,ref=ref)
        table.tableStyleInfo=TableStyleInfo(name="TableStyleMedium3",showFirstColumn=False,showLastColumn=False,showRowStripes=True,showColumnStripes=False)
        ws.add_table(table)
    else:
        ws["A5"]="Sin registros"
    ws.freeze_panes="A5"
    ws.sheet_properties.pageSetUpPr.fitToPage=True
    ws.page_setup.orientation="landscape"
    ws.page_setup.fitToWidth=1
    ws.page_setup.fitToHeight=0
    ws.print_title_rows="1:4"


def build_workbook(report):
    wb=Workbook()
    ws=wb.active
    ws.title="Resumen"
    period=f"{report['start'].strftime('%d/%m/%Y')} — {report['end'].strftime('%d/%m/%Y')}"
    sheet_table(ws,"Ventas cobradas por día",f"Semana {period} | COP | Fecha de pago, hora Bogotá", DAILY_COLUMNS,report["days"],"VentasDiarias")
    last=5+len(report["days"])
    total=report["totals"]
    write_cell(ws.cell(last,1),"TOTAL SEMANA")
    for i,(_,key,_) in enumerate(DAILY_COLUMNS[1:],2):
        write_cell(ws.cell(last,i),total[key])
    for cell in ws[last]:
        cell.font=Font(name="Arial",bold=True,color="FFFFFF")
        cell.fill=PatternFill("solid",fgColor=HEADER)
    ws.cell(last+2,1,"Retiros de la semana")
    write_cell(ws.cell(last+2,3),report["withdrawals"])
    ws.cell(last+3,1,"Cierres de caja")
    ws.cell(last+3,3,len(report["closures"]))
    ws.merge_cells(start_row=last+5,start_column=1,end_row=last+5,end_column=7)
    ws.cell(last+5,1,"Fuente: cobros registrados en Caja. No incluye pedidos pendientes ni calcula utilidad/impuestos.")
    ws.merge_cells(start_row=last+6,start_column=1,end_row=last+6,end_column=7)
    ws.cell(last+6,1,"Los cierres incluyen turnos completos y pueden contener cobros fuera de la semana. No sumar sus totales a ventas.")
    method_header = last + 9
    for col, label in enumerate(("Medio de pago", "Cobros", "Total (COP)"), 1):
        cell = ws.cell(method_header, col, label)
        cell.font = Font(name="Arial", bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor=HEADER)
    for idx, method in enumerate(report["methods"], method_header + 1):
        for col, val in enumerate((method["label"], method["count"], method["amount"]), 1):
            write_cell(ws.cell(idx, col), val)
    ws.column_dimensions["A"].width = 27
    for i,title,note,cols,rows,table in [
        (1,"Ventas semana","Un registro por cobro registrado en Caja; todos los medios de pago.", PAYMENT_COLUMNS,report["payments"],"CobrosSemana"),
        (2,"Cierres","Cajas cerradas en la semana; las cifras del turno son completas, incluso si cruzan fechas.",CLOSURE_COLUMNS,report["closures"],"CajasCerradas"),
        (3,"Retiros semana","Movimientos registrados en la semana; los retiros no son ventas.",MOVEMENT_COLUMNS,report["movements"],"MovimientosSemana"),
        (4,"Cobros de cierres","Detalle de los turnos cerrados. Puede repetir cobros de Ventas semana: no sumar de nuevo.",PAYMENT_COLUMNS+[("Está en semana","in_week",18)],report["closure_payments"],"CobrosCierres"),
        (5,"Retiros de cierres","Movimientos de los turnos cerrados, incluidos los de fechas anteriores.",MOVEMENT_COLUMNS+[("Está en semana","in_week",18)],report["closure_movements"],"MovimientosCierres"),
    ]:
        sheet_table(wb.create_sheet(title),title,note,cols,rows,table)
    output=BytesIO()
    wb.save(output)
    return output.getvalue()
