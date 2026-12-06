
import os
import secrets
import json
from datetime import datetime, timedelta, timezone
from typing import Optional

import httpx
from fastapi import FastAPI, Header, HTTPException, Depends
from pydantic import BaseModel, Field


# =====================================================
# 1. 기본 설정
# =====================================================

app = FastAPI(
    title="Hana Railroad Corporation API",
    description="하나철도공사 통합 운영 API",
    version="1.5.3"
)

ROBLOX_API_URL = "https://users.roblox.com/v1/users"

VALID_GRADES = [
    "1급", "2급", "3급",
    "4급", "5급", "6급"
]

VALID_EMPLOYMENT_STATUSES = [
    "재직", "휴직", "퇴직", "대기"
]


# =====================================================
# 2. 환경변수
# =====================================================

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


# =====================================================
# 3. API 인증
# =====================================================

async def require_api_key(
    x_api_key: Optional[str] = Header(
        default=None,
        alias="x-api-key"
    )
):
    api_secret = get_env("HR_API_SECRET")

    if not x_api_key or not secrets.compare_digest(
        x_api_key,
        api_secret
    ):
        raise HTTPException(
            status_code=401,
            detail="API 인증에 실패했습니다."
        )

    return True


# =====================================================
# 4. Supabase 공통 기능
# =====================================================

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


async def supabase_delete(table: str, filters: dict):
    url, _ = get_supabase_settings()
    headers = supabase_headers()
    headers["Prefer"] = "return=representation"
    async with httpx.AsyncClient(timeout=20.0) as client:
        response = await client.delete(
            f"{url}/rest/v1/{table}", headers=headers, params=filters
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


# =====================================================
# 5. Roblox 계정 조회
# =====================================================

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
            "username": username,
            "description": user_data.get("description") or ""
        }

    except httpx.RequestError:
        raise HTTPException(
            status_code=503,
            detail="Roblox API에 연결할 수 없습니다."
        )


async def get_roblox_user_by_username(username: str):
    username = username.strip()
    if not username:
        raise HTTPException(
            status_code=400,
            detail="Roblox 닉네임을 입력하세요."
        )

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(
                "https://users.roblox.com/v1/usernames/users",
                json={
                    "usernames": [username],
                    "excludeBannedUsers": False
                }
            )

        if response.status_code == 429:
            retry_after = response.headers.get("Retry-After")
            message = "Roblox API 요청이 많습니다. 잠시 후 다시 시도하세요."
            if retry_after and retry_after.isdigit():
                message = f"Roblox API 요청이 많습니다. 약 {retry_after}초 후 다시 시도하세요."
            raise HTTPException(status_code=503, detail=message)

        if not response.is_success:
            raise HTTPException(
                status_code=502,
                detail="Roblox 닉네임 조회에 실패했습니다."
            )

        rows = response.json().get("data") or []
        if not rows:
            raise HTTPException(
                status_code=404,
                detail="해당 Roblox 닉네임을 찾을 수 없습니다."
            )

        # 사용자명 검색 응답에 ID와 사용자명이 이미 포함되어 있으므로
        # 동일 계정의 상세 조회 API를 다시 호출하지 않습니다.
        row = rows[0]
        roblox_user_id = int(row["id"])
        resolved_username = row.get("name")

        if not resolved_username:
            raise HTTPException(
                status_code=502,
                detail="Roblox 닉네임 조회 결과가 올바르지 않습니다."
            )

        return {
            "roblox_user_id": roblox_user_id,
            "username": resolved_username,
            "description": ""
        }

    except httpx.RequestError:
        raise HTTPException(
            status_code=503,
            detail="Roblox API에 연결할 수 없습니다."
        )


# =====================================================
# 6. 데이터 모델
# =====================================================

class EmployeeCreateRequest(BaseModel):
    employee_number: Optional[str] = Field(default=None, min_length=1, max_length=30)
    roblox_user_id: Optional[int] = Field(default=None, gt=0)
    roblox_username: Optional[str] = Field(default=None, min_length=3, max_length=20)

    department: Optional[str] = None

    position: str = Field(
        min_length=1,
        max_length=50
    )

    grade: str

    discord_user_id: Optional[str] = None

    employment_status: str = "재직"


class EmployeeUpdateRequest(BaseModel):
    grade: Optional[str] = Field(
        default=None,
        max_length=10
    )

    position: Optional[str] = Field(
        default=None,
        max_length=50
    )

    department: Optional[str] = Field(
        default=None,
        max_length=50
    )


# =====================================================
# 7. 직원 등록
# =====================================================

@app.post("/api/v1/employees")
async def create_employee(
    request: EmployeeCreateRequest,
    authenticated: bool = Depends(require_api_key)
):
    if request.grade not in VALID_GRADES:
        raise HTTPException(
            status_code=400,
            detail="올바르지 않은 직급입니다."
        )

    if request.employment_status not in VALID_EMPLOYMENT_STATUSES:
        raise HTTPException(
            status_code=400,
            detail="올바르지 않은 재직 상태입니다."
        )

    if request.roblox_user_id:
        roblox_user = await get_roblox_user(request.roblox_user_id)
    elif request.roblox_username:
        roblox_user = await get_roblox_user_by_username(request.roblox_username)
    else:
        raise HTTPException(status_code=400, detail="Roblox 닉네임을 입력하세요.")

    # 기존 직원 중복 등록 방지: Roblox ID를 먼저 확인합니다.
    existing_roblox_employee = await supabase_get(
        "employees",
        {
            "select": "employee_number,employee_name,roblox_user_id,department,position,grade,employment_status",
            "roblox_user_id": f"eq.{roblox_user['roblox_user_id']}",
            "limit": "1"
        }
    )
    if existing_roblox_employee:
        existing = existing_roblox_employee[0]
        raise HTTPException(
            status_code=409,
            detail=(
                "해당 Roblox 계정은 이미 직원으로 등록되어 있습니다. "
                f"직원번호: {existing.get('employee_number')}, "
                f"직원명: {existing.get('employee_name')}"
            )
        )

    # Discord ID도 UNIQUE이므로 다른 직원에게 이미 연결되어 있는지 확인합니다.
    if request.discord_user_id:
        existing_discord_employee = await supabase_get(
            "employees",
            {
                "select": "employee_number,employee_name,discord_user_id",
                "discord_user_id": f"eq.{request.discord_user_id}",
                "limit": "1"
            }
        )
        if existing_discord_employee:
            existing = existing_discord_employee[0]
            raise HTTPException(
                status_code=409,
                detail=(
                    "해당 Discord 계정은 이미 다른 직원에게 등록되어 있습니다. "
                    f"직원번호: {existing.get('employee_number')}, "
                    f"직원명: {existing.get('employee_name')}"
                )
            )

    if request.employee_number:
        employee_number = request.employee_number.strip()
    else:
        current = await supabase_get(
            "employees",
            {"select": "employee_number", "order": "id.desc", "limit": "500"}
        )
        numeric_numbers = [
            int(row["employee_number"])
            for row in current
            if str(row.get("employee_number", "")).isdigit()
        ]
        employee_number = f"{max(numeric_numbers, default=0) + 1:03d}"

    employee_data = {
        "employee_number": employee_number,
        "roblox_user_id": roblox_user["roblox_user_id"],
        "employee_name": roblox_user["username"],
        "department": request.department,
        "position": request.position.strip(),
        "grade": request.grade,
        "discord_user_id": request.discord_user_id,
        "employment_status": request.employment_status
    }

    try:
        result = await supabase_insert(
            "employees",
            employee_data
        )
    except HTTPException as error:
        # 사전 조회 직후 동시에 등록된 경우에도 UNIQUE 오류를 알아보기 쉽게 반환합니다.
        detail = error.detail if isinstance(error.detail, dict) else {}
        supabase_error = detail.get("supabase_error", {}) if isinstance(detail, dict) else {}
        if isinstance(supabase_error, dict) and supabase_error.get("code") == "23505":
            raise HTTPException(
                status_code=409,
                detail="이미 등록된 직원 정보와 중복됩니다. 직원 명부에서 Roblox ID와 Discord ID를 확인하세요."
            )
        raise

    return {
        "success": True,
        "message": "하나철도공사 직원 등록이 완료되었습니다.",
        "roblox_verified": True,
        "employee": result[0] if result else None
    }


# =====================================================
# 8. 직원 전체 조회
# =====================================================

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


# =====================================================
# 9. 특정 직원 조회
# =====================================================

@app.get("/api/v1/employees/search")
async def search_employees(q: str, authenticated: bool = Depends(require_api_key)):
    query = q.strip().casefold()
    if len(query) < 2:
        raise HTTPException(status_code=400, detail="검색어는 2자 이상 입력하세요.")
    employees = await supabase_get(
        "employees", {"select": "*", "order": "id.asc", "limit": "500"}
    )
    matches = [
        employee for employee in employees
        if query in str(employee.get("employee_name") or "").casefold()
        or query == str(employee.get("employee_number") or "").casefold()
    ]
    return {"success": True, "count": len(matches), "employees": matches}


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


# =====================================================
# 10. 직원 직급 및 직책 수정
# =====================================================

@app.patch("/api/v1/employees/{employee_number}")
async def update_employee(
    employee_number: str,
    request: EmployeeUpdateRequest,
    authenticated: bool = Depends(require_api_key)
):
    update_data = request.model_dump(
        exclude_unset=True
    )

    if not update_data:
        raise HTTPException(
            status_code=400,
            detail="수정할 직급, 직책 또는 부서를 입력하세요."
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

    if "department" in update_data:
        department = update_data["department"]
        valid_departments = {
            "경영본부", "경영기획부", "경영지원본부", "인사총무부",
            "재정회계부", "정보보안부", "여객사업본부", "여객운영부",
            "여객서비스부", "역무관리부", "물류사업본부", "화물운송부",
            "물류운영부", "기술안전본부", "철도기술부", "시설관리부",
            "안전관리부", "감사실", "홍보실"
        }

        if department not in valid_departments:
            raise HTTPException(
                status_code=400,
                detail="공식 조직도에 등록되지 않은 부서입니다."
            )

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
        "message": "직원의 인사 정보가 수정되었습니다.",
        "updated_fields": list(update_data.keys()),
        "employee": employees[0]
    }


# =====================================================
# 11. 직원 인증
# =====================================================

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



# =====================================================
# 12. Roblox 계정 연동 및 그룹 역할 관리
# =====================================================

class DiscordLinkStartRequest(BaseModel):
    discord_user_id: str = Field(min_length=1, max_length=32)


class LinkCodeRequest(BaseModel):
    code: str = Field(min_length=6, max_length=12)


class GameLinkStartRequest(BaseModel):
    roblox_user_id: int = Field(gt=0)


class GameLinkCompleteRequest(BaseModel):
    code: str = Field(min_length=6, max_length=12)
    roblox_user_id: int = Field(gt=0)


class DiscordLinkConfirmRequest(BaseModel):
    code: str = Field(min_length=6, max_length=12)
    discord_user_id: str = Field(min_length=1, max_length=32)


class GroupRoleRequest(BaseModel):
    employee_number: str = Field(min_length=1, max_length=30)
    role_id: str = Field(min_length=1, max_length=40)


async def require_roblox_game_secret(
    x_roblox_game_secret: Optional[str] = Header(
        default=None,
        alias="x-roblox-game-secret"
    )
):
    expected = get_env("ROBLOX_GAME_SECRET")
    if not x_roblox_game_secret or not secrets.compare_digest(
        x_roblox_game_secret, expected
    ):
        raise HTTPException(status_code=401, detail="Roblox 게임 서버 인증에 실패했습니다.")
    return True


def new_link_code() -> str:
    return f"{secrets.randbelow(100000000):08d}"


async def create_link_code(
    flow: str,
    discord_user_id: Optional[str] = None,
    roblox_user_id: Optional[int] = None,
    roblox_username: Optional[str] = None,
    custom_code: Optional[str] = None
):
    expires_at = (
        datetime.now(timezone.utc) + timedelta(minutes=10)
    ).isoformat()

    for _ in range(5):
        code = custom_code or new_link_code()
        try:
            rows = await supabase_insert(
                "roblox_link_codes",
                {
                    "code": code,
                    "flow": flow,
                    "discord_user_id": discord_user_id,
                    "roblox_user_id": roblox_user_id,
                    "roblox_username": roblox_username,
                    "expires_at": expires_at
                }
            )
            if rows:
                return rows[0]
        except HTTPException as error:
            # 코드 중복일 때만 새 코드를 발급한다.
            if error.status_code != 409:
                raise

    raise HTTPException(status_code=503, detail="인증 코드 발급에 실패했습니다. 다시 시도하세요.")


async def consume_link_code(code: str):
    url, _ = get_supabase_settings()
    async with httpx.AsyncClient(timeout=20.0) as client:
        response = await client.post(
            f"{url}/rest/v1/rpc/consume_roblox_link_code",
            headers=supabase_headers(),
            json={"p_code": code}
        )

    if not response.is_success:
        handle_supabase_error(response)

    result = response.json()
    if isinstance(result, list):
        return result[0] if result else None
    return result


def get_roblox_role_map() -> dict:
    raw = os.getenv("ROBLOX_ROLE_MAP_JSON", "{}")
    try:
        value = json.loads(raw)
        return value if isinstance(value, dict) else {}
    except json.JSONDecodeError:
        return {}


async def assign_roblox_group_role(
    roblox_user_id: int,
    role_id: str
):
    group_id = get_env("ROBLOX_GROUP_ID")
    open_cloud_key = get_env("ROBLOX_OPEN_CLOUD_API_KEY")

    headers = {
        "x-api-key": open_cloud_key,
        "Content-Type": "application/json"
    }

    base_url = (
        "https://apis.roblox.com/cloud/v2/groups/"
        f"{group_id}/memberships"
    )
    role_path = f"groups/{group_id}/roles/{role_id}"

    async with httpx.AsyncClient(timeout=20.0) as client:
        # Roblox 그룹 멤버십 조회
        try:
            membership_response = await client.get(
                base_url,
                headers=headers,
                params={
                    "filter": f"user == 'users/{roblox_user_id}'",
                    "maxPageSize": 10
                }
            )
        except httpx.RequestError as error:
            print(
                "[HRC Roblox] Membership connection error:",
                type(error).__name__,
                str(error)
            )
            raise HTTPException(
                status_code=503,
                detail={
                    "message": "Roblox 그룹 멤버십 조회 중 연결 오류가 발생했습니다.",
                    "reason": str(error)
                }
            )

        if not membership_response.is_success:
            try:
                details = membership_response.json()
            except Exception:
                details = membership_response.text[:1000]

            # API 키 등 인증 정보는 로그에 기록하지 않습니다.
            print(
                "[HRC Roblox] Membership API error:",
                membership_response.status_code,
                details
            )
            raise HTTPException(
                status_code=502,
                detail={
                    "message": "Roblox 그룹 멤버십 조회에 실패했습니다.",
                    "roblox_status": membership_response.status_code,
                    "roblox_error": details
                }
            )

        try:
            membership_data = membership_response.json()
        except ValueError as error:
            print("[HRC Roblox] Invalid membership JSON:", str(error))
            raise HTTPException(
                status_code=502,
                detail="Roblox 멤버십 조회 응답을 해석할 수 없습니다."
            )

        memberships = (
            membership_data.get("groupMemberships")
            or membership_data.get("memberships")
            or membership_data.get("resources")
            or []
        )

        if not isinstance(memberships, list):
            print(
                "[HRC Roblox] Unexpected membership response fields:",
                list(membership_data.keys())
            )
            raise HTTPException(
                status_code=502,
                detail={
                    "message": "Roblox 멤버십 응답 형식이 예상과 다릅니다.",
                    "response_fields": list(membership_data.keys())
                }
            )

        matching_membership = None
        for membership in memberships:
            if not isinstance(membership, dict):
                continue
            member_user = membership.get("user", "")
            if isinstance(member_user, dict):
                member_user = member_user.get("path", "")
            if member_user == f"users/{roblox_user_id}":
                matching_membership = membership
                break

        if not matching_membership:
            raise HTTPException(
                status_code=404,
                detail=(
                    "해당 Roblox 계정이 하나철도공사 그룹에 "
                    "가입되어 있지 않거나 멤버십 조회 결과에서 찾을 수 없습니다."
                )
            )

        membership_path = (
            matching_membership.get("path")
            or matching_membership.get("name")
            or ""
        )
        membership_id = matching_membership.get("id")

        if membership_path:
            membership_id = membership_path.rstrip("/").split("/")[-1]

        if not membership_id:
            print(
                "[HRC Roblox] Missing membership ID. Fields:",
                list(matching_membership.keys())
            )
            raise HTTPException(
                status_code=502,
                detail={
                    "message": "Roblox 멤버십 조회 결과에서 membership ID를 확인할 수 없습니다.",
                    "response_fields": list(matching_membership.keys())
                }
            )

        assign_url = f"{base_url}/{membership_id}:assignRole"

        try:
            response = await client.post(
                assign_url,
                headers=headers,
                json={"role": role_path}
            )
        except httpx.RequestError as error:
            print(
                "[HRC Roblox] Role assignment connection error:",
                type(error).__name__,
                str(error)
            )
            raise HTTPException(
                status_code=503,
                detail={
                    "message": "Roblox 그룹 역할 지급 중 연결 오류가 발생했습니다.",
                    "reason": str(error)
                }
            )

    if not response.is_success:
        try:
            details = response.json()
        except Exception:
            details = response.text[:1000]

        print(
            "[HRC Roblox] Role assignment API error:",
            response.status_code,
            details
        )
        raise HTTPException(
            status_code=502,
            detail={
                "message": "Roblox 그룹 역할 지급에 실패했습니다.",
                "roblox_status": response.status_code,
                "roblox_error": details
            }
        )

    try:
        return response.json()
    except Exception:
        return {
            "success": True,
            "membership_id": str(membership_id)
        }


async def finalize_roblox_link(
    discord_user_id: str,
    roblox_user_id: int
):
    roblox_user = await get_roblox_user(roblox_user_id)

    # 이미 연결된 계정인지 확인하고, 다른 계정과의 중복 연결은 차단한다.
    existing_discord = await supabase_get(
        "roblox_account_links",
        {
            "select": "*",
            "discord_user_id": f"eq.{discord_user_id}",
            "limit": "1"
        }
    )
    existing_roblox = await supabase_get(
        "roblox_account_links",
        {
            "select": "*",
            "roblox_user_id": f"eq.{roblox_user_id}",
            "limit": "1"
        }
    )

    if existing_discord and int(existing_discord[0]["roblox_user_id"]) != roblox_user_id:
        raise HTTPException(status_code=409, detail="이 Discord 계정은 이미 다른 Roblox 계정과 연결되어 있습니다.")
    if existing_roblox and str(existing_roblox[0]["discord_user_id"]) != discord_user_id:
        raise HTTPException(status_code=409, detail="이 Roblox 계정은 이미 다른 Discord 계정과 연결되어 있습니다.")

    # 직원 명부에 다른 Discord 계정이 이미 연결되어 있는지도 먼저 확인한다.
    employee_before = await supabase_get(
        "employees",
        {
            "select": "employee_number,discord_user_id",
            "roblox_user_id": f"eq.{roblox_user_id}",
            "limit": "1"
        }
    )
    if employee_before:
        current_discord_id = employee_before[0].get("discord_user_id")
        if current_discord_id and str(current_discord_id) != discord_user_id:
            raise HTTPException(status_code=409, detail="직원 명부에 다른 Discord 계정이 이미 등록되어 있습니다.")

    verified_at = datetime.now(timezone.utc).isoformat()

    # 인증 순번은 연결 해제 후에도 유지되는 별도 영구 명부에서 관리합니다.
    auth_rows = await supabase_get(
        "roblox_authentication_numbers",
        {
            "select": "authentication_number",
            "roblox_user_id": f"eq.{roblox_user_id}",
            "limit": "1"
        }
    )

    if auth_rows:
        auth_row = auth_rows[0]
    else:
        try:
            inserted_auth_rows = await supabase_insert(
                "roblox_authentication_numbers",
                {
                    "roblox_user_id": roblox_user_id,
                    "roblox_username": roblox_user["username"],
                    "first_discord_user_id": discord_user_id,
                    "first_verified_at": verified_at
                }
            )
            auth_row = inserted_auth_rows[0] if inserted_auth_rows else None
        except HTTPException:
            # 같은 Roblox 계정의 동시 인증 요청으로 먼저 생성된 경우 기존 번호를 조회합니다.
            auth_rows = await supabase_get(
                "roblox_authentication_numbers",
                {
                    "select": "authentication_number",
                    "roblox_user_id": f"eq.{roblox_user_id}",
                    "limit": "1"
                }
            )
            if not auth_rows:
                raise
            auth_row = auth_rows[0]

    authentication_number = (
        auth_row.get("authentication_number")
        if isinstance(auth_row, dict) else None
    )
    if authentication_number is None:
        raise HTTPException(
            status_code=500,
            detail="인증 순번을 확인할 수 없습니다. Supabase 인증 순번 설정을 확인하세요."
        )

    link_data = {
        "discord_user_id": discord_user_id,
        "roblox_user_id": roblox_user_id,
        "roblox_username": roblox_user["username"],
        "verified_at": verified_at
    }

    # 재인증은 연결 정보를 갱신하되, 최초 인증 순번은 영구 명부에 보존합니다.
    existing_link = (
        existing_discord[0] if existing_discord
        else existing_roblox[0] if existing_roblox
        else None
    )

    if existing_link:
        updated_links = await supabase_patch(
            "roblox_account_links",
            {"discord_user_id": f"eq.{discord_user_id}"},
            {"roblox_username": roblox_user["username"], "verified_at": verified_at}
        )
        link_row = updated_links[0] if updated_links else existing_link
    else:
        inserted_links = await supabase_insert(
            "roblox_account_links",
            link_data
        )
        link_row = inserted_links[0] if inserted_links else None

    # 직원으로 등록된 계정이면 직원 명부에도 Discord ID를 반영한다.
    employees = await supabase_patch(
        "employees",
        {"roblox_user_id": f"eq.{roblox_user_id}"},
        {"discord_user_id": discord_user_id}
    )

    role_assigned = False
    role_assignment_note = "직원 직책에 연결된 자동 그룹 역할 설정이 없습니다."

    if employees:
        employee = employees[0]
        role_id = get_roblox_role_map().get(employee.get("position"))
        if role_id:
            try:
                await assign_roblox_group_role(
                    roblox_user_id,
                    str(role_id)
                )
                role_assigned = True
                role_assignment_note = "직책에 지정된 Roblox 그룹 역할을 지급했습니다."
            except HTTPException as error:
                role_assignment_note = str(error.detail)

    return {
        "success": True,
        "message": "Discord와 Roblox 계정 연동이 완료되었습니다.",
        "discord_user_id": discord_user_id,
        "roblox_user_id": roblox_user_id,
        "roblox_username": roblox_user["username"],
        "authentication_number": int(authentication_number),
        "authentication_number_display": f"{int(authentication_number):03d}",
        "employee_found": bool(employees),
        "employee": employees[0] if employees else None,
        "group_role_assigned": role_assigned,
        "group_role_message": role_assignment_note
    }


@app.post("/api/v1/roblox/link/discord/start")
async def discord_link_start(
    request: DiscordLinkStartRequest,
    authenticated: bool = Depends(require_api_key)
):
    code_row = await create_link_code(
        flow="discord_to_roblox",
        discord_user_id=request.discord_user_id
    )
    return {
        "success": True,
        "code": code_row["code"],
        "expires_in_seconds": 600,
        "instruction": "Roblox 하나철도공사 게임에 접속해 !연동 코드 를 입력하세요."
    }


@app.post("/api/v1/roblox/link/game/start")
async def game_link_start(
    request: GameLinkStartRequest,
    authenticated: bool = Depends(require_roblox_game_secret)
):
    user = await get_roblox_user(request.roblox_user_id)
    code_row = await create_link_code(
        flow="roblox_to_discord",
        roblox_user_id=request.roblox_user_id,
        roblox_username=user["username"]
    )
    return {
        "success": True,
        "code": code_row["code"],
        "roblox_username": user["username"],
        "expires_in_seconds": 600,
        "instruction": "Discord에서 /연동확인 명령어로 코드를 입력하세요."
    }


@app.post("/api/v1/roblox/link/game/complete")
async def game_link_complete(
    request: GameLinkCompleteRequest,
    authenticated: bool = Depends(require_roblox_game_secret)
):
    code_row = await consume_link_code(request.code)
    if not code_row or code_row.get("flow") != "discord_to_roblox":
        raise HTTPException(status_code=400, detail="만료되었거나 올바르지 않은 인증 코드입니다.")

    if int(code_row.get("roblox_user_id") or 0) not in (0, request.roblox_user_id):
        raise HTTPException(status_code=400, detail="인증 코드와 Roblox 계정이 일치하지 않습니다.")

    return await finalize_roblox_link(
        code_row["discord_user_id"],
        request.roblox_user_id
    )


@app.post("/api/v1/roblox/link/discord/confirm")
async def discord_link_confirm(
    request: DiscordLinkConfirmRequest,
    authenticated: bool = Depends(require_api_key)
):
    code_row = await consume_link_code(request.code)
    # Roblox 게임에서 발급한 코드만 Discord에서 확인할 수 있다.
    if not code_row or code_row.get("flow") != "roblox_to_discord":
        raise HTTPException(status_code=400, detail="만료되었거나 올바르지 않은 인증 코드입니다.")
    if code_row.get("discord_user_id"):
        raise HTTPException(status_code=400, detail="이미 다른 방식으로 사용된 인증 코드입니다.")

    return await finalize_roblox_link(
        request.discord_user_id,
        int(code_row["roblox_user_id"])
    )


class ProfileLinkStartRequest(BaseModel):
    discord_user_id: str = Field(min_length=1, max_length=32)
    roblox_username: str = Field(min_length=3, max_length=20)


@app.post("/api/v1/roblox/link/profile/start")
async def profile_link_start(request: ProfileLinkStartRequest, authenticated: bool = Depends(require_api_key)):
    user = await get_roblox_user_by_username(request.roblox_username)
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    code = "HRC-" + "".join(secrets.choice(alphabet) for _ in range(8))
    row = await create_link_code(
        flow="profile_bio",
        discord_user_id=request.discord_user_id,
        roblox_user_id=user["roblox_user_id"],
        roblox_username=user["username"],
        custom_code=code
    )
    return {"success": True, "code": row["code"], "roblox_username": user["username"], "expires_in_seconds": 600}


class ProfileLinkConfirmRequest(BaseModel):
    code: str = Field(min_length=8, max_length=20)
    discord_user_id: str = Field(min_length=1, max_length=32)


@app.post("/api/v1/roblox/link/profile/confirm")
async def profile_link_confirm(request: ProfileLinkConfirmRequest, authenticated: bool = Depends(require_api_key)):
    code = request.code.strip().upper()
    rows = await supabase_get(
        "roblox_link_codes",
        {"select": "*", "code": f"eq.{code}", "flow": "eq.profile_bio",
         "discord_user_id": f"eq.{request.discord_user_id}", "used_at": "is.null", "limit": "1"}
    )
    if not rows:
        raise HTTPException(status_code=400, detail="인증 코드가 없거나 만료되었습니다.")
    row = rows[0]
    expiry = datetime.fromisoformat(row["expires_at"].replace("Z", "+00:00"))
    if expiry <= datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="인증 코드가 만료되었습니다.")
    user = await get_roblox_user(int(row["roblox_user_id"]))
    if code not in (user.get("description") or "").upper():
        raise HTTPException(status_code=400, detail="Roblox 프로필 소개란에서 인증 코드를 찾을 수 없습니다.")
    consumed = await consume_link_code(code)
    if not consumed or consumed.get("flow") != "profile_bio":
        raise HTTPException(status_code=400, detail="인증 코드가 이미 사용되었거나 만료되었습니다.")
    return await finalize_roblox_link(request.discord_user_id, int(row["roblox_user_id"]))


@app.post("/api/v1/roblox/link/cancel")
async def roblox_link_cancel(discord_user_id: str, authenticated: bool = Depends(require_api_key)):
    links = await supabase_get(
        "roblox_account_links",
        {"select": "discord_user_id", "discord_user_id": f"eq.{discord_user_id}", "limit": "1"}
    )
    if not links:
        raise HTTPException(status_code=404, detail="연결된 Roblox 계정이 없습니다.")
    await supabase_delete("roblox_account_links", {"discord_user_id": f"eq.{discord_user_id}"})
    await supabase_patch("employees", {"discord_user_id": f"eq.{discord_user_id}"}, {"discord_user_id": None})
    return {"success": True, "message": "계정 연결을 해제했습니다. 직원 정보는 유지됩니다."}


@app.get("/api/v1/roblox/link/status")
async def roblox_link_status(
    discord_user_id: str,
    authenticated: bool = Depends(require_api_key)
):
    links = await supabase_get(
        "roblox_account_links",
        {
            "select": "*",
            "discord_user_id": f"eq.{discord_user_id}",
            "limit": "1"
        }
    )
    authentication_number = None
    if links:
        auth_rows = await supabase_get(
            "roblox_authentication_numbers",
            {
                "select": "authentication_number",
                "roblox_user_id": f"eq.{links[0]['roblox_user_id']}",
                "limit": "1"
            }
        )
        if auth_rows:
            authentication_number = int(auth_rows[0]["authentication_number"])

    return {
        "success": True,
        "linked": bool(links),
        "link": links[0] if links else None,
        "authentication_number": authentication_number,
        "authentication_number_display": (
            f"{authentication_number:03d}"
            if authentication_number is not None else None
        )
    }


@app.post("/api/v1/roblox/group-role/assign")
async def roblox_group_role_assign(
    request: GroupRoleRequest,
    authenticated: bool = Depends(require_api_key)
):
    employees = await supabase_get(
        "employees",
        {
            "select": "employee_number,roblox_user_id,employee_name,position,employment_status",
            "employee_number": f"eq.{request.employee_number}",
            "limit": "1"
        }
    )
    if not employees:
        raise HTTPException(status_code=404, detail="직원을 찾을 수 없습니다.")

    employee = employees[0]
    if employee.get("employment_status") != "재직":
        raise HTTPException(status_code=400, detail="재직 중인 직원에게만 그룹 역할을 지급할 수 있습니다.")

    result = await assign_roblox_group_role(
        int(employee["roblox_user_id"]),
        request.role_id
    )
    return {
        "success": True,
        "message": "Roblox 그룹 역할 지급 요청이 완료되었습니다.",
        "employee": employee,
        "roblox_result": result
    }


# =====================================================
# 12. 데이터베이스 연결 확인
# =====================================================

@app.get("/api/v1/database/check")
async def database_check(
    authenticated: bool = Depends(require_api_key)
):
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


# =====================================================
# 13. 환경변수 확인
# =====================================================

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
        "hr_api_secret_configured": bool(
            os.getenv("HR_API_SECRET")
        ),
        "roblox_group_id_configured": bool(
            os.getenv("ROBLOX_GROUP_ID")
        ),
        "roblox_open_cloud_key_configured": bool(
            os.getenv("ROBLOX_OPEN_CLOUD_API_KEY")
        ),
        "roblox_game_secret_configured": bool(
            os.getenv("ROBLOX_GAME_SECRET")
        ),
        "roblox_role_map_configured": bool(
            os.getenv("ROBLOX_ROLE_MAP_JSON")
        )
    }


# =====================================================
# 14. 서버 상태 확인
# =====================================================

@app.get("/")
async def root():
    return {
        "success": True,
        "service": "Hana Railroad Corporation API",
        "version": "1.5.3",
        "status": "running"
    }


@app.get("/health")
async def health():
    return {
        "status": "healthy"
    }