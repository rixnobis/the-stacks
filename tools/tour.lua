-- lua5.2 tools/tour.lua <build>/project/scripts <seed> [night]: prints a ticker.lua that plays the floor of <seed>
-- with no pad and no emulator, for a console on the farm. It starts the run, takes what each room has, goes
-- through the doors in an order worked out here, shelves the books, and prints for every room its frame time
-- and where the music is. The archivist stands where the door put him, and the keeper cannot catch him.
-- Test builds only: write it over scripts/ticker.lua and export again (tools/tour.sh).
local dir, seed, NIGHT = arg[1], tonumber(arg[2]), tonumber(arg[3] or 3)
_G.Library = dofile(dir .. "/library.lua") or _G.Library
dofile(dir .. "/floor.lua")
local level
level, seed = Library.build(seed, Blocks, Nights[NIGHT])

local steps, room, keys, left = {}, 1, {}, level.books
local taken = {}
local function add(s) steps[#steps + 1] = s end
local function take()
    local o = level.rooms[room]
    if taken[room] then return end
    taken[room] = true
    if o.book then add('"b"') left = left - 1 end
    if o.key then add('"k' .. o.key .. '"') keys[o.key] = true end
end
-- walks to the nearest room `want` accepts, through doors that open
local function go(want)
    local from, queue, head = { [room] = 0 }, { room }, 1
    while queue[head] do
        local r = queue[head]
        if want(r) then
            local path = {}
            while from[r] ~= 0 do
                table.insert(path, 1, from[r][2])
                r = from[r][1]
            end
            for _, d in ipairs(path) do
                add(tostring(d))
                local e = level.edges[level.rooms[room].links[d]]
                room = e.a == room and e.b or e.a
                take()
            end
            return true
        end
        for d = 1, 4 do
            local e = level.edges[level.rooms[r].links[d]]
            if e and (e.lock == 0 or keys[e.lock]) then
                local to = e.a == r and e.b or e.a
                if not from[to] then
                    from[to] = { r, d }
                    queue[#queue + 1] = to
                end
            end
        end
        head = head + 1
    end
end
take()
while left > 0 do
    assert(go(function(r) return not taken[r] and (level.rooms[r].book or level.rooms[r].key) end), "stuck")
end
go(function(r) return r == 1 end)
add('"s"')

print("local STEPS = { " .. table.concat(steps, ", ") .. " }")
print("local SEED, KEEPER, NIGHT = " .. seed .. ", " .. Library.keeper(level) .. ", " .. NIGHT)
print([[
local n, sum, order, row = 0, 0, nil, nil
local pressed = Input.IsPressed
MemCard.Save = function() return false end      -- no save on a farm console's card
Input.IsPressed = function(pad, button)
    if Scene.GetIndex() == 0 then return n == 90 and button == Input.START end
    if Stacks.reading() then return button == Input.CROSS and n % 20 == 15 end      -- closes the page
    return pressed(pad, button)
end

function onUpdate(self, dt)
    n = n + 1
    Stacks.tick(dt)
    Stacks.caught = function() end
    if Scene.GetIndex() == 0 then
        if n == 60 then print("tour: title, music " .. tostring(Music and Music.IsPlaying())) end
        if n == 90 then
            Persist.Set("night", NIGHT)
            Persist.Set("candle", 3000 * 122880)
            Persist.Set("seed", SEED)
            Persist.Set("kroom", KEEPER)
            Persist.Set("tour", 1)
        end
        return
    end
    if n == 30 then
        sum = 0
        if Music then order, row = Music.Position() end
    elseif n > 30 and n <= 90 then
        sum = sum + dt
    end
    if n == 90 then
        local line = "tour: room " .. Persist.Get("room") .. " scene " .. Scene.GetIndex() .. " dt " .. sum
        if order then
            local o, r = Music.Position()
            line = line .. " music " .. order .. ":" .. row .. " to " .. tostring(o) .. ":" .. tostring(r)
        end
        print(line)
    end
    if n >= 100 and n % 20 == 0 then
        local at = Persist.Get("tour")
        local step = STEPS[at]
        if not step then return end
        Persist.Set("tour", at + 1)
        if step == "b" then
            Stacks.take(Entity.Find("Book"), "book")
        elseif step == "s" then
            Stacks.shelve()
            print("tour: done after " .. at .. " steps")
        elseif type(step) == "number" then
            Stacks.door(step)
        else
            local k = step == "k1" and 1 or step == "k2" and 2 or 3
            Stacks.take(Entity.Find("Key " .. k), "key", k)
        end
    end
end]])
