-- HRC Roblox game server integration
-- Place this Script in ServerScriptService.
-- In Creator Dashboard, create a Secret named HRC_ROBLOX_GAME_SECRET.
-- Enable HTTP Requests for the experience.

local Players = game:GetService("Players")
local HttpService = game:GetService("HttpService")

local API_BASE_URL = "https://hrc-api-cg6m.onrender.com"
local GAME_SECRET = HttpService:GetSecret("HRC_ROBLOX_GAME_SECRET")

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
        error((decoded.detail and tostring(decoded.detail)) or "API request failed")
    end

    return decoded
end

local function tell(player, message)
    -- Simple in-game feedback. Replace with a custom GUI later if desired.
    player:Kick(message)
end

local function startLink(player)
    local ok, result = pcall(function()
        return apiPost("/api/v1/roblox/link/game/start", {
            roblox_user_id = player.UserId
        })
    end)

    if not ok then
        warn("[HRC Link] start failed: " .. tostring(result))
        return
    end

    print(string.format(
        "[HRC Link] %s (%d) link code: %s",
        player.Name,
        player.UserId,
        tostring(result.code)
    ))
    -- The code is sent through the player's private system message in chat.
    local message = string.format(
        "[하나철도공사] 연동 코드: %s | 10분 안에 Discord /연동확인 명령어에 입력하세요.",
        tostring(result.code)
    )
    pcall(function()
        local TextChatService = game:GetService("TextChatService")
        local channel = TextChatService:WaitForChild("TextChannels"):FindFirstChild("RBXGeneral")
        if channel then
            channel:DisplaySystemMessage(message)
        end
    end)
    print("[HRC Link] " .. message)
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
        return
    end

    local message = "[하나철도공사] Discord 계정 연동이 완료되었습니다."
    pcall(function()
        local TextChatService = game:GetService("TextChatService")
        local channel = TextChatService:WaitForChild("TextChannels"):FindFirstChild("RBXGeneral")
        if channel then
            channel:DisplaySystemMessage(message)
        end
    end)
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
