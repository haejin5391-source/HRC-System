import os
from typing import Optional

import httpx
from fastapi import FastAPI, Header, HTTPException, Depends
from pydantic import BaseModel, Field

SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
API_SECRET = os.getenv("API_SECRET", "")

app = FastAPI(
    title="Hana Railroad Corporation API",
    description="하나철도공사 Roblox 및 Discord 연동 API",
    version="0.1.0",
)

def require_api_key(x_api_key: Optional[str] = Header(default=None)):
    if not API_SECRET:
        raise HTTPException(status_code=503, detail="API_SECRET 환경변수가 설정되지 않았습니다.")
    if x_api_key != API_SECRET:
        raise HTTPException(status_code=401, detail="인증에 실패했습니다.")

def require_supabase():
    if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
        raise HTTPException(
            status_code=503,
            detail="Supabase 환경변수(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY)가 설정되지 않았습니다.",
        )

async def supabase_get(table: str, params: dict):
    require_supabase()
    headers = {
        "apikey": SUPABASE_SERVICE_ROLE_KEY,
        "Authorization": f"Bearer {SUPABASE_SERVICE_ROLE_KEY}",
        "Accept": "application/json",
    }
    url = f"{SUPABASE_URL}/rest/v1/{table}"
    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.get(url, headers=headers, params=params)
    if response.status_code >= 400:
        # Do not expose credentials or internal response headers.
        raise HTTPException(status_code=502, detail="데이터베이스 조회에 실패했습니다. 테이블과 열 이름을 확인하세요.")
    return response.json()

class EmployeeVerifyRequest(BaseModel):
    roblox_user_id: int = Field(gt=0)

@app.get("/")
async def root():
    return {"service": "Hana Railroad Corporation API", "status": "running"}

@app.get("/health")
async def health():
    return {"status": "ok", "service": "hrc-api"}

@app.get("/api/v1/database/check", dependencies=[Depends(require_api_key)])
async def database_check():
    rows = await supabase_get("employees", {"select": "employee_number", "limit": "1"})
    return {"database": "connected", "employees_table": "accessible", "sample_rows": len(rows)}

@app.post("/api/v1/employees/verify", dependencies=[Depends(require_api_key)])
async def verify_employee(payload: EmployeeVerifyRequest):
    rows = await supabase_get(
        "employees",
        {
            "select": "employee_number,roblox_user_id,employee_name,department,position,grade,employment_status",
            "roblox_user_id": f"eq.{payload.roblox_user_id}",
            "limit": "1",
        },
    )
    if not rows:
        return {"verified": False, "message": "등록된 직원 계정을 찾을 수 없습니다."}

    employee = rows[0]
    status = str(employee.get("employment_status", "")).lower()
    if status not in ("재직", "active", "employed", "정상"):
        return {
            "verified": False,
            "message": "현재 재직 상태가 아니거나 계정 확인이 필요합니다.",
        }

    return {"verified": True, "employee": employee}

@app.get("/api/v1/employees", dependencies=[Depends(require_api_key)])
async def list_employees(limit: int = 50):
    safe_limit = max(1, min(limit, 100))
    rows = await supabase_get(
        "employees",
        {
            "select": "employee_number,roblox_user_id,discord_user_id,employee_name,department,position,grade,employment_status",
            "limit": str(safe_limit),
            "order": "employee_number.asc",
        },
    )
    return {"count": len(rows), "employees": rows}
