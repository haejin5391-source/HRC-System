
import os
import secrets
from typing import Optional

import httpx
from fastapi import FastAPI, Header, HTTPException, Depends
from pydantic import BaseModel, Field


# =========================================================
# 1. 기본 설정
# =========================================================

app = FastAPI(
    title="Hana Railroad Corporation API",
    description="하나철도공사 통합 운영 API",
    version="1.3.0"
)

ROBLOX_API_URL = "https://users.roblox.com/v1/users"

VALID_GRADES = [
    "1급",
    "2급",
    "3급",
    "4급",
    "5급",
    "6급"
]

VALID_EMPLOYMENT_STATUSES = [
    "재직",
    "휴직",
    "퇴직",
    "대기"
]


# =========================================================
# 2. 환경변수
# =========================================================

def get_env(name: str) -> str:
    value = os.getenv(name)

    if not value:
        raise HTTPException(
            status_code=503,
            detail=f"서버 환경변수 {name}이 설정되지 않았습니다."
        )

    return value


def get_supabase_settings():
    url = get_env("SUPABASE_URL").rstrip("/")
    secret_key = get_env("SUPABASE_SECRET_KEY")

    return url, secret_key


# =========================================================
# 3. API 키 인증
# =========================================================

async def require_api_key(
    x_api_key: Optional[str] = Header(default=None, alias="x-api-key")
):
    api_secret = get_env("API_SECRET")

    if not x_api_key or not secrets.compare_digest(
        x_api_key,
        api_secret
    ):
        raise HTTPException(
            status_code=401,
            detail="API 인증에 실패했습니다."
        )

    return True


# =========================================================
# 4. Supabase 공통 기능
# =========================================================

def supabase_headers():
    _, secret_key = get_supabase_settings()

    return {
        "apikey": secret_key,
        "Accept": "application/json",
        "Content-Type": "application/json",
        "Accept-Profile": "public",
        "Content-Profile": "public"
    }


def handle_supabase_error(response: httpx.Response):
    try:
        error_data = response.json()
    except Exception:
        error_data = response.text

    raise HTTPException(
        status_code=response.status_code,
        detail={
            "message": "Supabase 요청 실패",
            "supabase_error": error_data
        }
    )


async def supabase_get(
    table: str,
    params: dict = None
):
    url, _ = get_supabase_settings()

    async with httpx.AsyncClient(timeout=20.0) as client:
        response = await client.get(
            f"{url}/rest/v1/{table}",
            headers=supabase_headers(),
            params=params or {}
        )

    if not response.is_success:
        handle_supabase_error(response)

    return response.json()


async def supabase_insert(
    table: str,
    data: dict
):
    url, _ = get_supabase_settings()

    headers = supabase_headers()
    headers["Prefer"] = "return=representation"

    async with httpx.AsyncClient(timeout=20.0) as client:
        response = await client.post(
            f"{url}/rest/v1/{table}",
            headers=headers,
            json=data
        )

    if not response.is_success:
        handle_supabase_error(response)

    return response.json()


async def supabase_patch(
    table: str,
    filters: dict,
    data: dict
):
    url, _ = get_supabase_settings()

    headers = supabase_headers()
    headers["Prefer"] = "return=representation"

    async with httpx.AsyncClient(timeout=20.0) as client:
        response = await client.patch(
            f"{url}/rest/v1/{table}",
            headers=headers,
            params=filters,
            json=data
        )

    if not response.is_success:
        handle_supabase_error(response)

    return response.json()


# =========================================================
# 5. Roblox 계정 조회 및 검증
# =========================================================

async def get_roblox_user(roblox_user_id: int):
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(
                f"{ROBLOX_API_URL}/{roblox_user_id}"
            )

        if response.status_code == 404:
            raise HTTPException(
                status_code=404,
                detail="존재하지 않는 Roblox 계정입니다."
            )

        if response.status_code == 429:
            raise HTTPException(
                status_code=503,
                detail="Roblox API 요청이 많습니다. 잠시 후 다시 시도하세요."
            )

        if response.status_code >= 500:
            raise HTTPException(
                status_code=503,
                detail="Roblox 서버에 일시적인 문제가 발생했습니다."
            )

        if not response.is_success:
            raise HTTPException(
                status_code=502,
                detail="Roblox 계정 조회에 실패했습니다."
            )

        user_data = response.json()

        returned_id = user_data.get("id")
        username = user_data.get("name")

        if returned_id != roblox_user_id or not username:
            raise HTTPException(
                status_code=400,
                detail="Roblox 계정 정보가 올바르지 않습니다."
            )

        return {
            "roblox_user_id": returned_id,
            "username": username
        }

    except httpx.RequestError:
        raise HTTPException(
            status_code=503,
            detail="Roblox API에 연결할 수 없습니다."
        )


# =========================================================
# 6. 데이터 모델
# =========================================================

class EmployeeCreateRequest(BaseModel):
    employee_number: str = Field(min_length=1, max_length=30)
    roblox_user_id: int = Field(gt=0)

    department: Optional[str] = None
    position: str = Field(min_length=1, max_length=50)
    grade: str

    discord_user_id: Optional[str] = None
    employment_status: str = "재직"


class EmployeeUpdateRequest(BaseModel):
    grade: Optional[str] = Field(default=None, max_length=10)
    position: Optional[str] = Field(default=None, max_length=50)


# =========================================================
# 7. 직원 등록 API
# =========================================================

@app.post("/api/v1/employees")
async def create_employee(
    request: EmployeeCreateRequest,
    authenticated: bool = Depends(require_api_key)
):
    if request.grade not in VALID_GRADES:
        raise HTTPException(
            status_code=400,
            detail="올바르지 않은 직급입니다. 1급부터 6급까지 입력하세요."
        )

    if request.employment_status not in VALID_EMPLOYMENT_STATUSES:
        raise HTTPException(
            status_code=400,
            detail="올바르지 않은 재직 상태입니다."
        )

    roblox_user = await get_roblox_user(
        request.roblox_user_id
    )

    employee_data = {
        "employee_number": request.employee_number,
        "roblox_user_id": roblox_user["roblox_user_id"],
        "employee_name": roblox_user["username"],
        "department": request.department,
        "position": request.position.strip(),
        "grade": request.grade,
        "discord_user_id": request.discord_user_id,
        "employment_status": request.employment_status
    }

    result = await supabase_insert(
        "employees",
        employee_data
    )

    return {
        "success": True,
        "message": "하나철도공사 직원 등록이 완료되었습니다.",
        "roblox_verified": True,
        "employee": result[0] if result else None
    }


# =========================================================
# 8. 직원 전체 조회 API
# =========================================================

@app.get("/api/v1/employees")
async def get_employees(
    authenticated: bool = Depends(require_api_key)
):
    employees = await supabase_get(
        "employees",
        {
            "select": "*",
            "order": "created_at.asc",
            "limit": "500"
        }
    )

    return {
        "success": True,
        "count": len(employees),
        "employees": employees
    }


# =========================================================
# 9. 특정 직원 조회 API
# =========================================================

@app.get("/api/v1/employees/{employee_number}")
async def get_employee(
    employee_number: str,
    authenticated: bool = Depends(require_api_key)
):
    employees = await supabase_get(
        "employees",
        {
            "select": "*",
            "employee_number": f"eq.{employee_number}",
            "limit": "1"
        }
    )

    if not employees:
        raise HTTPException(
            status_code=404,
            detail="해당 직원 정보를 찾을 수 없습니다."
        )

    return {
        "success": True,
        "employee": employees[0]
    }


# =========================================================
# 10. 직원 직급 및 직책 수정 API
# =========================================================

@app.patch("/api/v1/employees/{employee_number}")
async def update_employee(
    employee_number: str,
    request: EmployeeUpdateRequest,
    authenticated: bool = Depends(require_api_key)
):
    update_data = request.model_dump(exclude_unset=True)

    if not update_data:
        raise HTTPException(
            status_code=400,
            detail="수정할 직급 또는 직책을 입력하세요."
        )

    if "grade" in update_data:
        if update_data["grade"] not in VALID_GRADES:
            raise HTTPException(
                status_code=400,
                detail="올바르지 않은 직급입니다. 1급부터 6급까지 입력하세요."
            )

    if "position" in update_data:
        position = update_data["position"]

        if position is None or not position.strip():
            raise HTTPException(
                status_code=400,
                detail="직책은 비워둘 수 없습니다."
            )

        update_data["position"] = position.strip()

    employees = await supabase_patch(
        "employees",
        {
            "employee_number": f"eq.{employee_number}"
        },
        update_data
    )

    if not employees:
        raise HTTPException(
            status_code=404,
            detail="수정할 직원을 찾을 수 없습니다."
        )

    return {
        "success": True,
        "message": "직원의 직급 및 직책이 수정되었습니다.",
        "updated_fields": list(update_data.keys()),
        "employee": employees[0]
    }


# =========================================================
# 11. Roblox 직원 인증 API
# =========================================================

@app.post("/api/v1/employees/verify")
async def verify_employee(
    roblox_user_id: int,
    authenticated: bool = Depends(require_api_key)
):
    employees = await supabase_get(
        "employees",
        {
            "select": "*",
            "roblox_user_id": f"eq.{roblox_user_id}",
            "limit": "1"
        }
    )

    if not employees:
        return {
            "success": True,
            "verified": False,
            "message": "등록된 직원이 아닙니다."
        }

    employee = employees[0]

    if employee["employment_status"] != "재직":
        return {
            "success": True,
            "verified": False,
            "message": "현재 재직 중인 직원이 아닙니다.",
            "employee": employee
        }

    return {
        "success": True,
        "verified": True,
        "message": "하나철도공사 직원 인증에 성공했습니다.",
        "employee": employee
    }


# =========================================================
# 12. 데이터베이스 연결 확인 API
# =========================================================

@app.get("/api/v1/database/check")
async def database_check(
    authenticated: bool = Depends(require_api_key)
):
    try:
        employees = await supabase_get(
            "employees",
            {
                "select": "employee_number",
                "limit": "1"
            }
        )

        return {
            "success": True,
            "database": "connected",
            "employees_table": "accessible",
            "sample_rows": len(employees)
        }

    except HTTPException:
        raise

    except Exception:
        raise HTTPException(
            status_code=503,
            detail="데이터베이스 연결 확인에 실패했습니다."
        )


# =========================================================
# 13. 환경변수 설정 확인 API
# =========================================================

@app.get("/api/v1/config/check")
async def config_check():
    return {
        "success": True,
        "supabase_url_configured": bool(
            os.getenv("SUPABASE_URL")
        ),
        "supabase_secret_key_configured": bool(
            os.getenv("SUPABASE_SECRET_KEY")
        ),
        "api_secret_configured": bool(
            os.getenv("API_SECRET")
        )
    }


# =========================================================
# 14. 기본 상태 확인 API
# =========================================================

@app.get("/")
async def root():
    return {
        "success": True,
        "service": "Hana Railroad Corporation API",
        "version": "1.3.0",
        "status": "running"
    }


@app.get("/health")
async def health():
    return {
        "status": "healthy"
    }
