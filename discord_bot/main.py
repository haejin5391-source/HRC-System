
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

        detail = "\\n".join(parts)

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
        name="Roblox ID",
        value=str(employee.get("roblox_user_id", "-")),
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

    embed.add_field(
        name="Discord ID",
        value=employee.get("discord_user_id") or "-",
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
# 8. /직원등록 - 한국어 모달 + 드롭다운
# =====================================================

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
    employee_number = discord.ui.TextInput(
        label="직원번호",
        placeholder="예: HRC-2026-001",
        max_length=32,
        required=True
    )
    roblox_user_id = discord.ui.TextInput(
        label="로블록스 사용자 ID",
        placeholder="숫자로 된 Roblox 사용자 ID",
        max_length=24,
        required=True
    )
    discord_user_id = discord.ui.TextInput(
        label="디스코드 사용자 ID (선택)",
        placeholder="연결할 Discord 사용자 ID",
        max_length=24,
        required=False
    )

    async def on_submit(self, interaction: discord.Interaction):
        try:
            roblox_id = int(str(self.roblox_user_id).strip())
            if roblox_id <= 0:
                raise ValueError
        except ValueError:
            await interaction.response.send_message(
                "올바른 로블록스 사용자 ID를 입력해 주세요.",
                ephemeral=True
            )
            return

        view = EmployeeRegisterSelectView(
            employee_number=str(self.employee_number).strip(),
            roblox_user_id=roblox_id,
            discord_user_id=str(self.discord_user_id).strip() or None
        )
        await interaction.response.send_message(
            "아래 항목을 드롭다운에서 선택한 뒤 **직원 등록**을 눌러주세요.",
            view=view,
            ephemeral=True
        )


class EmployeeRegisterSelect(discord.ui.Select):
    def __init__(self, parent, key, placeholder, values):
        self.parent_view = parent
        self.value_key = key
        super().__init__(
            placeholder=placeholder,
            min_values=1,
            max_values=1,
            options=[
                discord.SelectOption(label=value, value=value)
                for value in values
            ]
        )

    async def callback(self, interaction: discord.Interaction):
        self.parent_view.selections[self.value_key] = self.values[0]
        await interaction.response.defer()


class EmployeeRegisterSelectView(discord.ui.View):
    def __init__(self, employee_number, roblox_user_id, discord_user_id):
        super().__init__(timeout=300)
        self.employee_number = employee_number
        self.roblox_user_id = roblox_user_id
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
            "employee_number": self.employee_number,
            "roblox_user_id": self.roblox_user_id,
            "department": self.selections["department"],
            "position": self.selections["position"],
            "grade": self.selections["grade"],
            "employment_status": self.selections["employment_status"],
            "discord_user_id": self.discord_user_id
        }

        status, data = await api_request(
            "POST",
            "/api/v1/employees",
            payload
        )

        if status not in (200, 201):
            await interaction.followup.send(
                f"❌ 직원 등록 실패\n{get_error_message(data)}",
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

        embed = employee_embed(employee)
        embed.title = "✅ 직원 등록 완료"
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
    description="한국어 입력 창을 열어 신규 직원을 등록합니다."
)
@app_commands.guild_only()
async def employee_register(interaction: discord.Interaction):
    if not await check_hr_permission(interaction):
        return

    await interaction.response.send_modal(EmployeeRegisterModal())


# =====================================================
# 9. /직원조회
# =====================================================

@bot.tree.command(
    name="직원조회",
    description="하나철도공사 직원 정보를 조회합니다."
)
@app_commands.guild_only()
@app_commands.describe(
    employee_number="조회할 직원의 고유번호를 입력하세요. 비워두면 전체 직원 명부를 조회합니다."
)
async def employee_search(
    interaction: discord.Interaction,
    employee_number: str = None
):

    if not await check_hr_permission(interaction):
        return

    await interaction.response.defer(
        ephemeral=True
    )

    if employee_number:
        endpoint = (
            "/api/v1/employees/"
            + quote(employee_number, safe="")
        )

        status, data = await api_request(
            "GET",
            endpoint
        )

        if status != 200:
            await interaction.followup.send(
                f"❌ 직원 조회 실패\n{get_error_message(data)}",
                ephemeral=True
            )
            return

        employee = data.get("employee")

        if not employee:
            await interaction.followup.send(
                "직원 정보를 찾을 수 없습니다.",
                ephemeral=True
            )
            return

        await interaction.followup.send(
            embed=employee_embed(employee),
            ephemeral=True
        )

    else:
        status, data = await api_request(
            "GET",
            "/api/v1/employees"
        )

        if status != 200:
            await interaction.followup.send(
                f"❌ 직원 목록 조회 실패\n{get_error_message(data)}",
                ephemeral=True
            )
            return

        employees = data.get("employees", [])

        if not employees:
            await interaction.followup.send(
                "등록된 직원이 없습니다.",
                ephemeral=True
            )
            return

        embed = discord.Embed(
            title="하나철도공사 직원 명부",
            description=(
                f"총 **{len(employees)}명**의 직원이 등록되어 있습니다."
            ),
            color=discord.Color.blue()
        )

        for employee in employees[:20]:

            name = employee.get(
                "employee_name",
                "이름 없음"
            )

            number = employee.get(
                "employee_number",
                "-"
            )

            grade = employee.get(
                "grade",
                "-"
            )

            position = employee.get(
                "position",
                "-"
            )

            department = employee.get(
                "department",
                "-"
            )

            embed.add_field(
                name=f"{name} ({number})",
                value=(
                    f"직급: {grade}\n"
                    f"직책: {position}\n"
                    f"부서: {department}"
                ),
                inline=False
            )

        if len(employees) > 20:
            embed.set_footer(
                text="처음 20명만 표시했습니다."
            )

        await interaction.followup.send(
            embed=embed,
            ephemeral=True
        )


# =====================================================
# 10. /직급변경
# =====================================================

@bot.tree.command(
    name="직급변경",
    description="직원의 직급을 변경합니다."
)
@app_commands.guild_only()
@app_commands.describe(
    employee_number="직급을 변경할 직원의 고유번호를 입력하세요.",
    grade="변경할 직급을 선택하세요."
)
@app_commands.choices(
    grade=[
        app_commands.Choice(name="1급", value="1급"),
        app_commands.Choice(name="2급", value="2급"),
        app_commands.Choice(name="3급", value="3급"),
        app_commands.Choice(name="4급", value="4급"),
        app_commands.Choice(name="5급", value="5급"),
        app_commands.Choice(name="6급", value="6급")
    ]
)
async def employee_grade_change(
    interaction: discord.Interaction,
    employee_number: str,
    grade: app_commands.Choice[str]
):

    if not await check_hr_permission(interaction):
        return

    await interaction.response.defer(
        ephemeral=True
    )

    payload = {
        "grade": grade.value
    }

    endpoint = (
        "/api/v1/employees/"
        + quote(employee_number, safe="")
    )

    status, data = await api_request(
        "PATCH",
        endpoint,
        payload
    )

    if status != 200:
        await interaction.followup.send(
            f"❌ 직급 변경 실패\n{get_error_message(data)}",
            ephemeral=True
        )
        return

    employee = data.get("employee", {})

    embed = discord.Embed(
        title="✅ 직원 직급 변경 완료",
        description=(
            f"직원번호: **{employee_number}**\n"
            f"변경된 직급: **{grade.value}**"
        ),
        color=discord.Color.green()
    )

    embed.add_field(
        name="직원 이름",
        value=employee.get("employee_name", "-")
    )

    embed.add_field(
        name="현재 직책",
        value=employee.get("position", "-")
    )

    await interaction.followup.send(
        embed=embed,
        ephemeral=True
    )


# =====================================================
# 11. /직책변경
# =====================================================

@bot.tree.command(
    name="직책변경",
    description="직원의 직책을 변경합니다."
)
@app_commands.guild_only()
@app_commands.describe(
    employee_number="직책을 변경할 직원의 고유번호를 입력하세요.",
    position="변경할 직책을 선택하세요."
)
@app_commands.choices(
    position=[
        app_commands.Choice(name="사장", value="사장"),
        app_commands.Choice(name="부사장", value="부사장"),
        app_commands.Choice(name="상임이사", value="상임이사"),
        app_commands.Choice(name="비상임이사", value="비상임이사"),
        app_commands.Choice(name="상임감사", value="상임감사"),
        app_commands.Choice(name="본부장", value="본부장"),
        app_commands.Choice(name="감사실장", value="감사실장"),
        app_commands.Choice(name="홍보실장", value="홍보실장"),
        app_commands.Choice(name="차장", value="차장")
    ]
)
async def employee_position_change(
    interaction: discord.Interaction,
    employee_number: str,
    position: app_commands.Choice[str]
):

    if not await check_hr_permission(interaction):
        return

    await interaction.response.defer(
        ephemeral=True
    )

    payload = {
        "position": position.value
    }

    endpoint = (
        "/api/v1/employees/"
        + quote(employee_number, safe="")
    )

    status, data = await api_request(
        "PATCH",
        endpoint,
        payload
    )

    if status != 200:
        await interaction.followup.send(
            f"❌ 직책 변경 실패\n{get_error_message(data)}",
            ephemeral=True
        )
        return

    employee = data.get("employee", {})

    embed = discord.Embed(
        title="✅ 직원 직책 변경 완료",
        description=(
            f"직원번호: **{employee_number}**\n"
            f"변경된 직책: **{position.value}**"
        ),
        color=discord.Color.green()
    )

    embed.add_field(
        name="직원 이름",
        value=employee.get("employee_name", "-")
    )

    embed.add_field(
        name="현재 직급",
        value=employee.get("grade", "-")
    )

    await interaction.followup.send(
        embed=embed,
        ephemeral=True
    )




# =====================================================
# 12. /부서변경
# =====================================================

@bot.tree.command(
    name="부서변경",
    description="직원의 소속 부서를 변경합니다."
)
@app_commands.guild_only()
@app_commands.describe(
    employee_number="부서를 변경할 직원의 고유번호를 입력하세요.",
    department="공식 조직도에서 변경할 소속 부서를 선택하세요."
)
@app_commands.choices(
    department=[
        app_commands.Choice(name="경영본부", value="경영본부"),
        app_commands.Choice(name="경영기획부", value="경영기획부"),
        app_commands.Choice(name="경영지원본부", value="경영지원본부"),
        app_commands.Choice(name="인사총무부", value="인사총무부"),
        app_commands.Choice(name="재정회계부", value="재정회계부"),
        app_commands.Choice(name="정보보안부", value="정보보안부"),
        app_commands.Choice(name="여객사업본부", value="여객사업본부"),
        app_commands.Choice(name="여객운영부", value="여객운영부"),
        app_commands.Choice(name="여객서비스부", value="여객서비스부"),
        app_commands.Choice(name="역무관리부", value="역무관리부"),
        app_commands.Choice(name="물류사업본부", value="물류사업본부"),
        app_commands.Choice(name="화물운송부", value="화물운송부"),
        app_commands.Choice(name="물류운영부", value="물류운영부"),
        app_commands.Choice(name="기술안전본부", value="기술안전본부"),
        app_commands.Choice(name="철도기술부", value="철도기술부"),
        app_commands.Choice(name="시설관리부", value="시설관리부"),
        app_commands.Choice(name="안전관리부", value="안전관리부"),
        app_commands.Choice(name="감사실", value="감사실"),
        app_commands.Choice(name="홍보실", value="홍보실")
    ]
)
async def employee_department_change(
    interaction: discord.Interaction,
    employee_number: str,
    department: app_commands.Choice[str]
):
    if not await check_hr_permission(interaction):
        return

    await interaction.response.defer(ephemeral=True)

    endpoint = (
        "/api/v1/employees/"
        + quote(employee_number, safe="")
    )

    status, data = await api_request(
        "PATCH",
        endpoint,
        {"department": department.value}
    )

    if status != 200:
        await interaction.followup.send(
            f"❌ 부서 변경 실패\\n{get_error_message(data)}",
            ephemeral=True
        )
        return

    employee = data.get("employee", {})

    embed = discord.Embed(
        title="✅ 직원 부서 변경 완료",
        description=(
            f"직원번호: **{employee_number}**\\n"
            f"변경된 부서: **{department.value}**"
        ),
        color=discord.Color.green()
    )
    embed.add_field(
        name="직원 이름",
        value=employee.get("employee_name", "-"),
        inline=True
    )
    embed.add_field(
        name="현재 직급",
        value=employee.get("grade", "-"),
        inline=True
    )
    embed.add_field(
        name="현재 직책",
        value=employee.get("position", "-"),
        inline=True
    )

    await interaction.followup.send(
        embed=embed,
        ephemeral=True
    )



# =====================================================
# 12.1 Roblox 계정 연동 버튼 패널
# =====================================================

class RobloxLinkView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Roblox 계정 연동",
        style=discord.ButtonStyle.primary,
        custom_id="hrc:roblox_link:start",
        emoji="🔗"
    )
    async def start_link(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button
    ):
        await interaction.response.defer(ephemeral=True)

        status, data = await api_request(
            "POST",
            "/api/v1/roblox/link/discord/start",
            {"discord_user_id": str(interaction.user.id)}
        )

        if status not in (200, 201):
            await interaction.followup.send(
                f"연동 코드 발급 실패\n{get_error_message(data)}",
                ephemeral=True
            )
            return

        code = data.get("code")
        if not code:
            await interaction.followup.send(
                "서버에서 인증 코드를 받지 못했습니다. 담당자에게 문의해 주세요.",
                ephemeral=True
            )
            return

        embed = discord.Embed(
            title="Roblox 계정 연동 코드",
            description=(
                "하나철도공사 Roblox 게임에 접속한 뒤 채팅에 아래 명령어를 입력하세요.\n\n"
                f"`!연동 {code}`\n\n"
                "인증 코드는 10분 후 만료되며 한 번만 사용할 수 있습니다."
            ),
            color=discord.Color.blue()
        )
        await interaction.followup.send(embed=embed, ephemeral=True)


# View를 재시작 후에도 동작하도록 등록
bot.add_view(RobloxLinkView())



# =====================================================
# 12. Roblox 계정 연동 및 그룹 역할 명령어
# =====================================================

@bot.tree.command(
    name="연동패널설치",
    description="현재 채널에 Roblox 계정 연동 패널을 설치합니다. (인사담당자 전용)"
)
@app_commands.guild_only()
async def roblox_link_panel_install(interaction: discord.Interaction):
    if not await check_hr_permission(interaction):
        return

    if not isinstance(interaction.channel, discord.TextChannel):
        await interaction.response.send_message(
            "텍스트 채널에서 실행해 주세요.",
            ephemeral=True
        )
        return

    embed = discord.Embed(
        title="🚆 하나철도공사 Roblox 계정 연동",
        description=(
            "Discord 계정과 Roblox 계정을 연결하려면 아래 버튼을 눌러주세요.\n\n"
            "1. **Roblox 계정 연동** 버튼을 누릅니다.\n"
            "2. 개인 메시지로 받은 인증 코드를 확인합니다.\n"
            "3. 하나철도공사 Roblox 게임에서 `!연동 인증코드`를 입력합니다.\n"
            "4. 연동이 완료되면 Discord에서 `/연동상태`로 확인할 수 있습니다.\n\n"
            "인증 코드는 10분 동안 유효하며 한 번만 사용할 수 있습니다."
        ),
        color=discord.Color.blue()
    )
    embed.set_footer(text="HANA RAILROAD CORPORATION · ACCOUNT LINK")
    await interaction.response.send_message(
        "이 채널에 계정 연동 패널을 설치했습니다.",
        ephemeral=True
    )
    await interaction.channel.send(
        embed=embed,
        view=RobloxLinkView()
    )


@bot.tree.command(
    name="로블록스연동",
    description="Discord 계정과 Roblox 계정 연동을 시작합니다."
)
@app_commands.guild_only()
async def roblox_link_start(interaction: discord.Interaction):
    await interaction.response.defer(ephemeral=True)
    status, data = await api_request(
        "POST",
        "/api/v1/roblox/link/discord/start",
        {"discord_user_id": str(interaction.user.id)}
    )
    if status not in (200, 201):
        await interaction.followup.send(
            f"연동 코드 발급 실패\n{get_error_message(data)}",
            ephemeral=True
        )
        return

    code = data.get("code", "코드 확인 불가")
    embed = discord.Embed(
        title="Roblox 계정 연동",
        description=(
            "하나철도공사 Roblox 게임에 접속한 뒤 채팅에 "
            + "!연동 " + str(code) + " 를 입력하세요.\n\n"
            + "인증 코드: " + str(code) + "\n\n"
            + "코드는 10분 후 만료되며 한 번만 사용할 수 있습니다."
        ),
        color=discord.Color.blue()
    )
    await interaction.followup.send(embed=embed, ephemeral=True)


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

    embed = discord.Embed(
        title="Roblox 계정 연동 완료",
        description=(
            f"Roblox 사용자: {data.get('roblox_username', '-')}\n"
            f"Roblox ID: {data.get('roblox_user_id', '-')}\n"
            f"그룹 역할: {data.get('group_role_message', '확인 필요')}"
        ),
        color=discord.Color.green()
    )
    await interaction.followup.send(embed=embed, ephemeral=True)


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
            "현재 연결된 Roblox 계정이 없습니다. /로블록스연동으로 시작할 수 있습니다.",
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
