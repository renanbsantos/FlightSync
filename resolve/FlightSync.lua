-- FlightSync for DaVinci Resolve (free and Studio).
-- Install: copy to %APPDATA%\Blackmagic Design\DaVinci Resolve\Support\Fusion\Scripts\Utility\
-- Use:     Workspace > Scripts > FlightSync
-- Opens the FlightSync window. After "Create projects" it closes and the timelines are
-- imported here. The free Resolve blocks script windows (UIManager), so the interface
-- stays in FlightSync itself and this script only launches it and imports the result.

local app = resolve or (Resolve and Resolve()) or bmd.scriptapp("Resolve")
local SEP = package.config:sub(1, 1)
local result = (os.getenv("TEMP") or ".") .. SEP .. "FlightSync_resolve_result.txt"

local function exists(path)
    local f = path and io.open(path, "rb")
    if f then f:close() return true end
    return false
end

local function quote(s) return '"' .. s .. '"' end

local function alert(text)
    print("FlightSync: " .. text)
    -- ASCII only: mshta receives the text through the ANSI code page.
    os.execute('start "" mshta "javascript:alert(\'FlightSync\\n\\n' .. text:gsub("'", "") .. '\');close()"')
end

local function engine()
    -- FLIGHTSYNC_ENGINE overrides the search, e.g. for a source checkout:
    -- "C:\FlightSync\.venv\Scripts\pythonw.exe" -X utf8 "C:\FlightSync\app.py"
    local configured = os.getenv("FLIGHTSYNC_ENGINE")
    if configured and configured ~= "" then return configured end
    local home = os.getenv("USERPROFILE") or ""
    local candidates = {
        (os.getenv("LOCALAPPDATA") or "") .. "\\Programs\\FlightSync\\FlightSync.exe",
        home .. "\\Downloads\\FlightSync.exe",
        home .. "\\Desktop\\FlightSync.exe",
    }
    for _, path in ipairs(candidates) do
        if exists(path) then return quote(path) end
    end
end

local function timelineSize(path)
    local f = io.open(path, "r")
    if not f then return nil end
    local text = f:read(4096) or ""
    f:close()
    return text:match('<format id="r1" width="(%d+)" height="(%d+)"')
end

local function import(files, label)
    local pm = app:GetProjectManager()
    local project = pm:GetCurrentProject()
    -- Use the open project only while it is empty, so existing edits are never mixed in.
    if not project or project:GetTimelineCount() > 0 then
        project = pm:CreateProject("FlightSync " .. label .. " " .. os.date("%Y%m%d_%H%M%S"))
        if not project then
            alert("Could not create a new Resolve project.")
            return
        end
    end
    local w, h = timelineSize(files[1])
    project:SetSetting("timelineResolutionWidth", w or "1080")
    project:SetSetting("timelineResolutionHeight", h or "1080")
    project:SetSetting("timelineFrameRate", "60")
    project:SetSetting("timelinePlaybackFrameRate", "60")

    local pool = project:GetMediaPool()
    local folder = pool:AddSubFolder(pool:GetRootFolder(), label)
    if folder then pool:SetCurrentFolder(folder) end
    local first, failed = nil, {}
    for _, path in ipairs(files) do
        local name = path:match("([^\\/]+)%.fcpxml$")
        local timeline = pool:ImportTimelineFromFile(path, {timelineName = name, importSourceClips = true})
        if timeline then
            first = first or timeline
        else
            failed[#failed + 1] = name
        end
    end
    if first then project:SetCurrentTimeline(first) end
    pm:SaveProject()
    app:OpenPage("edit")
    print(string.format("FlightSync: %d timelines in project %s", #files - #failed, project:GetName()))
    if #failed > 0 then alert("Some timelines could not be imported: " .. table.concat(failed, ", ")) end
end

local command = engine()
if not command then
    alert("FlightSync.exe not found. Copy it to LOCALAPPDATA/Programs/FlightSync, Downloads or Desktop, or set FLIGHTSYNC_ENGINE.")
    return
end
os.remove(result)
-- popen waits until the FlightSync window closes. The outer quotes keep cmd /c from
-- stripping the quotes around the program path.
local pipe = io.popen(quote(command .. " --resolve " .. quote(result)))
if pipe then
    pipe:read("*a")
    pipe:close()
end

local files, out = {}, nil
local f = io.open(result, "r")
if not f then
    print("FlightSync: closed without creating projects.")
    return
end
for line in f:lines() do
    local kind, rest = line:match("^(%u+) (.*)$")
    if kind == "FILE" then files[#files + 1] = rest
    elseif kind == "DONE" then out = rest:match("^%d+ %d+ (.*)$") end
end
f:close()
if #files == 0 then
    alert("No timelines were created.")
    return
end
import(files, (out or ""):match("([^\\/]+)$") or "FlightSync")
