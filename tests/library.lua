-- lua tests/library.lua [seeds] [floor.lua]     (after gen/stacks.py build/project)
--
-- Every floor the game can roll must be finishable. For each seed the floor is built
-- the way the console builds it, its shape is checked, and it is then PLAYED: a
-- search over (room, things carried) that opens a door only with its key in hand, and
-- shares no code with Library.solve, which the game relies on. The two must agree, on
-- good floors and on spoiled ones. Last, the red arms: a generator that hides keys
-- behind their own locks and a solver that ignores locks must both be caught.

local seeds = tonumber(arg and arg[1]) or 5000
dofile(arg and arg[2] or "build/project/scripts/floor.lua")

-- The console's numbers are 32-bit and its % is C's, which gives a negative for a negative,
-- where desktop Lua gives a positive. So every `a % b` of the library is loaded here as
-- `a % Console % b`, and Console stops the run on a value the two would disagree about.
Console = setmetatable({}, {
    __mod = function(l, r)
        if r == Console then
            if l < 0 then error("% of a negative number, " .. l .. ": the console answers differently", 2) end
            if l >= 2 ^ 31 then error(l .. " does not fit the console's 32 bits", 2) end
            Console.value = l
            return Console
        end
        return Console.value % r
    end,
})
local source = assert(io.open("lua/library.lua")):read("*a")
local checked, sites = source:gsub(" %% ", " %% Console %% ")
local Library = assert((loadstring or load)(checked, "@lua/library.lua"))()
print(sites .. " uses of % checked against the console's")
local blocks, SPEC = Blocks, nil      -- SPEC: the night being tested

-- plays a floor; the exact set of things that can be carried back to room 1
local function finishable(level)
    local all = 2 ^ level.books - 1
    local kbit = 2 ^ level.books
    local function has(mask, bit) return mask % (2 * bit) >= bit end
    local function take(mask, room)
        if room.book and not has(mask, 2 ^ (room.book - 1)) then mask = mask + 2 ^ (room.book - 1) end
        if room.key and not has(mask, kbit * 2 ^ (room.key - 1)) then mask = mask + kbit * 2 ^ (room.key - 1) end
        return mask
    end
    local start = { 1, take(0, level.rooms[1]) }
    local seen, stack = { ["1/" .. start[2]] = true }, { start }
    while #stack > 0 do
        local s = table.remove(stack)
        local r, mask = s[1], s[2]
        if r == 1 and mask % (all + 1) == all then return true end
        for _, edge in ipairs(level.edges) do
            local to = (edge.a == r and edge.b) or (edge.b == r and edge.a)
            if to and (edge.lock == 0 or has(mask, kbit * 2 ^ (edge.lock - 1))) then
                local m = take(mask, level.rooms[to])
                local id = to .. "/" .. m
                if not seen[id] then
                    seen[id] = true
                    stack[#stack + 1] = { to, m }
                end
            end
        end
    end
    return false
end

-- what a well-formed floor looks like; nil or what is wrong
local function shape(level)
    if #level.rooms ~= SPEC.rooms then return "has " .. #level.rooms .. " rooms" end
    if level.rooms[1].block ~= 1 then return "does not start in the reading room" end
    if level.rooms[1].key or level.rooms[1].book then return "has something lying in the reading room" end
    local cells, keys, books, locks = {}, {}, {}, {}
    local dx, dy = { 0, 1, 0, -1 }, { 1, 0, -1, 0 }
    for r, room in ipairs(level.rooms) do
        local c = room.x .. "," .. room.y
        if cells[c] then return "has two rooms at " .. c end
        cells[c] = r
        if r > 1 and room.block == 1 then return "has a second reading room" end
        if room.key then
            if keys[room.key] then return "has key " .. room.key .. " twice" end
            keys[room.key] = r
        end
        if room.book then
            if books[room.book] then return "has book " .. room.book .. " twice" end
            books[room.book] = r
        end
        for d, e in pairs(room.links) do
            local edge = level.edges[e]
            if not blocks[room.block].doors[d] then return "uses a door block " .. room.block .. " does not have" end
            if not ((edge.a == r and edge.da == d) or (edge.b == r and edge.db == d)) then return "has a stray link" end
        end
    end
    for e, edge in ipairs(level.edges) do
        local a, b = level.rooms[edge.a], level.rooms[edge.b]
        if a.links[edge.da] ~= e or b.links[edge.db] ~= e then return "has a door that leads nowhere" end
        if a.x + dx[edge.da] ~= b.x or a.y + dy[edge.da] ~= b.y then return "has a door that skips a cell" end
        if b.x + dx[edge.db] ~= a.x or b.y + dy[edge.db] ~= a.y then return "has a door that comes back elsewhere" end
        if edge.lock ~= 0 then
            if locks[edge.lock] then return "has lock " .. edge.lock .. " twice" end
            locks[edge.lock] = e
        end
    end
    for k = 1, SPEC.locks do
        if not keys[k] or not locks[k] then return "misses key or lock " .. k end
    end
    for b = 1, SPEC.books do
        if not books[b] then return "misses book " .. b end
    end
end

-- whether someone in room r with `keys` (a set) can leave it by a door other than edge e
local function wayout(level, r, e, keys)
    for _, o in pairs(level.rooms[r].links) do
        if o ~= e and (level.edges[o].lock == 0 or keys[level.edges[o].lock]) then return true end
    end
    return false
end

local function across(level, r, e)
    return level.edges[e].a == r and level.edges[e].b or level.edges[e].a
end

-- the keeper's night, the archivist finding a key every 40 moves: he keeps to the doors, out of the
-- reading room, does not stand still on a floor where there is anywhere to go, and does not walk into
-- a room with no other way out unless every room next to him is like that; nil or what he did
local function keeper(lib, level, seed)
    local r, from = lib.keeper(level), 0
    local seen, rooms = { [r] = true }, 1
    if r == 1 then return "starts in the reading room" end
    local keys, items = {}, 0
    for step = 1, 200 do
        local k = step % 40 == 0 and (seed + step / 40) % SPEC.locks + 1
        if k and not keys[k] then keys[k], items = true, items + 2 ^ (6 + k) end
        local d = lib.round(level, seed, step, r, from, items)
        if not d then
            for _, e in pairs(level.rooms[r].links) do
                if level.edges[e].a ~= 1 and level.edges[e].b ~= 1 then return "stands still in room " .. r end
            end
            return nil, rooms
        end
        local edge = level.edges[level.rooms[r].links[d]]
        if not edge then return "walks through a wall of room " .. r end
        local on = false
        for _, e in pairs(level.rooms[r].links) do
            local to = across(level, r, e)
            on = on or (to ~= 1 and wayout(level, to, e, keys))
        end
        local e = level.rooms[r].links[d]
        r = across(level, r, e)
        if on and r ~= 1 and not wayout(level, r, e, keys) then
            local n = 0
            for _ in pairs(level.rooms[r].links) do n = n + 1 end
            return "walks into room " .. r .. (n == 1 and ", which has one door" or ", whose other doors are locked")
        end
        from = lib.opposite(d)
        if r == 1 then return "comes into the reading room" end
        if not seen[r] then seen[r], rooms = true, rooms + 1 end
    end
    return nil, rooms
end

-- moves one key or book of a floor to another room, or takes a key away: often still
-- fine, sometimes not. `n` picks which.
local function spoil(level, n)
    local pick = Library.random(n)
    local what = pick(2) == 1 and "key" or "book"
    local id = pick(what == "key" and SPEC.locks or SPEC.books)
    for _, room in ipairs(level.rooms) do
        if room[what] == id then room[what] = nil end
    end
    if what == "key" and pick(5) == 1 then return end
    for _ = 1, 50 do
        local room = level.rooms[pick(#level.rooms)]
        if not room[what] then
            room[what] = id
            return
        end
    end
end

-- the whole suite over one library; returns its findings
local function suite(lib, count)
    local found, stats = {}, { tries = 0, worst = 0, bad = 0, good = 0, loops = 0, walked = 0 }
    local function finding(seed, text) found[#found + 1] = "seed " .. seed .. ": " .. text end
    for i = 1, count do
        local seed = (i * 7907) % 1000000
        local level, final, tries = lib.build(seed, blocks, SPEC)
        if not level then
            finding(seed, "no floor in 200 tries")
        else
            stats.tries = stats.tries + tries
            if tries > stats.worst then stats.worst = tries end
            if #level.edges >= #level.rooms then stats.loops = stats.loops + 1 end
            local wrong = shape(level)
            if wrong then finding(seed, "the floor " .. wrong) end
            local did, walked = keeper(lib, level, final)
            if did then finding(seed, "the keeper " .. did) else stats.walked = stats.walked + walked end
            if not finishable(level) then finding(seed, "the floor cannot be finished") end
            local again = lib.generate(final, blocks, SPEC)
            for r, room in ipairs(level.rooms) do
                local b = again.rooms[r]
                if b.block ~= room.block or b.key ~= room.key or b.book ~= room.book then
                    finding(seed, "room " .. r .. " differs when the floor is made again")
                end
            end
            for n = 1, 4 do   -- spoil the second copy, a little more each time
                spoil(again, seed + n)
                local said, truth = lib.solve(again), finishable(again)
                if truth then stats.good = stats.good + 1 else stats.bad = stats.bad + 1 end
                if said ~= truth then finding(seed, "a spoiled floor: solver says " .. tostring(said) .. ", play says " .. tostring(truth)) end
            end
        end
    end
    return found, stats
end

local failed = false
for n, night in ipairs(Nights) do
    SPEC = night
    local found, stats = suite(Library, seeds)
    print(string.format("night %d, %d rooms, %d locks, %d books", n, SPEC.rooms, SPEC.locks, SPEC.books))
    print(string.format("  %d floors: %d findings; re-rolls %.3f a floor, at most %d; %d with a loop", seeds, #found,
        stats.tries / seeds, stats.worst, stats.loops))
    print(string.format("  the keeper walks %.1f of the rooms in 200 moves", stats.walked / seeds))
    print(string.format("  %d spoiled floors: %d unfinishable, %d still fine, solver and play agree on all: %s",
        stats.bad + stats.good, stats.bad, stats.good, tostring(#found == 0)))
    for i = 1, math.min(#found, 10) do print("    " .. found[i]) end
    if #found > 0 or stats.bad == 0 or stats.good == 0 then failed = true end
end

local function red(name, change, want)
    local lib = {}
    for k, v in pairs(Library) do lib[k] = v end
    change(lib)
    local hits, n, example = suite(lib, 300), 0, nil
    for _, f in ipairs(hits) do
        if f:find(want, 1, true) then n, example = n + 1, example or f end
    end
    print(string.format("red arm, %s: caught %d times%s", name, n, example and (", first " .. example) or ""))
    if n == 0 then failed = true end
end

red("keys hidden behind their own locks", function(lib)
    -- a generator that puts key 1 in a room only its own lock leads to, unchecked
    local function hide(seed)
        local level = Library.generate(seed, blocks, SPEC)
        if not level then return nil end
        local side
        for _, edge in ipairs(level.edges) do
            if edge.lock == 1 then side = edge end
        end
        for _, room in ipairs(level.rooms) do
            if room.key == 1 then room.key = nil end
        end
        -- the end of the locked door further from the start: rooms are numbered as they grow
        level.rooms[math.max(side.a, side.b)].key = 1
        return level
    end
    lib.generate = hide
    lib.build = function(seed)
        for try = 0, 199 do
            local level = hide(seed + try * 7919)
            if level then return level, seed + try * 7919, try end
        end
    end
end, "cannot be finished")

red("a solver that ignores locks", function(lib)
    lib.solve = function(level)
        local n = 0
        for _, room in ipairs(level.rooms) do
            if room.book then n = n + 1 end
        end
        return n == level.books
    end
end, "solver says true, play says false")

red("a keeper who goes anywhere", function(lib)
    lib.round = function(level, _, step, r)
        local ways = {}
        for d = 1, 4 do
            if level.rooms[r].links[d] then ways[#ways + 1] = d end
        end
        return ways[step % #ways + 1]
    end
end, "comes into the reading room")

red("a keeper who minds no dead end", function(lib)
    lib.round = function(level, seed, step, r, from)
        local ways, back = {}, nil
        for d = 1, 4 do
            local edge = level.edges[level.rooms[r].links[d]]
            if edge and edge.a ~= 1 and edge.b ~= 1 then
                if d == from then back = d else ways[#ways + 1] = d end
            end
        end
        if #ways == 0 then return back end
        return ways[Library.random(seed + step * 31)(#ways)]
    end
end, "which has one door")

red("a keeper who forgets the locks", function(lib)
    local all = 0
    for k = 1, SPEC.locks do all = all + 2 ^ (6 + k) end
    lib.round = function(level, seed, step, r, from)
        return Library.round(level, seed, step, r, from, all)
    end
end, "whose other doors are locked")

print(failed and "FAILED" or "OK")
os.exit(failed and 1 or 0)
