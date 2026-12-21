-- Plays a floor start to finish in PCSX-Redux, on the pad, the way a person would.
--
-- It holds no hooks into the game: it reads the run's numbers out of the console's RAM
-- (the engine's Persist table), makes the same floor with lua/library.lua, finds where the
-- archivist is by walking and turning and seeing which words of RAM follow, and then only
-- ever presses buttons. Room to room it goes for the nearest thing it can reach, tries
-- the first locked door it meets without its key, and shelves everything at the end.
--
-- Environment: PLAY_LUA (project scripts directory), PLAY_OUT, START_FRAME (when to press
-- Start on the title: another frame is another floor), PLAY_LIMIT (frames).

local ffi = require('ffi')
local bit = require('bit')
local scripts, outdir = os.getenv('PLAY_LUA'), os.getenv('PLAY_OUT')
local startFrame, limit = tonumber(os.getenv('START_FRAME') or 600), tonumber(os.getenv('PLAY_LIMIT') or 60000)
dofile(scripts .. '/library.lua')
dofile(scripts .. '/floor.lua')
dofile(scripts .. '/../spots.lua')

local START, UP, RIGHT, LEFT, CROSS, SQUARE = 3, 4, 5, 7, 14, 15
local M = 4096 / 100            -- raw position units in a metre
local ram = ffi.cast('int32_t*', PCSX.getMemPtr())
local bytes = ffi.cast('uint8_t*', PCSX.getMemPtr())
local WORDS = 0x200000 / 4
local pad = PCSX.SIO0.slots[1].pads[1]
local frame, shots = 0, 0

local function press(b, on)
    if on then pad.setOverride(b) else pad.clearOverride(b) end
end
local function say(...) print('PLAY ' .. frame .. ' ' .. string.format(...)) end
local function wait(n) for _ = 1, n do coroutine.yield() end end
local function tap(b) press(b, true) wait(6) press(b, false) wait(6) end

local function shot(name)
    local ss = PCSX.GPU.takeScreenShot()
    shots = shots + 1
    local f = Support.File.open(string.format('%s/shot-%d.raw', outdir, frame), 'TRUNCATE')
    f:writeMoveSlice(ss.data)
    f:close()
    print('SHOT ' .. frame .. ' ' .. ss.width .. ' ' .. ss.height .. ' ' .. name)
end

local function quit(code, why)
    say('%s', why)
    shot(code == 0 and 'finished' or 'failed')
    PCSX.quit(code)
    while true do coroutine.yield() end
end

-- Persist entries: char key[32], int32 value, bool used
local table0
local function findPersist()
    for a = 0, 0x200000 - 640, 4 do
        if ram[a / 4] == 0x64656573 and ram[a / 4 + 1] == 0 and bytes[a + 36] == 1
            and ffi.string(bytes + a + 40) == 'room' then
            table0 = a
            return true
        end
    end
end
local function persist(key)
    for i = 0, 15 do
        local a = table0 + 40 * i
        if bytes[a + 36] == 1 and ffi.string(bytes + a) == key then return ram[(a + 32) / 4] end
    end
    return 0
end
local function has(mask, b) return bit.band(mask, bit.lshift(1, b)) ~= 0 end

local at, turned            -- word indices of the player's position and heading
local function here() return ram[at] / M, ram[at + 2] / M end
local function heading() return ram[turned] / 1024 * math.pi end

-- Finds position and heading from the start spot: at the origin, facing north.
local function calibrate(eye)
    local spots = {}
    for i = 0, WORDS - 3 do
        if ram[i] == 0 and ram[i + 1] == eye and ram[i + 2] == 0 then spots[#spots + 1] = i end
    end
    press(UP, true) wait(24) press(UP, false) wait(6)
    for _, i in ipairs(spots) do
        if math.abs(ram[i]) < 3 and math.abs(ram[i + 1] - eye) < 6 and ram[i + 2] > 10 and ram[i + 2] < 120 then
            at = at or i
        end
    end
    if not at then quit(1, 'cannot find the archivist among ' .. #spots) end
    local s0 = ffi.new('int32_t[?]', WORDS)
    ffi.copy(s0, ram, 0x200000)
    press(RIGHT, true) wait(20) press(RIGHT, false) wait(8)
    local s1 = ffi.new('int32_t[?]', WORDS)
    ffi.copy(s1, ram, 0x200000)
    wait(10)
    local keep = {}
    for i = 0, WORDS - 1 do
        local v = s1[i]
        if s0[i] == 0 and v == ram[i] and v > 40 and v < 900 then keep[#keep + 1] = i end
    end
    press(LEFT, true) wait(20) press(LEFT, false) wait(8)
    for _, i in ipairs(keep) do
        local v = ram[i]
        if math.abs(v) < 40 or math.abs(v - 2048) < 40 then turned = turned or i end
    end
    if not turned then quit(1, 'cannot find the heading among ' .. #keep) end
    say('archivist at %06x, heading at %06x', at * 4, turned * 4)
end

-- Walks to (x, z) metres until within `near`, or until stop() says so. False when stuck.
local function walk(x, z, near, stop)
    local idle, bestd = 0, 1e9
    while true do
        if stop and stop() then break end
        local px, pz = here()
        local dx, dz = x - px, z - pz
        local d = math.sqrt(dx * dx + dz * dz)
        if d < near then break end
        local off = math.atan2(dx, dz) - heading()
        while off > math.pi do off = off - 2 * math.pi end
        while off < -math.pi do off = off + 2 * math.pi end
        press(RIGHT, off > 0.06)
        press(LEFT, off < -0.06)
        press(UP, math.abs(off) < 0.35)
        press(SQUARE, math.abs(off) < 0.2 and d > 1.5)
        if d < bestd - 0.05 then bestd, idle = d, 0 else idle = idle + 1 end
        if idle > 240 then
            for _, b in ipairs({ UP, LEFT, RIGHT, SQUARE }) do press(b, false) end
            return false
        end
        coroutine.yield()
    end
    for _, b in ipairs({ UP, LEFT, RIGHT, SQUARE }) do press(b, false) end
    return true
end

local DOORS = { { 0, 1 }, { 1, 0 }, { 0, -1 }, { -1, 0 } }

local function play()
    wait(startFrame)
    shot('title')
    tap(START)
    while not findPersist() do wait(10) if frame > startFrame + 600 then quit(1, 'no run began') end end
    local seed = persist('seed')
    local level = Library.generate(seed, Blocks, FloorSpec)
    say('seed %d: %d rooms, %d doors', seed, #level.rooms, #level.edges)
    for r, room in ipairs(level.rooms) do
        local s = ''
        for d = 1, 4 do
            local e = level.edges[room.links[d] or 0]
            if e then s = s .. ' ' .. ('NESW'):sub(d, d) .. (e.a == r and e.b or e.a) .. (e.lock > 0 and '(lock ' .. e.lock .. ')' or '') end
        end
        say('  room %d %s%s%s%s', r, Blocks[room.block].name, s, room.key and ', key ' .. room.key or '', room.book and ', book ' .. room.book or '')
    end

    local function spawn() return Blocks[level.rooms[persist('room')].block].arrive[persist('door')] end
    local function block() return Blocks[level.rooms[persist('room')].block] end
    local function arrived()
        local a = spawn()
        return math.abs(ram[at] - a.x) < 2 and math.abs(ram[at + 2] - a.z) < 2
    end
    wait(150)
    shot('first room')
    calibrate(Blocks[1].arrive[0].y)

    local visited, bumped, loads, worst = { [1] = true }, false, 0, 0
    local function through(d)
        local from = persist('room')
        local a = block().arrive[d]
        if math.abs(a.x) + math.abs(a.z) > 0 and not walk(0, 0, 0.5) then quit(1, 'stuck on the way to the middle of room ' .. from) end
        local gx, gz = DOORS[d][1] * 20, DOORS[d][2] * 20
        walk(a.x / M, a.z / M, 0.4)
        walk(gx, gz, 0.1, function() return persist('room') ~= from end)
        if persist('room') == from then return false end
        local t0 = frame
        while not arrived() do
            coroutine.yield()
            if frame - t0 > 1200 then quit(1, 'room ' .. persist('room') .. ' never came up') end
        end
        loads, worst = loads + 1, math.max(worst, frame - t0)
        say('room %d -> room %d (%s) in %d frames', from, persist('room'), block().name, frame - t0)
        wait(40)
        if not visited[persist('room')] then
            visited[persist('room')] = true
            shot('room ' .. persist('room') .. ' ' .. block().name)
        end
        return true
    end

    while true do
        local r, items = persist('room'), persist('items')
        local room = level.rooms[r]
        local book = room.book and not has(items, room.book - 1)
        local key = room.key and not has(items, 7 + room.key)
        if book or key then
            local spot = Spots[block().name][book and 'book' or 'key']
            walk(0, 0, 0.6)
            walk(spot[1], spot[2], 1.15)
            wait(10)
            shot(book and 'at a book' or 'at a key')
            tap(CROSS)
            wait(20)
            shot(book and 'took a book' or 'took a key')
            if persist('items') == items then quit(1, 'could not pick up in room ' .. r) end
            say('room %d: took %s', r, book and 'book ' .. room.book or 'key ' .. room.key)
        else
            -- the first step towards the nearest room worth going to
            local all = true
            for _, o in ipairs(level.rooms) do
                if o.book and not has(items, o.book - 1) then all = false end
            end
            local first, queue, head, goal = { [r] = 0 }, { r }, 1, nil
            while queue[head] and not goal do
                local n = queue[head]
                head = head + 1
                local o = level.rooms[n]
                if (all and n == 1) or (not all and ((o.book and not has(items, o.book - 1)) or (o.key and not has(items, 7 + o.key)))) then goal = n end
                for d = 1, 4 do
                    local e = level.edges[o.links[d] or 0]
                    if e and (e.lock == 0 or has(items, 7 + e.lock)) then
                        local to = e.a == n and e.b or e.a
                        if not first[to] then
                            first[to] = n == r and d or first[n]
                            queue[#queue + 1] = to
                        end
                    end
                end
            end
            if not goal then quit(1, 'nothing left within reach') end
            if not bumped then
                for d = 1, 4 do
                    local e = level.edges[room.links[d] or 0]
                    if e and e.lock > 0 and not has(items, 7 + e.lock) then
                        bumped = true
                        local a = block().arrive[d]
                        walk(0, 0, 0.5)
                        walk(a.x / M, a.z / M, 0.4)
                        local t = frame
                        walk(DOORS[d][1] * 20, DOORS[d][2] * 20, 0.1, function() return frame - t > 60 end)
                        shot('locked door')
                        if persist('room') ~= r then quit(1, 'walked through a locked door') end
                        say('room %d: door %s is locked and stays shut', r, ('NESW'):sub(d, d))
                        walk(0, 0, 0.5)
                        break
                    end
                end
            end
            if goal == r then
                local s = Spots.reading.shelf
                walk(0, 0, 0.5)
                walk(s[1], s[2], 1.3)
                shot('at the shelf')
                tap(CROSS)
                wait(30)
                if persist('shelved') ~= 2 ^ level.books - 1 then quit(1, 'the shelf did not take the books') end
                quit(0, string.format('FINISHED seed %d: %d room changes, slowest %d frames, %d frames in all', seed, loads, worst, frame))
            end
            if not through(first[goal]) then quit(1, 'door ' .. first[goal] .. ' of room ' .. r .. ' did not open') end
        end
    end
end

local run = coroutine.create(play)
playListener = PCSX.Events.createEventListener('GPU::Vsync', function()
    frame = frame + 1
    local ok, err = coroutine.resume(run)
    if not ok then
        print('PLAY error ' .. tostring(err))
        PCSX.quit(1)
    end
    if frame > limit then
        say('out of time in room %d', table0 and persist('room') or 0)
        PCSX.quit(1)
    end
end)
