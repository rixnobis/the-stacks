-- The library: the room graph of one floor, its locks, keys and books, and the
-- check that a floor can be finished.
--
-- Plain Lua with no engine calls and no fractions, so the same file runs on the
-- console (psxlua: 5.2 with 32-bit integers for numbers) and under any desktop
-- Lua (tests/library.lua). There is no `/` here for that reason, and every
-- intermediate stays below 2^31.
--
-- A floor is { rooms, edges, keys, books }:
--   rooms[r] = { block, x, y, links = { [dir] = edge }, key = k or nil, book = n or nil }
--   edges[e] = { a, da, b, db, lock = k or 0 }   room a's door da meets room b's door db
-- Room 1 is the reading room: the run starts and ends there. Directions go
-- round the compass: 1 north, 2 east, 3 south, 4 west.

local Library = {}

local DX, DY = { 0, 1, 0, -1 }, { 1, 0, -1, 0 }

function Library.opposite(d)
    if d > 2 then return d - 2 end
    return d + 2
end

-- L'Ecuyer's three-way 16-bit generator (CACM 31(6), 1988): products stay under
-- 2^23, period about 8e12.
function Library.random(seed)
    local s1, s2, s3 = seed % 32362 + 1, seed % 31726 + 1, seed % 31656 + 1
    local function pick(n)
        s1 = (157 * s1) % 32363
        s2 = (146 * s2) % 31727
        s3 = (142 * s3) % 31657
        -- the console's % is C's, which keeps the sign: never hand it a negative
        return (s1 - s2 + s3 + 32362) % 32362 % n + 1
    end
    for _ = 1, 4 do pick(1) end
    return pick
end

-- Rooms reachable from room 1 when the locks in `opened` are open (a set by key
-- number) and the edge `cut`, if given, is gone. Returns the set and its size.
local function reach(level, opened, cut)
    local seen, queue, n = { [1] = true }, { 1 }, 1
    local head = 1
    while head <= n do
        local r = queue[head]
        head = head + 1
        for d = 1, 4 do
            local e = level.rooms[r].links[d]
            if e and e ~= cut then
                local edge = level.edges[e]
                if edge.lock == 0 or opened[edge.lock] then
                    local to = edge.a
                    if to == r then to = edge.b end
                    if not seen[to] then
                        seen[to] = true
                        n = n + 1
                        queue[n] = to
                    end
                end
            end
        end
    end
    return seen, n
end

local function join(level, a, da, b)
    local db = Library.opposite(da)
    local e = #level.edges + 1
    level.edges[e] = { a = a, da = da, b = b, db = db, lock = 0 }
    level.rooms[a].links[da] = e
    level.rooms[b].links[db] = e
end

-- Grows the rooms on a grid, door to door. nil when it runs out of open doors.
local function grow(pick, blocks, spec)
    local level = { rooms = { { block = 1, x = 0, y = 0, links = {} } }, edges = {} }
    local grid = { [0] = 1 }
    local used = {}
    for i = 1, #blocks do used[i] = 0 end
    while #level.rooms < spec.rooms do
        local open = {}
        for r = 1, #level.rooms do
            local room = level.rooms[r]
            for d = 1, 4 do
                if blocks[room.block].doors[d] and not room.links[d]
                    and not grid[(room.y + DY[d]) * 64 + room.x + DX[d]] then
                    open[#open + 1] = r * 8 + d
                end
            end
        end
        if #open == 0 then return nil end
        local at = open[pick(#open)]
        local d = at % 8
        local r = 1
        while r * 8 + d ~= at do r = r + 1 end
        local from, back = level.rooms[r], Library.opposite(d)
        -- the least used block with a door on that side, never the room next door again
        -- and never a dead end while it would close the floor's last open door
        local least, fits = nil, {}
        for i = 2, #blocks do
            local b = blocks[i]
            if b.doors[back] and i ~= from.block and (b.count > 1 or #open > 1 or #level.rooms + 1 == spec.rooms) then
                if not least or used[i] < least then least, fits = used[i], {} end
                if used[i] == least then fits[#fits + 1] = i end
            end
        end
        if #fits == 0 then return nil end
        local block = fits[pick(#fits)]
        used[block] = used[block] + 1
        local n = #level.rooms + 1
        level.rooms[n] = { block = block, x = from.x + DX[d], y = from.y + DY[d], links = {} }
        grid[level.rooms[n].y * 64 + level.rooms[n].x] = n
        join(level, r, d, n)
    end
    -- some neighbours that both have a door on the shared side get it opened: loops
    for r = 1, #level.rooms do
        local room = level.rooms[r]
        for d = 1, 2 do
            local to = grid[(room.y + DY[d]) * 64 + room.x + DX[d]]
            if to and not room.links[d] and blocks[room.block].doors[d]
                and blocks[level.rooms[to].block].doors[Library.opposite(d)] and pick(3) > 1 then
                join(level, r, d, to)
            end
        end
    end
    return level
end

-- One attempt at a floor. Locks go on doors with no way round; each key goes in a
-- room that is reachable with the keys placed before it. nil when it does not fit.
function Library.generate(seed, blocks, spec)
    local pick = Library.random(seed)
    local level = grow(pick, blocks, spec)
    if not level then return nil end
    level.keys, level.books = spec.locks, spec.books

    local bridges = {}
    for e = 1, #level.edges do
        local _, n = reach(level, {}, e)
        if n < #level.rooms then bridges[#bridges + 1] = e end
    end
    if #bridges < spec.locks then return nil end
    for _ = 1, spec.locks do
        local i = pick(#bridges)
        level.edges[bridges[i]].lock = -1   -- locked, by a key not chosen yet
        bridges[i] = bridges[#bridges]
        bridges[#bridges] = nil
    end

    local opened, before = {}, {}
    for k = 1, spec.locks do
        local here = reach(level, opened)
        local fresh, any = {}, {}
        for r = 2, #level.rooms do
            if here[r] and not level.rooms[r].key then
                any[#any + 1] = r
                if not before[r] then fresh[#fresh + 1] = r end
            end
        end
        if #any == 0 then return nil end
        if #fresh > 0 then any = fresh end   -- the newest rooms, so each lock leads to the next key
        level.rooms[any[pick(#any)]].key = k
        local frontier = {}
        for e = 1, #level.edges do
            local edge = level.edges[e]
            if edge.lock == -1 and (here[edge.a] or here[edge.b]) then frontier[#frontier + 1] = edge end
        end
        frontier[pick(#frontier)].lock = k
        opened[k] = true
        before = here
    end

    -- books: first behind the last locks, then anywhere but the reading room
    local n = 0
    for k = spec.locks, 1, -1 do
        opened[k] = nil
        local here = reach(level, opened)
        opened[k] = true
        local behind = {}
        for r = 2, #level.rooms do
            if not here[r] and not level.rooms[r].book then behind[#behind + 1] = r end
        end
        if n < spec.books and #behind > 0 then
            n = n + 1
            level.rooms[behind[pick(#behind)]].book = n
        end
    end
    while n < spec.books do
        local free = {}
        for r = 2, #level.rooms do
            if not level.rooms[r].book then free[#free + 1] = r end
        end
        if #free == 0 then return nil end
        n = n + 1
        level.rooms[free[pick(#free)]].book = n
    end
    return level
end

-- Can the floor be finished: every book fetched and brought back to room 1? Walks
-- outwards collecting keys until nothing new opens. Keys are never used up and doors
-- stay open, so the order things are fetched in cannot spoil a floor, and the way
-- back is the way out. `without` leaves one key out. Returns true, or false and why.
function Library.solve(level, without)
    local opened, seen, n = {}, nil, 0
    while true do
        local size
        seen, size = reach(level, opened)
        if size == n then break end
        n = size
        for r = 1, #level.rooms do
            local k = level.rooms[r].key
            if seen[r] and k and k ~= without then opened[k] = true end
        end
    end
    local found = 0
    for r = 1, #level.rooms do
        if level.rooms[r].book then
            if not seen[r] then return false, "book " .. level.rooms[r].book .. " is out of reach in room " .. r end
            found = found + 1
        end
    end
    if found ~= level.books then return false, found .. " books of " .. level.books end
    return true
end

-- The floor for `seed`: attempts from successive seeds until one can be finished and
-- needs every one of its keys. Returns the floor and the seed that made it, so a room
-- loaded later calls generate() once.
function Library.build(seed, blocks, spec)
    for try = 0, 199 do
        local s = seed + try * 7919
        local level = Library.generate(s, blocks, spec)
        if level and Library.solve(level) then
            local tight = true
            for k = 1, level.keys do
                if Library.solve(level, k) then tight = false end
            end
            if tight then return level, s, try end
        end
    end
    return nil
end

-- The keeper walks the floor all night, a room at a time, and holds every key. He
-- never comes into the reading room. Where he starts: the room furthest from it.
function Library.keeper(level)
    local far, queue, head = { [1] = true }, { 1 }, 1
    while queue[head] do
        local room = level.rooms[queue[head]]
        for d = 1, 4 do
            local edge = level.edges[room.links[d]]
            if edge then
                local to = edge.a == queue[head] and edge.b or edge.a
                if not far[to] then
                    far[to] = true
                    queue[#queue + 1] = to
                end
            end
        end
        head = head + 1
    end
    return queue[#queue]
end

-- whether the archivist, carrying `items` (Persist's number), can open the lock of an edge
local function opens(edge, items)
    if edge.lock == 0 then return true end
    local bit = 64
    for _ = 1, edge.lock do bit = 2 * bit end
    return items % (2 * bit) >= bit
end

-- The door he takes out of room r, having come in by `from` (0: he began here): any
-- but the one he came by, unless there is no other. nil when he can only stay. While there
-- is anywhere else to go he leaves alone the rooms where his own door would be the only one
-- the archivist can open: whoever is in there has no way out but through him.
-- `step` counts his moves, so his night follows from the seed and the keys carried.
function Library.round(level, seed, step, r, from, items)
    local ways, traps, back = {}, {}, nil
    for d = 1, 4 do
        local edge = level.edges[level.rooms[r].links[d]]
        if edge and edge.a ~= 1 and edge.b ~= 1 then
            local links, out = level.rooms[edge.a == r and edge.b or edge.a].links, false
            for side = 1, 4 do
                local other = level.edges[links[side]]
                if other and other ~= edge and opens(other, items) then out = true end
            end
            if not out then traps[#traps + 1] = d
            elseif d == from then back = d
            else ways[#ways + 1] = d end
        end
    end
    if #ways == 0 then
        if back then return back end
        ways = traps
    end
    if #ways == 0 then return nil end
    return ways[Library.random(seed + step * 31)(#ways)]
end

_G.Library = Library
return Library
