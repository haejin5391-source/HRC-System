
import os
import logging
from urllib.parse import quote
import json

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands


# =====================================================
# 1. 기본 설정
# =====================================================

BOT_TOKEN = os.getenv("DISCORD_TOKEN")

API_BASE_URL = os.getenv(
    "HRC_API_URL",
    "https://hrc-api-cg6m.onrender.com"
).rstrip("/")

API_SECRET = os.getenv("HR_API_SECRET")

HR_ROLE_ID = int(
    os.getenv("HR_STAFF_ROLE_ID", "0")
)

GUILD_ID = os.getenv("GUILD_ID")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)

logger = logging.getLogger("HRC-HR-BOT")


# =====================================================
# 2. 필수 환경변수 확인
# =====================================================

if not BOT_TOKEN:
    raise RuntimeError("DISCORD_TOKEN 환경변수가 없습니다.")

if not API_SECRET:
    raise RuntimeError("HR_API_SECRET 환경변수가 없습니다.")

if not HR_ROLE_ID:
    raise RuntimeError("HR_STAFF_ROLE_ID 환경변수가 없습니다.")


# =====================================================
# 3. 디스코드 봇 설정
# =====================================================

intents = discord.Intents.default()

bot = commands.Bot(
    command_prefix="!",
    intents=intents
)


# =====================================================
# 4. API 통신
# =====================================================

async def api_request(
    method: str,
    endpoint: str,
    json_data: dict = None
):
    url = f"{API_BASE_URL}{endpoint}"

    headers = {
        "x-api-key": API_SECRET,
        "Accept": "application/json"
    }

    timeout = aiohttp.ClientTimeout(total=30)

    try:
        async with aiohttp.ClientSession(
            timeout=timeout
        ) as session:

            async with session.request(
                method,
                url,
                headers=headers,
                json=json_data
            ) as response:

                try:
                    data = await response.json(
                        content_type=None
                    )
                except Exception:
                    data = {
                        "detail": await response.text()
                    }

                return response.status, data

    except aiohttp.ClientError as error:
        logger.error("API 연결 오류: %s", error)

        return 503, {
            "detail": "하나철도공사 API 서버에 연결할 수 없습니다."
        }

    except TimeoutError:
        return 504, {
            "detail": "API 요청 시간이 초과되었습니다."
        }


# =====================================================
# 5. 인사담당자 권한 확인
# =====================================================

def has_hr_permission(
    interaction: discord.Interaction
) -> bool:

    if not interaction.guild:
        return False

    member = interaction.user

    if not isinstance(member, discord.Member):
        return False

    return any(
        role.id == HR_ROLE_ID
        for role in member.roles
    )


async def check_hr_permission(
    interaction: discord.Interaction
) -> bool:

    if not has_hr_permission(interaction):
        await interaction.response.send_message(
            "⛔ 이 명령어는 하나철도공사 인사담당자만 사용할 수 있습니다.",
            ephemeral=True
        )

        return False

    return True


# =====================================================
# 6. 공통 응답 및 오류 처리
# =====================================================

def get_error_message(data: dict) -> str:
    detail = data.get("detail", "알 수 없는 오류")

    if isinstance(detail, dict):
        parts = [
            str(detail.get("message", "요청에 실패했습니다."))
        ]

        # Roblox Open Cloud API 오류를 Discord 응답에 표시합니다.
        roblox_status = detail.get("roblox_status")
        roblox_error = detail.get("roblox_error")
        if roblox_status is not None:
            parts.append(f"Roblox HTTP 상태 코드: {roblox_status}")
        if roblox_error is not None:
            if isinstance(roblox_error, (dict, list)):
                roblox_error_text = json.dumps(
                    roblox_error,
                    ensure_ascii=False
                )
            else:
                roblox_error_text = str(roblox_error)
            parts.append(f"Roblox 상세 오류: {roblox_error_text[:1000]}")

        # 연결 오류와 예상하지 못한 응답 형식도 표시합니다.
        for key, label in (
            ("reason", "연결 오류"),
            ("response_fields", "응답 필드"),
        ):
            value = detail.get(key)
            if value is not None:
                parts.append(f"{label}: {value}")

        supabase_error = detail.get("supabase_error")
        if isinstance(supabase_error, dict):
            for key, label in (
                ("code", "오류 코드"),
                ("message", "상세 내용"),
                ("details", "추가 정보"),
                ("hint", "해결 힌트"),
            ):
                value = supabase_error.get(key)
                if value:
                    parts.append(f"{label}: {value}")

        detail = "\n".join(parts)

    return str(detail)[:1800]


def employee_embed(employee: dict):
    embed = discord.Embed(
        title="하나철도공사 직원 정보",
        color=discord.Color.blue()
    )

    embed.add_field(
        name="직원번호",
        value=employee.get("employee_number", "-"),
        inline=True
    )

    embed.add_field(
        name="이름",
        value=employee.get("employee_name", "-"),
        inline=True
    )

    embed.add_field(
        name="Roblox 닉네임",
        value=employee.get("employee_name", "-"),
        inline=True
    )

    if employee.get("discord_nickname"):
        embed.add_field(
            name="Discord 닉네임",
            value=employee["discord_nickname"],
            inline=True
        )

    embed.add_field(
        name="소속 부서",
        value=employee.get("department") or "-",
        inline=True
    )

    embed.add_field(
        name="직급",
        value=employee.get("grade", "-"),
        inline=True
    )

    embed.add_field(
        name="직책",
        value=employee.get("position", "-"),
        inline=True
    )

    embed.add_field(
        name="재직 상태",
        value=employee.get("employment_status", "-"),
        inline=True
    )

    embed.set_footer(
        text="HANA RAILROAD CORPORATION"
    )

    return embed


# =====================================================
# 7. 봇 시작 및 명령어 동기화
# =====================================================

@bot.event
async def on_ready():

    logger.info(
        "로그인 완료: %s (%s)",
        bot.user,
        bot.user.id
    )

    try:
        if not GUILD_ID:
            logger.error(
                "GUILD_ID가 설정되지 않았습니다. "
                "서버 전용 명령어 동기화를 중단합니다."
            )
            return

        application_id = bot.application_id
        if not application_id:
            raise RuntimeError("Discord Application ID를 확인할 수 없습니다.")

        # Discord REST API에서 실제 전역 명령어 등록 상태를 조회합니다.
        commands_url = (
            f"https://discord.com/api/v10/applications/"
            f"{application_id}/commands"
        )
        headers = {
            "Authorization": f"Bot {BOT_TOKEN}",
            "Content-Type": "application/json"
        }
        timeout = aiohttp.ClientTimeout(total=30)

        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(
                commands_url,
                headers=headers
            ) as response:
                if response.status != 200:
                    body = await response.text()
                    raise RuntimeError(
                        f"전역 명령어 조회 실패: HTTP {response.status} {body[:500]}"
                    )
                existing_global = await response.json()

            # 빈 배열로 전역 슬래시 명령어 전체를 일괄 삭제합니다.
            async with session.put(
                commands_url,
                headers=headers,
                json=[]
            ) as response:
                if response.status not in (200, 201):
                    body = await response.text()
                    raise RuntimeError(
                        f"전역 명령어 삭제 실패: HTTP {response.status} {body[:500]}"
                    )
                remaining_global = await response.json()

        logger.info(
            "전역 명령어 상태: 삭제 전 %s개 / 삭제 후 %s개",
            len(existing_global),
            len(remaining_global)
        )

        # 지정 서버의 기존 명령어를 먼저 조회합니다.
        guild = discord.Object(id=int(GUILD_ID))
        existing_guild = await bot.tree.fetch_commands(guild=guild)

        logger.info(
            "서버 명령어 삭제 전: %s개",
            len(existing_guild)
        )

        # 서버에 등록된 명령어를 전부 비운 뒤 현재 코드의 명령어만 다시 등록합니다.
        bot.tree.clear_commands(guild=guild)
        await bot.tree.sync(guild=guild)

        bot.tree.copy_global_to(guild=guild)
        synced = await bot.tree.sync(guild=guild)

        # Discord API에서 실제 등록 결과를 다시 조회해 검증합니다.
        final_guild = await bot.tree.fetch_commands(guild=guild)
        final_names = [
            f"{command.name} (id={command.id}, type={command.type})"
            for command in final_guild
        ]

        name_counts = {}
        for command in final_guild:
            key = (command.name, command.type)
            name_counts[key] = name_counts.get(key, 0) + 1

        duplicates = [
            f"{name} / {command_type}: {count}개"
            for (name, command_type), count in name_counts.items()
            if count > 1
        ]

        logger.info(
            "서버 명령어 삭제 후 재등록 완료: %s개",
            len(synced)
        )
        logger.info(
            "Discord 실제 서버 명령어 목록: %s",
            " | ".join(final_names) if final_names else "없음"
        )
        logger.info(
            "서버 명령어 중복 검사: %s",
            "중복 없음" if not duplicates else " / ".join(duplicates)
        )
        logger.info(
            "전역 명령어 최종 확인: %s개",
            len(remaining_global)
        )

        if remaining_global or duplicates:
            logger.error(
                "명령어 정리 후에도 잔여 항목 또는 중복이 발견되었습니다."
            )

    except Exception:
        logger.exception("전역 명령어 정리 또는 서버 전용 동기화 실패")


# =====================================================
# 8. 직원 닉네임 검색 및 프로필 동기화# =====================================================

# =====================================================
# 직원 닉네임 검색 및 Discord 프로필 동기화
# =====================================================

DEPARTMENT_CODES = {
    "경영본부": "MD",
    "경영지원본부": "CSD",
    "여객사업본부": "PBD",
    "물류사업본부": "LBD",
    "기술안전본부": "EASD",
    "감사실": "AO",
    "홍보실": "PRO"
}

DEPARTMENT_ROLE_NAMES = {
    "경영본부": "경영본부 | Management Division",
    "경영지원본부": "경영지원본부 | Corporate Support Division",
    "여객사업본부": "여객사업본부 | Passenger Business Division",
    "물류사업본부": "물류사업본부 | Logistics Business Division",
    "기술안전본부": "기술안전본부 | Engineering and Safety Division",
    "감사실": "감사실 | Audit Office",
    "홍보실": "홍보실 | Public Relations Office"
}


async def find_employee_matches(guild: discord.Guild, query: str):
    status, data = await api_request("GET", "/api/v1/employees")
    if status != 200:
        raise RuntimeError(get_error_message(data))
    needle = query.strip().casefold()
    employees = data.get("employees", [])
    matches = []
    for employee in employees:
        discord_name = None
        discord_id = employee.get("discord_user_id")
        if discord_id:
            try:
                member = guild.get_member(int(discord_id))
                if member is None:
                    member = await guild.fetch_member(int(discord_id))
                discord_name = member.display_name
            except (discord.NotFound, discord.Forbidden, ValueError):
                discord_name = None
        roblox_name = employee.get("employee_name") or ""
        employee["discord_nickname"] = discord_name
        if (needle in roblox_name.casefold()
            or (discord_name and needle in discord_name.casefold())
            or needle == str(employee.get("employee_number", "")).casefold()):
            matches.append(employee)
    return matches


class EmployeeMatchSelect(discord.ui.Select):
    def __init__(self, parent):
        self.parent_view = parent
        options = [
            discord.SelectOption(
                label=f"{item.get('employee_name', '직원')} · {item.get('employee_number', '-')}"[:100],
                description=f"{item.get('department') or '부서 미지정'} / {item.get('position') or '직책 미지정'}"[:100],
                value=str(item.get("employee_number"))
            )
            for item in parent.matches[:25]
        ]
        super().__init__(placeholder="대상 직원을 선택하세요", min_values=1, max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction):
        employee = next(
            item for item in self.parent_view.matches
            if str(item.get("employee_number")) == self.values[0]
        )
        if self.parent_view.payload is None:
            await interaction.response.send_message(embed=employee_embed(employee), ephemeral=True)
            return
        status, data = await api_request(
            "PATCH",
            "/api/v1/employees/" + quote(self.values[0], safe=""),
            self.parent_view.payload
        )
        if status != 200:
            await interaction.response.send_message(
                f"변경 실패\n{get_error_message(data)}", ephemeral=True
            )
            return
        updated = data.get("employee", employee)
        sync_message = ""
        if "department" in self.parent_view.payload:
            sync_message = await apply_department_profile(interaction.guild, updated)
        await interaction.response.send_message(
            f"직원 정보 변경 완료: **{updated.get('employee_name')} ({updated.get('employee_number')})**\n{sync_message}",
            ephemeral=True
        )


class EmployeeMatchView(discord.ui.View):
    def __init__(self, matches, payload=None):
        super().__init__(timeout=120)
        self.matches = matches
        self.payload = payload
        self.add_item(EmployeeMatchSelect(self))


async def apply_department_profile(guild: discord.Guild, employee: dict, authentication_number=None):
    discord_id = employee.get("discord_user_id")
    if not discord_id:
        return "Discord 계정이 연동되지 않아 닉네임과 역할은 변경하지 않았습니다."
    try:
        member = guild.get_member(int(discord_id)) or await guild.fetch_member(int(discord_id))
    except (discord.NotFound, discord.Forbidden, ValueError):
        return "연동된 Discord 사용자를 서버에서 찾지 못했습니다."

    dept = employee.get("department") or ""
    code = DEPARTMENT_CODES.get(dept)
    username = employee.get("employee_name") or "Roblox"
    if authentication_number is None and employee.get("discord_user_id"):
        link_status, link_data = await api_request(
            "GET",
            "/api/v1/roblox/link/status?discord_user_id="
            + quote(str(employee["discord_user_id"]), safe="")
        )
        if link_status == 200 and link_data.get("linked"):
            authentication_number = link_data.get("authentication_number")

    number = (
        str(authentication_number).zfill(3)
        if authentication_number is not None
        else str(employee.get("employee_number") or "")
    )
    prefix = f"[하나철도공사] {f'({code}) ' if code else ''}"
    suffix = f"ㆍ{number}"
    # Discord 닉네임은 최대 32자이므로 직원번호를 보존하고 Roblox 이름만 줄입니다.
    available = max(1, 32 - len(prefix) - len(suffix))
    nickname = f"{prefix}{username[:available]}{suffix}"
    try:
        await member.edit(nick=nickname, reason="하나철도공사 직원 정보 동기화")
    except discord.Forbidden:
        return "봇의 역할 위치 또는 닉네임 변경 권한을 확인해 주세요."

    managed_names = set(DEPARTMENT_ROLE_NAMES.values())
    desired_name = DEPARTMENT_ROLE_NAMES.get(dept)
    roles_to_remove = [
        role for role in member.roles
        if role.name in managed_names and role.name != desired_name
    ]
    roles_to_add = []
    if desired_name:
        role = discord.utils.get(guild.roles, name=desired_name)
        if role and role not in member.roles:
            roles_to_add.append(role)
    try:
        if roles_to_remove:
            await member.remove_roles(*roles_to_remove, reason="부서 변경")
        if roles_to_add:
            await member.add_roles(*roles_to_add, reason="부서 변경")
    except discord.Forbidden:
        return f"닉네임은 변경했지만 부서 역할을 변경하지 못했습니다. 역할 이름 확인: {desired_name or '해당 없음'}"
    return f"Discord 닉네임을 **{nickname}**으로 변경했습니다."


async def apply_authenticated_profile(
    guild: discord.Guild,
    discord_user_id: str,
    roblox_username: str,
    authentication_number,
    employee: dict = None
):
    if employee:
        employee_data = dict(employee)
        employee_data["discord_user_id"] = str(discord_user_id)
        employee_data["employee_name"] = roblox_username
        return await apply_department_profile(
            guild,
            employee_data,
            authentication_number
        )

    try:
        member = guild.get_member(int(discord_user_id)) or await guild.fetch_member(int(discord_user_id))
    except (discord.NotFound, discord.Forbidden, ValueError):
        return "인증은 완료됐지만 Discord 서버에서 사용자를 찾지 못해 별명을 변경하지 못했습니다."

    number = str(authentication_number).zfill(3)
    prefix = "[하나철도공사] "
    suffix = f"ㆍ{number}"
    available = max(1, 32 - len(prefix) - len(suffix))
    nickname = f"{prefix}{roblox_username[:available]}{suffix}"
    try:
        await member.edit(nick=nickname, reason="하나철도공사 Roblox 계정 인증 순번 동기화")
    except discord.Forbidden:
        return "인증은 완료됐지만 봇의 역할 위치 또는 별명 변경 권한 때문에 별명을 변경하지 못했습니다."
    return f"Discord 별명을 **{nickname}**으로 변경했습니다."


# =====================================================
# 9. /직원등록 - 닉네임 입력 + 드롭다운


DEPARTMENTS = [
    "경영본부", "경영기획부", "경영지원본부", "인사총무부",
    "재정회계부", "정보보안부", "여객사업본부", "여객운영부",
    "여객서비스부", "역무관리부", "물류사업본부", "화물운송부",
    "물류운영부", "기술안전본부", "철도기술부", "시설관리부",
    "안전관리부", "감사실", "홍보실"
]

POSITIONS = [
    "사장", "부사장", "상임이사", "비상임이사", "상임감사",
    "본부장", "감사실장", "홍보실장", "차장"
]

GRADES = ["1급", "2급", "3급", "4급", "5급", "6급"]
EMPLOYMENT_STATUSES = ["재직", "휴직", "퇴직", "대기"]


class EmployeeRegisterModal(discord.ui.Modal, title="하나철도공사 직원 등록"):
    roblox_username = discord.ui.TextInput(
        label="Roblox 닉네임",
        placeholder="예: yeydgdux",
        max_length=20,
        required=True
    )

    def __init__(self, discord_member: discord.Member):
        super().__init__()
        self.discord_member = discord_member

    async def on_submit(self, interaction: discord.Interaction):
        view = EmployeeRegisterSelectView(
            roblox_username=str(self.roblox_username).strip(),
            discord_user_id=str(self.discord_member.id)
        )
        await interaction.response.send_message(
            f"등록 대상 Discord 사용자: **{self.discord_member.display_name}**\n"
            "부서·직책·직급·재직 상태를 선택한 뒤 등록해 주세요.",
            view=view,
            ephemeral=True
        )


class EmployeeRegisterSelect(discord.ui.Select):
    def __init__(self, parent, key, placeholder, values):
        self.parent_view = parent
        self.value_key = key
        super().__init__(
            placeholder=placeholder,
            min_values=1,            max_values=1,
            options=[
                discord.SelectOption(label=value, value=value)
                for value in values
            ]
        )

    async def callback(self, interaction: discord.Interaction):
        self.parent_view.selections[self.value_key] = self.values[0]
        await interaction.response.defer()


async def find_existing_registration_employee(roblox_username: str, discord_user_id: str):
    status, data = await api_request("GET", "/api/v1/employees")
    if status != 200:
        raise RuntimeError(get_error_message(data))

    username_key = roblox_username.strip().casefold()
    discord_key = str(discord_user_id)

    for employee in data.get("employees", []):
        existing_name = str(employee.get("employee_name") or "").strip().casefold()
        existing_discord_id = str(employee.get("discord_user_id") or "")
        if existing_name == username_key or existing_discord_id == discord_key:
            return employee

    return None


class EmployeeRegisterSelectView(discord.ui.View):
    def __init__(self, roblox_username, discord_user_id):
        super().__init__(timeout=300)
        self.roblox_username = roblox_username
        self.discord_user_id = discord_user_id
        self.selections = {}

        self.add_item(EmployeeRegisterSelect(
            self, "department", "소속 부서 선택", DEPARTMENTS
        ))
        self.add_item(EmployeeRegisterSelect(
            self, "position", "직책 선택", POSITIONS
        ))
        self.add_item(EmployeeRegisterSelect(
            self, "grade", "직급 선택", GRADES
        ))
        self.add_item(EmployeeRegisterSelect(
            self, "employment_status", "재직 상태 선택", EMPLOYMENT_STATUSES
        ))

    @discord.ui.button(
        label="직원 등록",
        style=discord.ButtonStyle.success,
        emoji="📝"
    )
    async def submit_registration(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button
    ):
        required = ["department", "position", "grade", "employment_status"]
        if any(key not in self.selections for key in required):
            await interaction.response.send_message(
                "소속 부서, 직책, 직급, 재직 상태를 모두 선택해 주세요.",
                ephemeral=True
            )
            return

        await interaction.response.defer(ephemeral=True)

        payload = {
            "roblox_username": self.roblox_username,
            "department": self.selections["department"],
            "position": self.selections["position"],
            "grade": self.selections["grade"],
            "employment_status": self.selections["employment_status"],
            "discord_user_id": self.discord_user_id
        }

        # 신규 등록 전에 Roblox 닉네임과 Discord 계정의 기존 등록 여부를 확인합니다.
        try:
            existing_employee = await find_existing_registration_employee(
                self.roblox_username,
                self.discord_user_id
            )
        except Exception as error:
            await interaction.followup.send(
                f"직원 중복 확인 실패: {error}\n안전한 등록을 위해 신규 등록을 중단했습니다.",
                ephemeral=True
            )
            return

        if existing_employee:
            embed = employee_embed(existing_employee)
            embed.title = "이미 등록된 직원"
            embed.description = (
                "해당 Roblox 계정 또는 Discord 계정은 이미 직원 명부에 등록되어 있습니다.\n"
                "기존 직원 정보를 유지했으며 신규 등록은 진행하지 않았습니다."
            )
            embed.color = discord.Color.orange()
            await interaction.followup.send(embed=embed, ephemeral=True)
            return

        status, data = await api_request(
            "POST",
            "/api/v1/employees",
            payload
        )

        if status not in (200, 201):
            error_text = get_error_message(data)
            if "23505" in error_text or "employees_roblox_user_id_key" in error_text or "employees_discord_user_id_key" in error_text:
                # 사전 확인 직후 다른 등록 요청이 처리된 경우도 안전하게 안내합니다.
                try:
                    existing_employee = await find_existing_registration_employee(
                        self.roblox_username,
                        self.discord_user_id
                    )
                except Exception:
                    existing_employee = None

                if existing_employee:
                    embed = employee_embed(existing_employee)
                    embed.title = "이미 등록된 직원"
                    embed.description = (
                        "해당 계정은 이미 직원 명부에 등록되어 있습니다.\n"
                        "기존 직원 정보를 변경하거나 삭제하지 않았습니다."
                    )
                    embed.color = discord.Color.orange()
                    await interaction.followup.send(embed=embed, ephemeral=True)
                else:
                    await interaction.followup.send(
                        "이미 등록된 Roblox 계정 또는 Discord 계정입니다.\n"
                        "신규 등록은 취소했습니다. /직원조회에서 기존 직원을 확인해 주세요.",
                        ephemeral=True
                    )
                return

            await interaction.followup.send(
                f"❌ 직원 등록 실패\n{error_text}",
                ephemeral=True
            )
            return

        employee = data.get("employee")
        if not employee:
            await interaction.followup.send(
                "직원 등록 응답을 확인할 수 없습니다.",
                ephemeral=True
            )
            return

        profile_sync = ""
        if interaction.guild:
            profile_sync = await apply_department_profile(interaction.guild, employee)

        embed = employee_embed(employee)
        embed.title = "✅ 직원 등록 완료"
        if profile_sync:
            embed.description = profile_sync
        embed.description = "하나철도공사 직원 등록이 완료되었습니다."
        embed.color = discord.Color.green()

        for child in self.children:
            child.disabled = True

        await interaction.followup.send(
            embed=embed,
            ephemeral=True
        )


@bot.tree.command(
    name="직원등록",
    description="Roblox 닉네임과 Discord 닉네임으로 신규 직원을 등록합니다."
)
@app_commands.guild_only()
@app_commands.describe(
    discord_member="등록할 Discord 서버 사용자"
)
async def employee_register(
    interaction: discord.Interaction,
    discord_member: discord.Member
):
    if not await check_hr_permission(interaction):
        return
    await interaction.response.send_modal(EmployeeRegisterModal(discord_member))


# =====================================================
# 9. /직원조회
# =====================================================

@bot.tree.command(
    name="직원조회",
    description="Roblox 또는 Discord 닉네임으로 직원을 조회합니다."
)
@app_commands.guild_only()
@app_commands.describe(query="Roblox 닉네임 또는 Discord 서버 닉네임 (생략하면 전체 명부)")
async def employee_search(interaction: discord.Interaction, query: str = None):
    if not await check_hr_permission(interaction):
        return
    await interaction.response.defer(ephemeral=True)
    if query:
        try:
            matches = await find_employee_matches(interaction.guild, query)
        except Exception as error:
            await interaction.followup.send(f"직원 검색 실패: {error}", ephemeral=True)
            return
        if not matches:
            await interaction.followup.send("일치하는 직원을 찾을 수 없습니다.", ephemeral=True)
        elif len(matches) == 1:
            await interaction.followup.send(embed=employee_embed(matches[0]), ephemeral=True)
        else:
            await interaction.followup.send(
                f"'{query}' 검색 결과가 {len(matches)}명입니다. 대상 직원을 선택하세요.",
                view=EmployeeMatchView(matches), ephemeral=True
            )
        return

    status, data = await api_request("GET", "/api/v1/employees")
    if status != 200:
        await interaction.followup.send(f"직원 목록 조회 실패\n{get_error_message(data)}", ephemeral=True)
        return
    employees = data.get("employees", [])
    if not employees:
        await interaction.followup.send("등록된 직원이 없습니다.", ephemeral=True)
        return
    embed = discord.Embed(title="하나철도공사 직원 명부", description=f"총 **{len(employees)}명**", color=discord.Color.blue())
    for employee in employees[:20]:
        embed.add_field(
            name=f"{employee.get('employee_name', '이름 없음')} ({employee.get('employee_number', '-')})",
            value=f"부서: {employee.get('department') or '-'}\n직급: {employee.get('grade') or '-'}\n직책: {employee.get('position') or '-'}",
            inline=False
        )
    await interaction.followup.send(embed=embed, ephemeral=True)


# =====================================================
# 10. /직급변경

# =====================================================
# 10. /직급변경
# =====================================================

@bot.tree.command(
    name="직급변경",
    description="닉네임으로 직원을 검색해 직급을 변경합니다."
)
@app_commands.guild_only()
@app_commands.describe(query="Roblox 닉네임 또는 Discord 서버 닉네임", grade="변경할 직급")
@app_commands.choices(grade=[
    app_commands.Choice(name=value, value=value)
    for value in ["1급", "2급", "3급", "4급", "5급", "6급"]
])
async def employee_grade_change(interaction: discord.Interaction, query: str, grade: app_commands.Choice[str]):
    if not await check_hr_permission(interaction):
        return
    await interaction.response.defer(ephemeral=True)
    try:
        matches = await find_employee_matches(interaction.guild, query)
    except Exception as error:
        await interaction.followup.send(f"직원 검색 실패: {error}", ephemeral=True)
        return
    if not matches:
        await interaction.followup.send("일치하는 직원을 찾을 수 없습니다.", ephemeral=True)
    elif len(matches) > 1:
        await interaction.followup.send(
            "검색 결과가 여러 명입니다. 변경할 직원을 선택하세요.",
            view=EmployeeMatchView(matches, {"grade": grade.value}), ephemeral=True        )
    else:
        employee = matches[0]
        status, data = await api_request("PATCH", "/api/v1/employees/" + quote(employee["employee_number"], safe=""), {"grade": grade.value})
        if status != 200:
            await interaction.followup.send(f"직급 변경 실패\n{get_error_message(data)}", ephemeral=True)
        else:
            await interaction.followup.send(embed=employee_embed(data.get("employee", employee)), ephemeral=True)


# =====================================================
# 11. /직책변경

# =====================================================
# 11. /직책변경
# =====================================================

@bot.tree.command(
    name="직책변경",
    description="닉네임으로 직원을 검색해 직책을 변경합니다."
)
@app_commands.guild_only()
@app_commands.describe(query="Roblox 닉네임 또는 Discord 서버 닉네임", position="변경할 직책")
@app_commands.choices(position=[
    app_commands.Choice(name=value, value=value)
    for value in ["사장", "부사장", "상임이사", "비상임이사", "상임감사", "본부장", "감사실장", "홍보실장", "차장"]
])
async def employee_position_change(interaction: discord.Interaction, query: str, position: app_commands.Choice[str]):
    if not await check_hr_permission(interaction):
        return
    await interaction.response.defer(ephemeral=True)
    try:
        matches = await find_employee_matches(interaction.guild, query)
    except Exception as error:
        await interaction.followup.send(f"직원 검색 실패: {error}", ephemeral=True)
        return
    if not matches:
        await interaction.followup.send("일치하는 직원을 찾을 수 없습니다.", ephemeral=True)
    elif len(matches) > 1:
        await interaction.followup.send(
            "검색 결과가 여러 명입니다. 변경할 직원을 선택하세요.",
            view=EmployeeMatchView(matches, {"position": position.value}), ephemeral=True
        )
    else:
        employee = matches[0]
        status, data = await api_request("PATCH", "/api/v1/employees/" + quote(employee["employee_number"], safe=""), {"position": position.value})
        if status != 200:
            await interaction.followup.send(f"직책 변경 실패\n{get_error_message(data)}", ephemeral=True)
        else:
            await interaction.followup.send(embed=employee_embed(data.get("employee", employee)), ephemeral=True)


# =====================================================
# 12. /부서변경

# =====================================================
# 12. /부서변경
# =====================================================

@bot.tree.command(
    name="부서변경",
    description="닉네임으로 직원을 검색해 소속 부서를 변경합니다."
)
@app_commands.guild_only()
@app_commands.describe(query="Roblox 닉네임 또는 Discord 서버 닉네임", department="변경할 부서")
@app_commands.choices(department=[
    app_commands.Choice(name=value, value=value)
    for value in ["경영본부", "경영지원본부", "여객사업본부", "물류사업본부", "기술안전본부", "감사실", "홍보실"]
])
async def employee_department_change(interaction: discord.Interaction, query: str, department: app_commands.Choice[str]):
    if not await check_hr_permission(interaction):
        return
    await interaction.response.defer(ephemeral=True)
    try:
        matches = await find_employee_matches(interaction.guild, query)
    except Exception as error:
        await interaction.followup.send(f"직원 검색 실패: {error}", ephemeral=True)
        return
    if not matches:
        await interaction.followup.send("일치하는 직원을 찾을 수 없습니다.", ephemeral=True)
    elif len(matches) > 1:
        await interaction.followup.send(
            "검색 결과가 여러 명입니다. 변경할 직원을 선택하세요.",
            view=EmployeeMatchView(matches, {"department": department.value}), ephemeral=True
        )
    else:
        employee = matches[0]
        status, data = await api_request("PATCH", "/api/v1/employees/" + quote(employee["employee_number"], safe=""), {"department": department.value})
        if status != 200:
            await interaction.followup.send(f"부서 변경 실패\n{get_error_message(data)}", ephemeral=True)
        else:
            updated = data.get("employee", employee)
            sync_message = await apply_department_profile(interaction.guild, updated)
            await interaction.followup.send(
                f"부서 변경 완료: **{updated.get('employee_name')} → {department.value}**\n{sync_message}",
                ephemeral=True
            )


# =====================================================
# 12. Roblox 계정 연동 및 그룹 역할 명령어

# =====================================================
# 12. Roblox 계정 연동 및 그룹 역할 명령어
# =====================================================

@bot.tree.command(
    name="연동서버링크",
    description="하나철도공사 Roblox 계정 인증 게임 링크를 안내합니다."
)
@app_commands.guild_only()
async def roblox_link_server(interaction: discord.Interaction):
    embed = discord.Embed(
        title="하나철도공사 Roblox 계정 인증 게임",
        description=(
            "아래 링크를 눌러 하나철도공사 Roblox 게임에 접속하세요.\n\n"
            "[Roblox 게임 접속하기](https://www.roblox.com/ko/games/107223200936567/unnamed)"
        ),
        color=discord.Color.blue()
    )
    embed.set_footer(text="HANA RAILROAD CORPORATION · ACCOUNT LINK")
    await interaction.response.send_message(embed=embed)


@bot.tree.command(
    name="연동확인",
    description="Roblox 게임에서 발급받은 인증 코드로 계정을 연결합니다."
)
@app_commands.guild_only()
@app_commands.describe(
    code="Roblox 게임에서 발급받은 8자리 인증 코드를 입력하세요."
)
async def roblox_link_confirm(interaction: discord.Interaction, code: str):
    await interaction.response.defer(ephemeral=True)
    status, data = await api_request(
        "POST",
        "/api/v1/roblox/link/discord/confirm",
        {"code": code.strip(), "discord_user_id": str(interaction.user.id)}
    )
    if status != 200:
        await interaction.followup.send(
            f"계정 연동 실패\n{get_error_message(data)}",
            ephemeral=True
        )
        return

    profile_sync = ""
    if interaction.guild:
        profile_sync = await apply_authenticated_profile(
            interaction.guild,
            str(interaction.user.id),
            data.get("roblox_username", "Roblox"),
            data.get("authentication_number", 0),
            data.get("employee")
        )

    embed = discord.Embed(
        title="Roblox 계정 연동 완료",
        description=(
            f"Roblox 사용자: {data.get('roblox_username', '-')}\n"
            f"Roblox ID: {data.get('roblox_user_id', '-')}\n"
            f"그룹 역할: {data.get('group_role_message', '확인 필요')}\n"
            f"{profile_sync}"
        ),
        color=discord.Color.green()
    )
    await interaction.followup.send(embed=embed, ephemeral=True)


class ProfileLinkModal(discord.ui.Modal, title="Roblox 프로필 인증"):
    roblox_username = discord.ui.TextInput(
        label="Roblox 사용자 이름",
        placeholder="Roblox username 입력",
        max_length=20,
        required=True
    )

    def __init__(self, parent_view):
        super().__init__()
        self.parent_view = parent_view

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        status, data = await api_request(
            "POST",
            "/api/v1/roblox/link/profile/start",
            {
                "discord_user_id": str(interaction.user.id),
                "roblox_username": str(self.roblox_username).strip()
            }
        )
        if status != 200:
            await interaction.followup.send(
                f"인증 코드 발급 실패\n{get_error_message(data)}",
                ephemeral=True
            )
            return

        code = str(data.get("code") or "").strip().upper()
        if not code:
            await interaction.followup.send(
                "API 응답에 인증 코드가 없습니다. 잠시 후 다시 시도해 주세요.",
                ephemeral=True
            )
            return

        self.parent_view.code = code
        embed = discord.Embed(
            title="Roblox 프로필 인증 코드 발급 완료",
            description=(
                f"**Roblox 계정:** {data.get('roblox_username', str(self.roblox_username))}\n"
                f"**인증 코드:** `{code}`\n\n"
                "1. Roblox 프로필의 소개란(About)에 인증 코드를 입력하세요.\n"
                "2. 프로필을 저장하고 공개 상태인지 확인하세요.\n"
                "3. 아래 **인증 완료 확인** 버튼을 누르세요.\n\n"
                "인증 코드는 10분 후 만료됩니다. 프로필 소개란에서 인증이 끝나면 코드를 삭제해도 됩니다."
            ),
            color=discord.Color.blurple()
        )
        embed.set_footer(
            text="이 절차는 계정 소유 확인이며 Roblox 연령 제한을 변경하지 않습니다."
        )
        await interaction.followup.send(
            embed=embed,
            view=self.parent_view,
            ephemeral=True
        )


class ProfileLinkView(discord.ui.View):
    def __init__(self, owner_id: int):
        super().__init__(timeout=600)
        self.owner_id = owner_id
        self.code = None

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "이 인증 창은 명령어를 실행한 사용자만 사용할 수 있습니다.",
                ephemeral=True
            )
            return False
        return True

    @discord.ui.button(
        label="인증 코드 발급",
        style=discord.ButtonStyle.primary,
        emoji="🔑"
    )
    async def issue_code(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button
    ):
        await interaction.response.send_modal(ProfileLinkModal(self))

    @discord.ui.button(
        label="인증 완료 확인",
        style=discord.ButtonStyle.success,
        emoji="✅"
    )
    async def confirm_code(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button
    ):
        if not self.code:
            await interaction.response.send_message(
                "먼저 **인증 코드 발급**을 눌러 주세요.",
                ephemeral=True
            )
            return

        await interaction.response.defer(ephemeral=True)
        status, data = await api_request(
            "POST",
            "/api/v1/roblox/link/profile/confirm",
            {
                "code": self.code,
                "discord_user_id": str(interaction.user.id)
            }
        )
        if status != 200:
            await interaction.followup.send(
                f"프로필 인증 실패\n{get_error_message(data)}",
                ephemeral=True
            )
            return

        employee = data.get("employee") or {}
        sync_message = ""
        if interaction.guild:
            sync_message = await apply_authenticated_profile(
                interaction.guild,
                str(interaction.user.id),
                data.get("roblox_username", "Roblox"),
                data.get("authentication_number", 0),
                employee
            )

        embed = discord.Embed(
            title="Roblox 계정 인증 완료",
            description=(
                f"**Roblox 사용자:** {data.get('roblox_username', '-')}\n"
                f"**Roblox 고유 ID:** {data.get('roblox_user_id', '-')}\n"
                f"**인증 순번:** {int(data.get('authentication_number', 0)):03d}\n"
                f"**하나철도공사 직원번호:** {employee.get('employee_number', '직원 미등록')}\n"
                f"{sync_message or 'Discord 별명 동기화를 확인하지 못했습니다.'}"
            ),
            color=discord.Color.green()
        )
        await interaction.followup.send(embed=embed, ephemeral=True)
        self.code = None
        for child in self.children:
            child.disabled = True
        try:
            await interaction.message.edit(view=self)
        except (discord.NotFound, discord.Forbidden, discord.HTTPException):
            pass


@bot.tree.command(
    name="프로필인증",
    description="Roblox 프로필 소개란으로 계정 인증을 진행합니다."
)
@app_commands.guild_only()
async def profile_link_panel(interaction: discord.Interaction):
    embed = discord.Embed(
        title="하나철도공사 · Roblox 계정 인증",
        description=(
            "아래 버튼으로 인증을 진행하세요.\n\n"
            "**① 인증 코드 발급** — Roblox 사용자 이름을 입력하고 코드를 받습니다.\n"
            "**② Roblox 프로필 수정** — 발급된 코드를 프로필 소개란(About)에 입력합니다.\n"
            "**③ 인증 완료 확인** — 프로필 저장 후 아래 버튼을 누릅니다.\n\n"
            "인증 창은 10분 동안 유지됩니다."
        ),
        color=discord.Color.blurple()
    )
    embed.set_footer(text="HANA RAILROAD CORPORATION · ACCOUNT VERIFICATION")
    await interaction.response.send_message(
        embed=embed,
        view=ProfileLinkView(interaction.user.id),
        ephemeral=True
    )


@bot.tree.command(
    name="연동취소",
    description="현재 Discord 계정과 연결된 Roblox 계정의 연동을 해제합니다."
)
@app_commands.guild_only()
async def roblox_link_cancel(interaction: discord.Interaction):
    await interaction.response.defer(ephemeral=True)
    endpoint = "/api/v1/roblox/link/cancel?discord_user_id=" + quote(str(interaction.user.id), safe="")
    status, data = await api_request("POST", endpoint)
    if status != 200:
        await interaction.followup.send(f"연동 취소 실패\n{get_error_message(data)}", ephemeral=True)
        return
    await interaction.followup.send(
        "Roblox 계정 연결을 해제했습니다. 직원 등록 정보는 유지됩니다.",
        ephemeral=True
    )
@bot.tree.command(
    name="연동상태",
    description="현재 Discord 계정의 Roblox 연동 상태를 확인합니다."
)
@app_commands.guild_only()
async def roblox_link_status(interaction: discord.Interaction):
    await interaction.response.defer(ephemeral=True)
    endpoint = (
        "/api/v1/roblox/link/status?discord_user_id="
        + quote(str(interaction.user.id), safe="")
    )
    status, data = await api_request("GET", endpoint)
    if status != 200:
        await interaction.followup.send(
            f"연동 상태 조회 실패\n{get_error_message(data)}",
            ephemeral=True
        )
        return

    link = data.get("link")
    if not data.get("linked") or not link:
        await interaction.followup.send(
            "현재 연결된 Roblox 계정이 없습니다. /연동서버링크에서 인증 게임에 접속한 뒤 연동을 진행해 주세요.",
            ephemeral=True
        )
        return

    embed = discord.Embed(title="Roblox 계정 연동 상태", color=discord.Color.green())
    embed.add_field(name="Roblox 사용자", value=link.get("roblox_username", "-"))
    embed.add_field(name="Roblox ID", value=str(link.get("roblox_user_id", "-")))
    embed.add_field(name="인증 일시", value=link.get("verified_at", "-"), inline=False)
    await interaction.followup.send(embed=embed, ephemeral=True)


@bot.tree.command(
    name="그룹역할지급",
    description="직원에게 Roblox 그룹 역할을 지급합니다. (인사담당자 전용)"
)
@app_commands.guild_only()
@app_commands.describe(
    employee_number="Roblox 그룹 역할을 지급할 직원의 고유번호를 입력하세요.",
    role_id="지급할 Roblox 그룹 역할의 ID를 입력하세요."
)
async def roblox_group_role_assign(
    interaction: discord.Interaction,
    employee_number: str,
    role_id: str
):
    if not await check_hr_permission(interaction):
        return

    await interaction.response.defer(ephemeral=True)
    status, data = await api_request(
        "POST",
        "/api/v1/roblox/group-role/assign",
        {"employee_number": employee_number, "role_id": role_id}
    )
    if status != 200:
        await interaction.followup.send(
            f"Roblox 그룹 역할 지급 실패\n{get_error_message(data)}",
            ephemeral=True
        )
        return

    employee = data.get("employee", {})
    embed = discord.Embed(
        title="Roblox 그룹 역할 지급 요청 완료",
        description=(
            f"직원: {employee.get('employee_name', '-')}\n"
            f"직원번호: {employee_number}\n"
            f"지급한 역할 ID: {role_id}"
        ),
        color=discord.Color.green()
    )
    await interaction.followup.send(embed=embed, ephemeral=True)


# =====================================================
# 12. 슬래시 명령어 오류 처리
# =====================================================

@bot.tree.error
async def on_app_command_error(
    interaction: discord.Interaction,
    error: app_commands.AppCommandError
):

    logger.error(
        "명령어 오류: %s",
        error,
        exc_info=error
    )

    message = (
        "명령어 실행 중 오류가 발생했습니다. "
        "잠시 후 다시 시도해 주세요."
    )

    if interaction.response.is_done():
        await interaction.followup.send(
            message,
            ephemeral=True
        )
    else:
        await interaction.response.send_message(
            message,
            ephemeral=True
        )


# =====================================================
# 13. 봇 실행
# =====================================================

bot.run(BOT_TOKEN)