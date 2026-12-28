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
-- (puts the keeper in the second room), the only things it ever writes. PLAY_DODGE=1 keeps out
-- of the keeper's way on what the game tells a player: he is in the room, or his steps were heard
-- next door. Without it the archivist walks on as if he was not there. PLAY_BLIND=1 hides the plan of
-- the floor from the archivist: only rooms walked into are known, with their doors, as for a player.
-- PLAY_PUSH=1 walks at every piece of furniture in each kind of room, from two sides, with a candle that
-- does not burn down; PLAY_PUSH=cross does it in that kind of room only. Any run fails when the archivist leaves the floor or stands in the furniture.
-- PLAY_NIGHT (1 to 4) picks the night on the title, with the buttons that open them all.

local ffi = require('ffi')
local bit = require('bit')
local scripts, outdir = os.getenv('PLAY_LUA'), os.getenv('PLAY_OUT')
local burn = tonumber(os.getenv('PLAY_BURN') or '')
local meet, dodge, blind = os.getenv('PLAY_MEET'), os.getenv('PLAY_DODGE'), os.getenv('PLAY_BLIND')
local push = os.getenv('PLAY_PUSH')
local night = tonumber(os.getenv('PLAY_NIGHT') or 1)
local startFrame, limit = tonumber(os.getenv('START_FRAME') or 600), tonumber(os.getenv('PLAY_LIMIT') or 60000)
dofile(scripts .. '/library.lua')
dofile(scripts .. '/floor.lua')
dofile(scripts .. '/../spots.lua')

local START, UP, RIGHT, LEFT, L2, R2, CROSS, SQUARE = 3, 4, 5, 7, 8, 9, 14, 15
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
local function tap(b) press(b, true) wait(12) press(b, false) wait(6) end

local function shot(name)
    local ss = PCSX.GPU.takeScreenShot()
    shots = shots + 1
    local f = Support.File.open(string.format('%s/shot-%d.raw', outdir, frame), 'TRUNCATE')
    f:writeMoveSlice(ss.data)
    f:close()
    print('SHOT ' .. frame .. ' ' .. ss.width .. ' ' .. ss.height .. ' ' .. name)
end

local isCaught = function() return false end
local SEEN = {}                 -- thrown when the keeper is in the room and the archivist means to leave it
local keeperHere = function() return false end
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
    for a = 80, 0x200000 - 640, 4 do      -- night and reached come first, from the title
        if ram[a / 4] == 0x64656573 and ram[a / 4 + 1] == 0 and bytes[a + 36] == 1
            and ffi.string(bytes + a + 40) == 'room' then
            table0 = a - 80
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
local eyes, lifted          -- the height of his eyes on the floor; the frame he was first seen off it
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
    eyes = ram[at + 1]
    say('archivist at %06x, heading at %06x', at * 4, turned * 4)
end

-- Walks to (x, z) metres until within `near`, or until stop() says so. False when stuck, for `patience` frames.
local function walk(x, z, near, stop, patience)
    local idle, bestd = 0, 1e9
    while true do
        if isCaught() then
            for _, b in ipairs({ UP, LEFT, RIGHT, SQUARE }) do press(b, false) end
            error(CAUGHT)
        end
        if keeperHere() then
            for _, b in ipairs({ UP, LEFT, RIGHT, SQUARE }) do press(b, false) end
            error(SEEN)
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
        if idle > (patience or 240) then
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
    press(L2, true) press(R2, true) wait(10)
    for _ = 2, night do tap(RIGHT) end
    press(L2, false) press(R2, false) wait(10)
    shot('title')
    tap(START)
    while not findPersist() do wait(10) if frame > startFrame + 600 then quit(1, 'no run began') end end
    local seed = persist('seed')
    local level = Library.generate(seed, Blocks, Nights[night])
    if persist('night') ~= night then quit(1, 'the title began night ' .. persist('night')) end
    say('night %d, seed %d: %d rooms, %d doors', night, seed, #level.rooms, #level.edges)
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
        local a = spawn()       -- none between the game's writes of the room and of the door
        return a and math.abs(ram[at] - a.x) < 2 and math.abs(ram[at + 2] - a.z) < 2
    end
    wait(150)
    shot('first room')
    calibrate(Blocks[1].arrive[0].y)

    -- walks at every piece of furniture in the room
    local pushed, kinds, pushes = {}, 0, 0
    local function shove()
        local name = block().name
        if not push or pushed[name] or (push ~= '1' and push ~= name) then return end
        local wide, deep = Spots[name].size[1] - 1.8, Spots[name].size[2] - 1.8     -- short of the doors
        local r = persist('room')
        for _, p in ipairs(Pieces[name]) do
            local x, z = (p[2] + p[4]) / 2, (p[3] + p[5]) / 2
            for _, from in ipairs({ { math.max(-wide, math.min(wide, x)), 0 }, { 0, math.max(-deep, math.min(deep, z)) } }) do
                walk(0, 0, 0.5, nil, 60)
                walk(from[1], from[2], 0.3, nil, 60)
                walk(x, z, 0.1, nil, 60)
                if persist('room') ~= r then quit(1, 'walked out of the ' .. name .. ' room while pushing at the ' .. p[1]) end
                local hx, hz = here()
                pushes = pushes + 1
                if not lifted and hx > p[2] - 0.2 and hx < p[4] + 0.2 and hz > p[3] - 0.2 and hz < p[5] + 0.2 then
                    quit(1, string.format('stands in the %s of the %s room, at %.2f, %.2f', p[1], name, hx, hz))
                end
            end
        end
        walk(0, 0, 0.5)
        pushed[name], kinds = true, kinds + 1
        say('room %d: pushed at everything in the %s room', persist('room'), name)
    end

    local visited, bumped, loads, worst, catches, dodges = { [1] = true }, false, 0, 0, 0, 0

    -- The keeper's round, followed from what Persist held at the last door: he moves on the clock, so
    -- this says when "The keeper is here" or "Footsteps, to the east" is on the screen.
    local ROUND = Nights[night].round * 122880
    local k, heard, fleeing = nil, nil, false
    local function follow()
        k = { here = persist('room'), room = persist('kroom'), door = persist('kdoor'), step = persist('kstep'), left = persist('kleft'), at = frame }
        heard = nil
    end
    local function other(r, d)
        local e = level.edges[level.rooms[r].links[d] or 0]
        return e and (e.a == r and e.b or e.a)
    end
    local function round()
        while k and frame - k.at > k.left / 2048 do
            k.at, k.left, k.step, k.moved = k.at + k.left / 2048, ROUND, k.step + 1, true
            local d = Library.round(level, seed, k.step, k.room, k.door, persist('items'))
            if not d then return end
            k.room, k.door = other(k.room, d), Library.opposite(d)
            heard = nil
            for side = 1, 4 do
                if other(k.here, side) == k.room then heard = k.room end
            end
        end
    end
    keeperHere = function()
        if not dodge or not k or fleeing then return false end
        round()
        return k.here == persist('room') and k.room == k.here
    end
    local function through(d, straight)
        local from = persist('room')
        local a = block().arrive[d]
        if not straight and math.abs(a.x) + math.abs(a.z) > 0 and not walk(0, 0, 0.5) then quit(1, 'stuck on the way to the middle of room ' .. from) end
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
        if push then wait(3) setPersist('candle', 540 * 122880) end
        if burn then        -- the last seconds of the candle, to see the night end
            wait(3)
            setPersist('candle', burn * 122880)
        end
        while not arrived() do
            coroutine.yield()
            if frame - t0 > 1200 then quit(1, 'room ' .. persist('room') .. ' never came up') end
        end
        follow()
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
            if persist('room') ~= 1 or lost < 60 or lost > 90 then quit(1, 'not what being caught should do') end
            quit(0, 'FINISHED by keeper')
        end
        if not visited[persist('room')] then
            visited[persist('room')] = true
            shot('room ' .. persist('room') .. ' ' .. block().name)
        end
        return true
    end

    -- which door he stands at as he appears: the game's own choice, which a player sees on the screen
    local function stands()
        local goal = Library.round(level, seed, k.step + 1, k.room, k.door, persist('items')) or 0
        local best, side = -1, 0
        for _, d in ipairs({ k.door, goal, 1, 2, 3, 4 }) do
            local a = block().arrive[d]
            if a and best <= 10000 then
                local far = (ram[at] - a.x) ^ 2 + (ram[at + 2] - a.z) ^ 2
                if far > best then best, side = far, d end
            end
        end
        return side
    end
    -- out by the nearest open door that is not his, then wait for his next move
    local function flee()
        fleeing = true
        local r, x, z = persist('room'), here()
        local best, way = 1e9, persist('door')
        local his = stands()
        for d = 1, 4 do
            local e = level.edges[level.rooms[r].links[d] or 0]
            if e and d ~= his and (e.lock == 0 or has(persist('items'), 6 + e.lock)) then
                local a = block().arrive[d]
                local far = (a.x / M - x) ^ 2 + (a.z / M - z) ^ 2
                if far < best then best, way = far, d end
            end
        end
        dodges = dodges + 1
        say('room %d: the keeper is here, out by door %s', r, ('NESW'):sub(way, way))
        shot('the keeper is here')
        if not through(way, true) then quit(1, 'could not leave room ' .. r) end
        fleeing = false
        if k.room == r then heard = r end
    end
    -- stands still while he is known to be in room r
    local function hold(r)
        if not dodge or heard ~= r then return end
        local t = frame
        while heard == r do
            if isCaught() then error(CAUGHT) end
            if keeperHere() then error(SEEN) end
            if frame - t > 3000 then quit(1, 'he never leaves room ' .. r) end
            coroutine.yield()
        end
        wait(30)
        say('room %d: waited %d frames for him to leave room %d', persist('room'), frame - t, r)
    end

    local function turn()
        if keeperHere() then error(SEEN) end
        shove()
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
            if book then        -- its page; the candle and the keeper wait until it is closed
                local t = frame
                wait(50)
                shot('a page')
                tap(CROSS)
                wait(30)
                shot('the page closed')
                if k then k.at = k.at + frame - t - 30 end
            end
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
                if all and n == 1 then goal = n
                elseif all then -- on the way home, past what is left
                elseif blind and not visited[n] then goal = n
                elseif (o.book and not has(items, o.book - 1)) or (o.key and not has(items, 6 + o.key)) then goal = n end
                for d = 1, blind and not visited[n] and 0 or 4 do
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
                wait(300)       -- the memory card
                shot('the ending')
                tap(START)
                wait(240)       -- and back to the title, ready for another floor
                quit(0, string.format('FINISHED night %d seed %d: %d room changes, slowest %d frames, caught %d times, dodged %d, %d s of candle left, %d kinds of room pushed at in %d goes, %d frames in all', night, seed, loads, worst, catches, dodges, persist('candle') / 122880, kinds, pushes, frame))
            end
            hold(other(r, first[goal]))
            if not through(first[goal]) then quit(1, 'door ' .. first[goal] .. ' of room ' .. r .. ' did not open') end
        end
    end
    while true do
        local ok, err = pcall(turn)
        if not ok and err == SEEN then ok, err = pcall(flee) end
        if not ok then
            fleeing = false
            if err ~= CAUGHT then error(err, 0) end
            catches = catches + 1
            say('caught by the keeper')
            while isCaught() do coroutine.yield() end
            wait(90)
            follow()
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
    if eyes and not lifted and eyes - ram[at + 1] > 4 then      -- up is minus
        lifted = frame
        say('off the floor by %.2f m', (eyes - ram[at + 1]) / M)
    end
    if lifted and frame > lifted + 120 then     -- long enough to see where he ends up
        say('left the floor in room %d, now %.2f m up at %.2f, %.2f', persist('room'), (eyes - ram[at + 1]) / M, here())
        shot('off the floor')
        PCSX.quit(1)
        eyes = nil
    end
    if frame > limit then
        say('out of time in room %d', table0 and persist('room') or 0)
        PCSX.quit(1)
    end
end)
