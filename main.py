
import os
import secrets
from typing import Optional

import httpx
from fastapi import FastAPI, Header, HTTPException, Depends
from pydantic import BaseModel, Field


# ==========================================
# 1. 하나철도공사 API 기본 설정
# ==========================================

app = FastAPI(
    title="Hana Railroad Corporation API",
    description="하나철도공사 Roblox 및 Discord 통합 연동 API",
    version="1.0.0"
)


# ==========================================
# 2. 환경변수 관리
# ==========================================

def get_env(name: str) -> str:
    return os.getenv(name, "").strip()


def get_supabase_settings():

    url = get_env("SUPABASE_URL").rstrip("/")
    key = get_env("SUPABASE_SECRET_KEY")

    if not url or not key:
        raise HTTPException(
            status_code=503,
            detail="Supabase 환경변수가 설정되지 않았습니다."
        )

    if not url.startswith("https://"):
        raise HTTPException(
            status_code=503,
            detail="SUPABASE_URL 형식을 확인해 주세요."
        )

    return url, key


# ==========================================
# 3. API 인증
# ==========================================

def require_api_key(
    x_api_key: Optional[str] = Header(default=None)
):

    expected = get_env("API_SECRET")

    if not expected:
        raise HTTPException(
            status_code=503,
            detail="API_SECRET 환경변수가 설정되지 않았습니다."
        )

    if not x_api_key or not secrets.compare_digest(
        x_api_key,
        expected
    ):
        raise HTTPException(
            status_code=401,
            detail="API 인증에 실패했습니다."
        )


# ==========================================
# 4. Supabase 데이터베이스 연결
# ==========================================

async def supabase_get(table: str, params: dict):

    supabase_url, supabase_key = get_supabase_settings()

    headers = {
        "apikey": supabase_key,
        "Accept": "application/json",
        "Accept-Profile": "public"
    }

    url = f"{supabase_url}/rest/v1/{table}"

    try:

        async with httpx.AsyncClient(timeout=20.0) as client:

            response = await client.get(
                url,
                headers=headers,
                params=params
            )

        # Supabase 오류 상세 확인
        if response.status_code >= 400:

            raise HTTPException(
                status_code=502,
                detail={
                    "message": "Supabase 조회 실패",
                    "http_status": response.status_code,
                    "supabase_error": response.text[:1000]
                }
            )

        try:
            return response.json()

        except ValueError:

            raise HTTPException(
                status_code=502,
                detail="Supabase 응답을 JSON으로 처리할 수 없습니다."
            )

    except httpx.RequestError as error:

        raise HTTPException(
            status_code=502,
            detail={
                "message": "Supabase 서버 연결 실패",
                "error_type": type(error).__name__
            }
        )


# ==========================================
# 5. 직원 인증 요청 모델
# ==========================================

class EmployeeVerifyRequest(BaseModel):

    roblox_user_id: int = Field(gt=0)


# ==========================================
# 6. 기본 서버 상태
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
        "service": "hrc-api",
        "status": "ok"
    }


# ==========================================
# 7. 환경변수 진단
# ==========================================

@app.get(
    "/api/v1/config/check",
    dependencies=[Depends(require_api_key)]
)
async def config_check():

    return {
        "supabase_url_configured": bool(
            get_env("SUPABASE_URL")
        ),
        "supabase_secret_key_configured": bool(
            get_env("SUPABASE_SECRET_KEY")
        ),
        "api_secret_configured": bool(
            get_env("API_SECRET")
        )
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
async def verify_employee(
    payload: EmployeeVerifyRequest
):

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
    ).strip().lower()

    if status not in (
        "재직",
        "active",
        "employed",
        "정상"
    ):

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
