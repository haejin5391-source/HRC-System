
import os
import secrets
from typing import Optional

import httpx
from fastapi import FastAPI, Header, HTTPException, Depends
from pydantic import BaseModel, Field


app = FastAPI(
    title="Hana Railroad Corporation API",
    description="하나철도공사 Roblox 및 Discord 통합 연동 API",
    version="1.2.0"
)


# ==========================================
# 환경변수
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
# API 인증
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
        x_api_key, expected
    ):
        raise HTTPException(
            status_code=401,
            detail="API 인증에 실패했습니다."
        )


# ==========================================
# Supabase 공통 헤더
# ==========================================

def supabase_headers():
    _, key = get_supabase_settings()

    return {
        "apikey": key,
        "Accept": "application/json",
        "Accept-Profile": "public",
        "Content-Profile": "public"
    }


# ==========================================
# Supabase 데이터 조회
# ==========================================

async def supabase_get(table: str, params: dict):
    supabase_url, _ = get_supabase_settings()

    headers = supabase_headers()
    url = f"{supabase_url}/rest/v1/{table}"

    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await client.get(
                url,
                headers=headers,
                params=params
            )

        if response.status_code >= 400:
            raise HTTPException(
                status_code=502,
                detail={
                    "message": "Supabase 조회 실패",
                    "http_status": response.status_code,
                    "supabase_error": response.text[:1000]
                }
            )

        return response.json()

    except httpx.RequestError as error:
        raise HTTPException(
            status_code=502,
            detail={
                "message": "Supabase 서버 연결 실패",
                "error_type": type(error).__name__
            }
        )


# ==========================================
# Supabase 직원 등록
# ==========================================

async def supabase_insert(table: str, data: dict):
    supabase_url, _ = get_supabase_settings()

    headers = supabase_headers()
    headers["Prefer"] = "return=representation"

    url = f"{supabase_url}/rest/v1/{table}"

    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await client.post(
                url,
                headers=headers,
                json=data
            )

        if response.status_code == 409:
            raise HTTPException(
                status_code=409,
                detail="이미 등록된 직원번호 또는 계정입니다."
            )

        if response.status_code >= 400:
            raise HTTPException(
                status_code=502,
                detail={
                    "message": "Supabase 등록 실패",
                    "http_status": response.status_code,
                    "supabase_error": response.text[:1000]
                }
            )

        return response.json()

    except httpx.RequestError as error:
        raise HTTPException(
            status_code=502,
            detail={
                "message": "Supabase 서버 연결 실패",
                "error_type": type(error).__name__
            }
        )


# ==========================================
# Roblox 공식 사용자 정보 조회
# ==========================================

async def get_roblox_user(roblox_user_id: int):

    url = (
        "https://users.roblox.com/v1/users/"
        f"{roblox_user_id}"
    )

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(
                url,
                headers={
                    "User-Agent": "HanaRailroadCorporation-API/1.2"
                }
            )

        if response.status_code == 404:
            raise HTTPException(
                status_code=404,
                detail="해당 Roblox 사용자 ID의 계정을 찾을 수 없습니다."
            )

        if response.status_code == 429:
            raise HTTPException(
                status_code=503,
                detail="Roblox API 요청이 많습니다. 잠시 후 다시 시도해 주세요."
            )

        if response.status_code >= 500:
            raise HTTPException(
                status_code=502,
                detail="Roblox 서버에서 오류가 발생했습니다."
            )

        if response.status_code != 200:
            raise HTTPException(
                status_code=502,
                detail={
                    "message": "Roblox 사용자 조회 실패",
                    "http_status": response.status_code
                }
            )

        user = response.json()

        returned_id = user.get("id")
        username = user.get("name")

        if returned_id != roblox_user_id:
            raise HTTPException(
                status_code=400,
                detail="Roblox 사용자 ID가 일치하지 않습니다."
            )

        if not isinstance(username, str) or not username.strip():
            raise HTTPException(
                status_code=502,
                detail="Roblox 사용자 이름을 확인할 수 없습니다."
            )

        return {
            "roblox_user_id": returned_id,
            "username": username
        }

    except httpx.RequestError:
        raise HTTPException(
            status_code=502,
            detail="Roblox API 서버에 연결할 수 없습니다."
        )


# ==========================================
# 요청 데이터 모델
# ==========================================

class EmployeeVerifyRequest(BaseModel):
    roblox_user_id: int = Field(gt=0)


class EmployeeCreateRequest(BaseModel):

    employee_number: str = Field(
        min_length=3,
        max_length=30
    )

    roblox_user_id: int = Field(gt=0)

    department: Optional[str] = Field(
        default=None,
        max_length=100
    )

    position: Optional[str] = Field(
        default=None,
        max_length=100
    )

    grade: Optional[str] = Field(
        default=None,
        max_length=30
    )

    discord_user_id: Optional[str] = Field(
        default=None,
        max_length=30
    )

    employment_status: str = Field(
        default="재직",
        max_length=20
    )


# ==========================================
# 기본 API
# ==========================================

@app.get("/")
async def root():
    return {
        "service": "Hana Railroad Corporation API",
        "status": "running",
        "version": "1.2.0"
    }


@app.get("/health")
async def health():
    return {
        "service": "hrc-api",
        "status": "ok"
    }


# ==========================================
# 환경변수 확인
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
# 데이터베이스 연결 확인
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
# 직원 등록
# ==========================================

@app.post(
    "/api/v1/employees",
    dependencies=[Depends(require_api_key)]
)
async def create_employee(payload: EmployeeCreateRequest):

    employee_number = payload.employee_number.strip()

    if not employee_number:
        raise HTTPException(
            status_code=400,
            detail="직원번호를 입력해 주세요."
        )

    if payload.employment_status not in (
        "재직",
        "휴직",
        "퇴직",
        "대기"
    ):
        raise HTTPException(
            status_code=400,
            detail="올바르지 않은 재직 상태입니다."
        )

    # 1. Roblox 공식 API에서 사용자 조회
    roblox_user = await get_roblox_user(
        payload.roblox_user_id
    )

    # 2. Roblox에서 반환된 이름과 ID 사용
    data = {
        "employee_number": employee_number,
        "employee_name": roblox_user["username"],
        "roblox_user_id": roblox_user["roblox_user_id"],
        "discord_user_id": (
            payload.discord_user_id.strip()
            if payload.discord_user_id
            else None
        ),
        "department": payload.department.strip()
        if payload.department else None,
        "position": payload.position.strip()
        if payload.position else None,
        "grade": payload.grade.strip()
        if payload.grade else None,
        "employment_status": payload.employment_status
    }

    # 3. Supabase에 직원 등록
    rows = await supabase_insert(
        "employees",
        data
    )

    if not rows:
        raise HTTPException(
            status_code=502,
            detail="직원 등록 결과를 확인할 수 없습니다."
        )

    return {
        "success": True,
        "message": "하나철도공사 직원 등록이 완료되었습니다.",
        "roblox_verified": True,
        "employee": rows[0]
    }


# ==========================================
# 직원 목록 조회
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


# ==========================================
# Roblox 직원 인증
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

    if employee.get("employment_status") != "재직":
        return {
            "verified": False,
            "message": "현재 재직 상태가 아닙니다."
        }

    return {
        "verified": True,
        "employee": employee
    }
