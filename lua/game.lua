-- The Stacks' scene script, the same in every scene.
--
-- One scene is one block (a kind of room). A run is a seed: the floor is made again
-- from it each time a room loads, and what the player has done so far travels in
-- Persist, as numbers:
--   seed    the seed that makes the floor (Library.build's second result)
--   room    the room the player is in, `door` the side they came in by (0: the start)
--   items   what has been picked up: bit b-1 for book b, bit 6+k for key k
--   shelved books put back on the reading room's shelf
--   turned  locks opened, bit k-1 for key k

local COMPASS = { "north", "east", "south", "west" }
local KEYS = { "iron", "brass" }
local FADE = 6          -- frames, each way, through a door
local SAY = 100         -- frames a message stays

local level, room, block
local leaving, frame, sayUntil = nil, 0, 0

local function has(mask, bit)
    return mask % (2 * bit) >= bit
end

local BITS = { 1, 2, 4, 8, 16, 32, 64, 128, 256, 512, 1024 }

local function get(key)
    return Persist.Get(key) or 0
end

local function mark(key, bit)
    if not has(get(key), bit) then Persist.Set(key, get(key) + bit) end
end

local function count(mask, n)
    local c = 0
    for i = 1, n do
        if has(mask, BITS[i]) then c = c + 1 end
    end
    return c
end

local function text(canvas, element, value)
    UI.SetText(UI.FindElement(UI.FindCanvas(canvas), element), value)
end

local function show(canvas, on)
    UI.SetCanvasVisible(canvas, on)
end

local function say(value)
    text("message", "line", value)
    show("message", true)
    sayUntil = frame + SAY
end

local function hud()
    local items = get("items")
    text("hud", "books", "Books " .. count(items, level.books) .. "/" .. level.books)
    local held = ""
    for k = 1, level.keys do
        if has(items, BITS[7 + k]) then held = held .. KEYS[k] .. " key  " end
    end
    text("hud", "keys", held)
end

local function freeze()
    for a = 0, 10 do Player.SetAction(a, nil) end
end

-- the pad drives the archivist the way the genre always did: turn, walk, hold to run
local function controls()
    Player.SetAction(PlayerAction.Forward, { Input.UP, Input.LSUP })
    Player.SetAction(PlayerAction.Back, { Input.DOWN, Input.LSDOWN })
    Player.SetAction(PlayerAction.TurnLeft, { Input.LEFT, Input.LSLEFT })
    Player.SetAction(PlayerAction.TurnRight, { Input.RIGHT, Input.LSRIGHT })
    Player.SetAction(PlayerAction.StrafeLeft, { Input.L1 })
    Player.SetAction(PlayerAction.StrafeRight, { Input.R1 })
    Player.SetAction(PlayerAction.LookUp, nil)
    Player.SetAction(PlayerAction.LookDown, nil)
    Player.SetAction(PlayerAction.Jump, nil)
    Player.SetAction(PlayerAction.Sprint, { Input.SQUARE })
    Player.SetAction(PlayerAction.Interact, { Input.CROSS })
end

local function leave(scene)
    freeze()
    Screen.FadeOut(0, 0, 0, FADE)
    leaving = { scene = scene, at = frame + FADE }
end

local function begin()
    local _, seed, tries = Library.build(Timer.GetFrameCount() % 100000 * 7907 % 1000000, Blocks, FloorSpec)
    print("stacks: seed " .. seed .. " tries " .. tries)
    Persist.Set("seed", seed)
    Persist.Set("room", 1)
    Persist.Set("door", 0)
    Persist.Set("items", 0)
    Persist.Set("shelved", 0)
    Persist.Set("turned", 0)
    leave(Blocks[1].scene)
end

function onSceneCreationEnd()
    if Scene.GetIndex() == 0 then
        freeze()
        show("title", true)
        return
    end
    controls()
    level = Library.generate(get("seed"), Blocks, FloorSpec)
    room = level.rooms[get("room")]
    block = Blocks[room.block]
    print("stacks: room " .. get("room") .. " " .. block.name)
    for d = 1, 4 do
        if block.doors[d] then
            local e = room.links[d]
            if not e then
                Entity.SetActive(Entity.Find("Bricks " .. d), true)
            else
                local lock = level.edges[e].lock
                if lock > 0 and not has(get("turned"), BITS[lock]) then
                    Entity.SetActive(Entity.Find("Lock " .. d .. " " .. lock), true)
                end
            end
        end
    end
    local items = get("items")
    if room.book and not has(items, BITS[room.book]) then Entity.SetActive(Entity.Find("Book"), true) end
    if room.key and not has(items, BITS[7 + room.key]) then Entity.SetActive(Entity.Find("Key " .. room.key), true) end
    if room.block == 1 then
        for b = 1, count(get("shelved"), level.books) do Entity.SetActive(Entity.Find("Shelved " .. b), true) end
    end
    local at = block.arrive[get("door")]
    Player.SetPosition(at.x, at.y, at.z)
    Player.SetRotation({ x = 0, y = FixedPoint.new(at.quarter) / 2, z = 0 })
    Background.Show(at.cam)
    hud()
    show("hud", true)
    Screen.FadeOut(0, 0, 0, 0)
    Screen.FadeIn(FADE)
end

local Stacks = {}

-- walking into the door on side d
function Stacks.door(d)
    if leaving or not room then return end
    local e = room.links[d]
    if not e then
        say("The " .. COMPASS[d] .. " door is walled up tonight.")
        return
    end
    local edge = level.edges[e]
    if edge.lock > 0 and not has(get("turned"), BITS[edge.lock]) then
        if not has(get("items"), BITS[7 + edge.lock]) then
            say("Locked. It wants the " .. KEYS[edge.lock] .. " key.")
            return
        end
        mark("turned", BITS[edge.lock])
    end
    local to = edge.a
    if to == get("room") then to = edge.b end
    Persist.Set("room", to)
    Persist.Set("door", Library.opposite(d))
    leave(Blocks[level.rooms[to].block].scene)
end

function Stacks.take(self, kind, k)
    if leaving then return end
    Entity.SetActive(self, false)
    if kind == "book" then
        mark("items", BITS[room.book])
        say("A chained book. " .. count(get("items"), level.books) .. " of " .. level.books .. ".")
    else
        mark("items", BITS[7 + k])
        say("The " .. KEYS[k] .. " key.")
    end
    hud()
end

function Stacks.shelve()
    if leaving then return end
    local fresh = 0
    for b = 1, level.books do
        if has(get("items"), BITS[b]) and not has(get("shelved"), BITS[b]) then
            mark("shelved", BITS[b])
            fresh = fresh + 1
        end
    end
    local n = count(get("shelved"), level.books)
    for b = 1, n do Entity.SetActive(Entity.Find("Shelved " .. b), true) end
    if n == level.books then
        freeze()
        room = nil
        show("hud", false)
        show("message", false)
        show("ending", true)
        print("stacks: finished")
    elseif fresh > 0 then
        say((level.books - n) .. " more to find.")
    else
        say("The shelf waits for " .. (level.books - n) .. " books.")
    end
end

function Stacks.camera(name)
    if not leaving and Background.Current() ~= name then Background.Show(name) end
end

-- once a frame, from the Ticker object
function Stacks.tick()
    frame = frame + 1
    if leaving then
        if frame >= leaving.at then
            Scene.Load(leaving.scene)
            leaving.at = frame + 1000
        end
        return
    end
    if sayUntil > 0 and frame >= sayUntil then
        show("message", false)
        sayUntil = 0
    end
    if not room then   -- the title, or the ending (Start only: Cross has just shelved the last book)
        if Scene.GetIndex() ~= 0 then
            if Input.IsPressed(1, Input.START) then leave(0) end
        elseif Input.IsPressed(1, Input.START) or Input.IsPressed(1, Input.CROSS) then
            begin()
        end
    end
end

_G.Stacks = Stacks
