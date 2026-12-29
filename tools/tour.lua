-- lua5.2 tools/tour.lua <build>/project/scripts <seed> [night] [card]: prints a ticker.lua that plays the floor of <seed>
-- with no pad and no emulator, for a console on the farm. It starts the run, takes what each room has, goes
-- through the doors in an order worked out here, shelves the books, and prints for every room its frame time
-- and where the music is. The archivist stands where the door put him, and the keeper cannot catch him.
-- card: `save` lets the ending write the memory card in slot 1. `read` and `delete` stay on the title and print
-- what the card holds, `delete` after removing the save. Without it nothing is written.
-- Test builds only: write it over scripts/ticker.lua and export again (tools/tour.sh).
local dir, seed, NIGHT, CARD = arg[1], tonumber(arg[2]), tonumber(arg[3] or 3), arg[4] or "none"
_G.Library = dofile(dir .. "/library.lua") or _G.Library
dofile(dir .. "/floor.lua")
local level
level, seed = Library.build(seed, Blocks, Nights[NIGHT])

local steps, room, keys, left = {}, 1, {}, level.books
local taken, seen = {}, {}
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
                seen[#seen + 1] = Blocks[level.rooms[room].block].name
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

print("-- rooms walked through: " .. table.concat(seen, ", "))
print("local STEPS = { " .. table.concat(steps, ", ") .. " }")
print("local SEED, KEEPER, NIGHT = " .. seed .. ", " .. Library.keeper(level) .. ", " .. NIGHT)
print("local CARD = \"" .. CARD .. "\"")
print([[
local n, sum, order, row = 0, 0, nil, nil
local pressed = Input.IsPressed
if not MemCard.tour then      -- this file runs twice in a scene
    local save = MemCard.Save
    MemCard.tour = true
    MemCard.Save = function(...)
        if CARD ~= "save" then return false end      -- a farm console's card is not ours to fill
        local ok, err = save(...)
        print("tour: save " .. tostring(ok) .. " " .. tostring(err))
        return ok, err
    end
end
local function card(when)
    print("tour: card " .. when .. ", present " .. tostring(MemCard.IsPresent(0)))
    local free, why = MemCard.FreeBlocks(0)
    print("tour: free " .. tostring(free) .. " " .. tostring(why))
    local files, err = MemCard.List(0)
    if type(files) ~= "table" then print("tour: list " .. tostring(files) .. " " .. tostring(err)) return end
    for i = 1, #files do print("tour: file " .. tostring(files[i])) end
    local saved, bad = MemCard.Load(0, "NIGHT")
    print("tour: load " .. tostring(saved and saved.reached) .. " " .. tostring(bad))
end
Input.IsPressed = function(pad, button)
    if Scene.GetIndex() == 0 then return n == 90 and CARD ~= "read" and CARD ~= "delete" and button == Input.START end
    if Stacks.reading() then return button == Input.CROSS and n % 20 == 15 end      -- closes the page
    return pressed(pad, button)
end

function onUpdate(self, dt)
    n = n + 1
    Stacks.tick(dt)
    Stacks.caught = function() end
    if Scene.GetIndex() == 0 then
        if n == 60 then print("tour: title, music " .. tostring(Music and Music.IsPlaying())) end
        if n == 61 and CARD ~= "none" then card("at the title") end
        if n == 70 and CARD == "delete" then
            local ok, err = MemCard.Delete(0, "NIGHT")
            print("tour: delete " .. tostring(ok) .. " " .. tostring(err))
            card("after the delete")
        end
        if n == 80 and CARD ~= "none" then print("tour: title stands") end
        if n == 90 and CARD ~= "read" and CARD ~= "delete" then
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
