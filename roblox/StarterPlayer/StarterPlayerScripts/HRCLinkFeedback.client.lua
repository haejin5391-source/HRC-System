-- HRC Roblox account-link feedback
-- Place this LocalScript in StarterPlayer > StarterPlayerScripts.

local Players = game:GetService("Players")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local TweenService = game:GetService("TweenService")

local player = Players.LocalPlayer
local event = ReplicatedStorage:WaitForChild("HRCLinkFeedback")

local function showMessage(message)
    local gui = Instance.new("ScreenGui")
    gui.Name = "HRCLinkFeedbackGui"
    gui.ResetOnSpawn = false
    gui.Parent = player:WaitForChild("PlayerGui")

    local label = Instance.new("TextLabel")
    label.AnchorPoint = Vector2.new(0.5, 0)
    label.Position = UDim2.new(0.5, 0, 0, 36)
    label.Size = UDim2.new(0.82, 0, 0, 64)
    label.BackgroundColor3 = Color3.fromRGB(24, 38, 58)
    label.BackgroundTransparency = 0.08
    label.TextColor3 = Color3.fromRGB(255, 255, 255)
    label.TextWrapped = true
    label.Font = Enum.Font.GothamSemibold
    label.TextSize = 16
    label.Text = tostring(message)
    label.Parent = gui

    local corner = Instance.new("UICorner")
    corner.CornerRadius = UDim.new(0, 10)
    corner.Parent = label

    task.delay(9, function()
        if gui.Parent then
            local tween = TweenService:Create(
                label,
                TweenInfo.new(0.25),
                { BackgroundTransparency = 1, TextTransparency = 1 }
            )
            tween:Play()
            tween.Completed:Wait()
            gui:Destroy()
        end
    end)
end

event.OnClientEvent:Connect(showMessage)
