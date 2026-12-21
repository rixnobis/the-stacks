-- Plays a floor start to finish in PCSX-Redux, on the pad, the way a person would.
--
-- It holds no hooks into the game: it reads the run's numbers out of the console's RAM
-- (the engine's Persist table), makes the same floor with lua/library.lua, finds where the
-- archivist is by walking and turning and checking that the words of RAM follow, and then only
-- ever presses buttons. Room to room it goes for the nearest thing it can reach, tries
-- the first locked door it meets without its key, and shelves everything at the end.
--
-- Environment: PLAY_LUA (project scripts directory), PLAY_OUT, START_FRAME (when to press
-- Start on the title: another frame is another floor), PLAY_LIMIT (frames), PLAY_BURN
-- (seconds: sets the candle this short at the first door, and PLAY_MEET=1
-- (puts the keeper in the second room), the only things it ever writes.

local ffi = require('ffi')
local bit = require('bit')
local scripts, outdir = os.getenv('PLAY_LUA'), os.getenv('PLAY_OUT')
local burn = tonumber(os.getenv('PLAY_BURN') or '')
local meet = os.getenv('PLAY_MEET')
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

local isCaught = function() return false end
local CAUGHT = {}               -- thrown when the keeper has the archivist: whatever was going on is off
local function quit(code, why)
    if code ~= 0 and isCaught() then error(CAUGHT) end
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
local function setPersist(key, value)
    for i = 0, 15 do
        local a = table0 + 40 * i
        if bytes[a + 36] == 1 and ffi.string(bytes + a) == key then ram[(a + 32) / 4] = value end
    end
end
local function has(mask, b) return bit.band(mask, bit.lshift(1, b)) ~= 0 end

isCaught = function() return table0 and persist('caught') == 1 end

local at, turned            -- word indices of the player's position and heading
local function here() return ram[at] / M, ram[at + 2] / M end
local function heading() return ram[turned] / 1024 * math.pi end

-- Finds position and heading from the start spot: at the origin, facing north.
local function calibrate(eye)
    local spots = {}
    for i = 0, WORDS - 3 do
        if ram[i] == 0 and math.abs(ram[i + 1] - eye) < 8 and ram[i + 2] == 0 then spots[#spots + 1] = i end
    end
    press(UP, true) wait(24) press(UP, false) wait(6)
    for _, i in ipairs(spots) do
        if math.abs(ram[i]) < 3 and math.abs(ram[i + 1] - eye) < 8 and ram[i + 2] > 10 and ram[i + 2] < 200 then
            at = at or i
        end
    end
    if not at then quit(1, 'cannot find the archivist among ' .. #spots) end
    -- the heading (half a turn is 1024) sits in the second word after the position
    turned = at + 4
    local before = ram[turned]
    press(RIGHT, true) wait(20) press(RIGHT, false) wait(8)
    if ram[turned] - before < 60 or ram[turned] - before > 900 then quit(1, 'turning does not move the heading') end
    say('archivist at %06x, heading at %06x', at * 4, turned * 4)
end

-- Walks to (x, z) metres until within `near`, or until stop() says so. False when stuck.
local function walk(x, z, near, stop)
    local idle, bestd = 0, 1e9
    while true do
        if isCaught() then
            for _, b in ipairs({ UP, LEFT, RIGHT, SQUARE }) do press(b, false) end
            error(CAUGHT)
        end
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

    local visited, bumped, loads, worst, catches = { [1] = true }, false, 0, 0, 0
    local function through(d)
        local from = persist('room')
        local a = block().arrive[d]
        if math.abs(a.x) + math.abs(a.z) > 0 and not walk(0, 0, 0.5) then quit(1, 'stuck on the way to the middle of room ' .. from) end
        local gx, gz = DOORS[d][1] * 20, DOORS[d][2] * 20
        walk(a.x / M, a.z / M, 0.4)
        walk(gx, gz, 0.1, function() return persist('room') ~= from end)
        if persist('room') == from then return false end
        if isCaught() then error(CAUGHT) end
        local t0 = frame
        if meet then        -- the keeper is put in the next room, just come in and in no hurry
            wait(3)
            setPersist('kroom', persist('room'))
            setPersist('kdoor', 0)
            setPersist('kleft', 60 * 122880)
        end
        if burn then        -- the last seconds of the candle, to see the night end
            wait(3)
            setPersist('candle', burn * 122880)
        end
        while not arrived() do
            coroutine.yield()
            if frame - t0 > 1200 then quit(1, 'room ' .. persist('room') .. ' never came up') end
        end
        loads, worst = loads + 1, math.max(worst, frame - t0)
        say('room %d -> room %d (%s) in %d frames', from, persist('room'), block().name, frame - t0)
        wait(40)
        if burn then
            shot('the last of the candle')
            wait(burn * 60 + 120)
            shot('the candle is out')
            tap(START)
            wait(240)
            quit(0, 'FINISHED by candle')
        end
        if meet then
            local had, t = persist('candle'), frame
            while not isCaught() do
                shot('waiting for the keeper')
                wait(40)
                if frame - t > 1500 then quit(1, 'the keeper never came') end
            end
            wait(200)
            shot('caught')
            local lost = (had - persist('candle')) / 122880
            say('caught after %d frames: back in room %d, %.1f s of candle gone', frame - 200 - t, persist('room'), lost)
            if persist('room') ~= 1 or lost < 120 or lost > 150 then quit(1, 'not what being caught should do') end
            quit(0, 'FINISHED by keeper')
        end
        if not visited[persist('room')] then
            visited[persist('room')] = true
            shot('room ' .. persist('room') .. ' ' .. block().name)
        end
        return true
    end

    local function turn()
        local r, items = persist('room'), persist('items')
        local room = level.rooms[r]
        local book = room.book and not has(items, room.book - 1)
        local key = room.key and not has(items, 6 + room.key)
        local stub = r > 1 and not room.book and not room.key and (seed + r) % 2 == 0 and not has(persist('stubs'), r - 1)
        if stub then
            local spot = Spots[block().name].book
            walk(0, 0, 0.6)
            walk(spot[1], spot[2], 1.15)
            shot('at a candle stub')
            tap(CROSS)
            wait(20)
            shot('took a candle stub')
            if not has(persist('stubs'), r - 1) then quit(1, 'could not take the stub in room ' .. r) end
            say('room %d: took the candle stub', r)
        elseif book or key then
            local spot = Spots[block().name][book and 'book' or 'key']
            walk(0, 0, 0.6)
            walk(spot[1], spot[2], 1.15)
            wait(10)
            shot(book and 'at a book' or 'at a key')
            local t = frame
            press(CROSS, true)
            while persist('items') == items and frame - t < 60 do coroutine.yield() end
            press(CROSS, false)
            say('the press took %d frames', frame - t)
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
                if (all and n == 1) or (not all and ((o.book and not has(items, o.book - 1)) or (o.key and not has(items, 6 + o.key)))) then goal = n end
                for d = 1, 4 do
                    local e = level.edges[o.links[d] or 0]
                    if e and (e.lock == 0 or has(items, 6 + e.lock)) then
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
                    if e and e.lock > 0 and not has(items, 6 + e.lock) then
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
                wait(60)
                shot('the ending')
                tap(START)
                wait(240)       -- and back to the title, ready for another floor
                quit(0, string.format('FINISHED seed %d: %d room changes, slowest %d frames, caught %d times, %d s of candle left, %d frames in all', seed, loads, worst, catches, persist('candle') / 122880, frame))
            end
            if not through(first[goal]) then quit(1, 'door ' .. first[goal] .. ' of room ' .. r .. ' did not open') end
        end
    end
    while true do
        local ok, err = pcall(turn)
        if not ok then
            if err ~= CAUGHT then error(err, 0) end
            catches = catches + 1
            say('caught by the keeper')
            while isCaught() do coroutine.yield() end
            wait(90)
            shot('caught, back in the reading room')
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
