-- HRC Roblox game server integration
-- Place this Script in ServerScriptService.
-- Create a Roblox Secret named HRC_ROBLOX_GAME_SECRET in Creator Dashboard.
-- Enable HTTP Requests for this experience.

local Players = game:GetService("Players")
local HttpService = game:GetService("HttpService")
local ReplicatedStorage = game:GetService("ReplicatedStorage")

local API_BASE_URL = "https://hrc-api-cg6m.onrender.com"
local GAME_SECRET = HttpService:GetSecret("HRC_ROBLOX_GAME_SECRET")

local feedbackEvent = ReplicatedStorage:FindFirstChild("HRCLinkFeedback")
if not feedbackEvent then
    feedbackEvent = Instance.new("RemoteEvent")
    feedbackEvent.Name = "HRCLinkFeedback"
    feedbackEvent.Parent = ReplicatedStorage
end

local function notify(player, message)
    feedbackEvent:FireClient(player, message)
end

local function apiPost(path, payload)
    local response = HttpService:RequestAsync({
        Url = API_BASE_URL .. path,
        Method = "POST",
        Headers = {
            ["Content-Type"] = "application/json",
            ["x-roblox-game-secret"] = GAME_SECRET
        },
        Body = HttpService:JSONEncode(payload)
    })

    local decoded
    local ok, result = pcall(function()
        return HttpService:JSONDecode(response.Body)
    end)

    if ok then
        decoded = result
    else
        decoded = { detail = response.Body }
    end

    if not response.Success then
        local detail = decoded.detail
        if type(detail) == "table" then
            detail = detail.message or HttpService:JSONEncode(detail)
        end
        error(tostring(detail or "API 요청에 실패했습니다."))
    end

    return decoded
end

local function startLink(player)
    local ok, result = pcall(function()
        return apiPost("/api/v1/roblox/link/game/start", {
            roblox_user_id = player.UserId
        })
    end)

    if not ok then
        warn("[HRC Link] start failed: " .. tostring(result))
        notify(player, "연동 코드 발급에 실패했습니다. 잠시 후 다시 시도하세요.")
        return
    end

    notify(
        player,
        "연동 코드: " .. tostring(result.code)
            .. " | 10분 안에 Discord의 /연동확인 명령어에 입력하세요."
    )
end

local function completeLink(player, code)
    local ok, result = pcall(function()
        return apiPost("/api/v1/roblox/link/game/complete", {
            code = code,
            roblox_user_id = player.UserId
        })
    end)

    if not ok then
        warn("[HRC Link] complete failed for " .. player.Name .. ": " .. tostring(result))
        notify(player, "계정 연동에 실패했습니다. 코드가 만료되었는지 확인하세요.")
        return
    end

    notify(player, "Discord 계정 연동이 완료되었습니다.")
    print(string.format(
        "[HRC Link] linked Roblox %d to Discord %s",
        player.UserId,
        tostring(result.discord_user_id)
    ))
end

Players.PlayerAdded:Connect(function(player)
    player.Chatted:Connect(function(message)
        if message == "!연동코드" then
            startLink(player)
            return
        end

        local code = string.match(message, "^!연동%s+(%d%d%d%d%d%d%d%d)$")
        if code then
            completeLink(player, code)
        end
    end)
end)
