
import os
from typing import Optional

import httpx
from fastapi import FastAPI, Header, HTTPException, Depends
from pydantic import BaseModel, Field


# ==========================================
# 1. 환경변수 설정
# ==========================================

SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")
SUPABASE_SECRET_KEY = os.getenv("SUPABASE_SECRET_KEY", "")
API_SECRET = os.getenv("API_SECRET", "")


# ==========================================
# 2. FastAPI 기본 설정
# ==========================================

app = FastAPI(
    title="Hana Railroad Corporation API",
    description="하나철도공사 Roblox 및 Discord 연동 API",
    version="1.0.0",
)


# ==========================================
# 3. API 인증
# ==========================================

def require_api_key(
    x_api_key: Optional[str] = Header(default=None)
):
    if not API_SECRET:
        raise HTTPException(
            status_code=503,
            detail="API_SECRET 환경변수가 설정되지 않았습니다."
        )

    if not x_api_key or x_api_key != API_SECRET:
        raise HTTPException(
            status_code=401,
            detail="API 인증에 실패했습니다."
        )


# ==========================================
# 4. Supabase 환경변수 확인
# ==========================================

def require_supabase():
    if not SUPABASE_URL or not SUPABASE_SECRET_KEY:
        raise HTTPException(
            status_code=503,
            detail="Supabase 환경변수가 설정되지 않았습니다."
        )


# ==========================================
# 5. Supabase 데이터 조회
# ==========================================

async def supabase_get(table: str, params: dict):
    require_supabase()

    headers = {
        "apikey": SUPABASE_SECRET_KEY,
        "Accept": "application/json",
    }

    url = f"{SUPABASE_URL}/rest/v1/{table}"

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(
                url,
                headers=headers,
                params=params,
            )

        if response.status_code >= 400:
            # 인증정보와 내부 응답 내용은 외부에 공개하지 않음
            raise HTTPException(
                status_code=502,
                detail=f"Supabase 조회 실패 (HTTP {response.status_code})"
            )

        return response.json()

    except httpx.RequestError:
        raise HTTPException(
            status_code=502,
            detail="Supabase 서버에 연결할 수 없습니다."
        )


# ==========================================
# 6. 직원 인증 요청 모델
# ==========================================

class EmployeeVerifyRequest(BaseModel):
    roblox_user_id: int = Field(gt=0)


# ==========================================
# 7. 기본 상태 확인
# ==========================================

@app.get("/")
async def root():
    return {
        "service": "Hana Railroad Corporation API",
        "status": "running",
        "version": "1.0.0"
    }


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "service": "hrc-api"
    }


# ==========================================
# 8. 데이터베이스 연결 확인
# ==========================================

@app.get(
    "/api/v1/database/check",
    dependencies=[Depends(require_api_key)]
)
async def database_check():

    rows = await supabase_get(
        "employees",
        {
            "select": "employee_number",
            "limit": "1"
        }
    )

    return {
        "database": "connected",
        "employees_table": "accessible",
        "sample_rows": len(rows)
    }


# ==========================================
# 9. 직원 계정 인증
# ==========================================

@app.post(
    "/api/v1/employees/verify",
    dependencies=[Depends(require_api_key)]
)
async def verify_employee(payload: EmployeeVerifyRequest):

    rows = await supabase_get(
        "employees",
        {
            "select": (
                "employee_number,"
                "roblox_user_id,"
                "employee_name,"
                "department,"
                "position,"
                "grade,"
                "employment_status"
            ),
            "roblox_user_id": f"eq.{payload.roblox_user_id}",
            "limit": "1"
        }
    )

    if not rows:
        return {
            "verified": False,
            "message": "등록된 직원 계정을 찾을 수 없습니다."
        }

    employee = rows[0]

    status = str(
        employee.get("employment_status", "")
    ).lower()

    if status not in ("재직", "active", "employed", "정상"):
        return {
            "verified": False,
            "message": "현재 재직 상태가 아니거나 계정 확인이 필요합니다."
        }

    return {
        "verified": True,
        "employee": employee
    }


# ==========================================
# 10. 직원 목록 조회
# ==========================================

@app.get(
    "/api/v1/employees",
    dependencies=[Depends(require_api_key)]
)
async def list_employees(limit: int = 50):

    safe_limit = max(1, min(limit, 100))

    rows = await supabase_get(
        "employees",
        {
            "select": (
                "employee_number,"
                "roblox_user_id,"
                "discord_user_id,"
                "employee_name,"
                "department,"
                "position,"
                "grade,"
                "employment_status"
            ),
            "limit": str(safe_limit),
            "order": "employee_number.asc"
        }
    )

    return {
        "count": len(rows),
        "employees": rows
    }
