from datetime import date
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import JSONResponse
from fastapi.encoders import jsonable_encoder
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.dependencies import get_current_user
from .service import load_week, load_closure
from .excel import build_workbook

router=APIRouter(prefix="/api/accounting",tags=["Contabilidad"])


def require_accounting(user=Depends(get_current_user)):
    if not user.is_active or not user.role or user.role.name not in ("Contador","Administrador"):
        raise HTTPException(403,"Solo Contador o Administrador pueden consultar contabilidad.")
    return user


def validate_week(week):
    if week is not None and not 1900 <= week.year <= 9998:
        raise HTTPException(422, "Selecciona una fecha entre 1900 y 9998.")
    return week


def report_response(data):
    return JSONResponse(jsonable_encoder(data),headers={"Cache-Control":"no-store"})


@router.get("/weekly")
def weekly(week: date | None=None, db: Session=Depends(get_db), user=Depends(require_accounting)):
    data=load_week(db,validate_week(week))
    # Full-turn detail is retrieved on demand or in the XLSX, not duplicated in the list.
    data.pop("closure_payments")
    data.pop("closure_movements")
    return report_response(data)


@router.get("/closures/{register_id}")
def closure(register_id: UUID, week: date | None=None, db: Session=Depends(get_db), user=Depends(require_accounting)):
    data=load_closure(db,register_id,validate_week(week))
    if not data:
        raise HTTPException(404,"Cierre de caja no encontrado.")
    return report_response(data)


@router.get("/weekly/excel")
def export_excel(week: date | None=None, db: Session=Depends(get_db), user=Depends(require_accounting)):
    data=load_week(db,validate_week(week))
    content=build_workbook(data)
    filename=f"Ventas_{data['start'].isoformat()}_a_{data['end'].isoformat()}.xlsx"
    return Response(content,media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition":f'attachment; filename="{filename}"',"Cache-Control":"no-store"})
