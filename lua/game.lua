-- The Stacks' scene script, the same in every scene.
--
-- One scene is one block (a kind of room). A run is a seed: the floor is made again
-- from it each time a room loads, and what the player has done so far travels in
-- Persist, as numbers:
--   night   which of the Nights (floor.lua) it is, from 1; `reached` the last one that may be played
--   seed    the seed that makes the floor (Library.build's second result)
--   room    the room the player is in, `door` the side they came in by (0: the start)
--   items   what has been picked up: bit b-1 for book b, bit 6+k for key k
--   shelved books put back on the reading room's shelf
--   turned  locks opened, bit k-1 for key k
--   candle  what is left of the candle, in the engine's dt (122880 a second); at 0 the night ends
--   kroom, kdoor, kstep, kleft   the keeper: his room, the side he came in by, how many
--           moves he has made, and the dt until he makes the next
--   stubs   candle stubs picked up, bit r-1 for the stub in room r

local COMPASS = { "north", "east", "south", "west" }
local PAN = { 64, 112, 64, 16 }    -- where a sound through that door sits, 0 left to 127 right
local KEYS = { "iron", "brass", "silver" }
local SAVE = "NIGHT"        -- the memory card save: { reached = n }
local FADE = 6             -- frames, each way, through a door
local SECOND = 30 * 4096   -- onUpdate's dt counts 4096 for a thirtieth of a second
local SAY = 3 * SECOND     -- how long a message stays
local STUB = 60 * SECOND
local SNUFF = 60 * SECOND  -- what being caught costs
local CLOSE = 10000         -- raw units squared: 2.4 m

local NIGHTS = { "first", "second", "third", "last" }

local level, room, block
local night                -- its row of Nights
local reading              -- the frame a book was opened at; nothing moves until it is closed
local leaving, frame, saying = nil, 0, 0       -- saying: what is left of the message's time
local kroom, kdoor, kstep, kleft = 0, 0, 0, 0
local kgoal, kturn = nil, false  -- the door the keeper will leave by; whether he is walking to it
local saving               -- the frame to write the card at: it takes seconds, the ending goes up first
local candle, shown = 0, nil     -- Persist's candle while in a room, and the seconds on the HUD

local function has(mask, bit)
    return mask % (2 * bit) >= bit
end

local BITS = { 1 }
for i = 2, 24 do BITS[i] = 2 * BITS[i - 1] end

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
    saying = SAY
end

local function sound(name, volume, pan)
    local clip = Audio.Find(name)
    if clip then Audio.Play(clip, volume or 100, pan or 64) end
end

local function hud()
    local items = get("items")
    text("hud", "books", "Books " .. count(items, level.books) .. "/" .. level.books)
    local held = ""      -- "Keys: iron  brass"
    for k = 1, level.keys do
        if has(items, BITS[7 + k]) then held = held .. KEYS[k] .. "  " end
    end
    if held ~= "" then held = "Keys  " .. held end
    text("hud", "keys", held)
end

-- the candle, as minutes:seconds, from frames left
local function clock()
    local s = candle + SECOND - 1   -- rounded up: 0:00 is truly out
    s = (s - s % SECOND) / SECOND
    if s == shown then return end
    shown = s
    local low = s % 60
    text("hud", "candle", (s - low) / 60 .. (low < 10 and ":0" or ":") .. low)
end

-- is there a candle stub to find in room r tonight: a room with nothing else in it,
-- on alternate rooms by the seed, never the reading room
local function stubAt(r)
    local o = level.rooms[r]
    return r > 1 and not o.book and not o.key and (get("seed") + r) % 2 == 0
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

local keeperIn

local function leave(scene)
    freeze()
    if room then
        Persist.Set("candle", candle)
        Persist.Set("kroom", kroom)
        Persist.Set("kdoor", kdoor)
        Persist.Set("kstep", kstep)
        Persist.Set("kleft", kleft)
    end
    Screen.FadeOut(0, 0, 0, FADE)
    leaving = { scene = scene, at = frame + FADE }
end

-- the title's two lines about the night that Start begins
local function tonight(n)
    local t = Nights[n]
    Persist.Set("night", n)
    text("title", "night", "The " .. NIGHTS[n] .. " night")
    text("title", "size", t.rooms .. " rooms, " .. t.books .. " books, " .. t.candle / 60 .. " minutes")
end

local function begin()
    local spec = Nights[get("night")]
    local floor, seed, tries = Library.build(Timer.GetFrameCount() % 100000 * 7907 % 1000000, Blocks, spec)
    print("stacks: seed " .. seed .. " tries " .. tries)
    Persist.Set("seed", seed)
    Persist.Set("room", 1)
    Persist.Set("door", 0)
    Persist.Set("items", 0)
    Persist.Set("shelved", 0)
    Persist.Set("turned", 0)
    Persist.Set("candle", spec.candle * SECOND)
    Persist.Set("stubs", 0)
    Persist.Set("kroom", Library.keeper(floor))
    Persist.Set("kdoor", 0)
    Persist.Set("kstep", 0)
    Persist.Set("kleft", spec.round * SECOND)
    leave(Blocks[1].scene)
end

function onSceneCreationEnd()
    if Music then Music.Play("NIGHT") end
    if Scene.GetIndex() == 0 then
        freeze()
        if get("night") == 0 then
            local saved = MemCard.Load(0, SAVE)
            local n = saved and saved.reached or 1
            if n < 1 or n > #Nights then n = 1 end
            Persist.Set("night", n)
            Persist.Set("reached", n)
        end
        tonight(get("night"))
        show("title", true)
        return
    end
    controls()
    night = Nights[get("night")]
    level = Library.generate(get("seed"), Blocks, night)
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
    if stubAt(get("room")) and not has(get("stubs"), BITS[get("room")]) then
        Entity.SetActive(Entity.Find("Stub"), true)
    end
    local at = block.arrive[get("door")]
    Player.SetPosition(at.x, at.y, at.z)
    Player.SetRotation({ x = 0, y = FixedPoint.new(at.quarter) / 2, z = 0 })
    Background.Show(at.cam)
    candle = get("candle")
    kroom, kdoor, kstep, kleft = get("kroom"), get("kdoor"), get("kstep"), get("kleft")
    hud()
    clock()
    show("hud", true)
    Screen.FadeOut(0, 0, 0, 0)
    Screen.FadeIn(FADE)
    if get("caught") == 1 then
        Persist.Set("caught", 0)
        say("He pinched your candle: a minute.")
    end
    if kroom == get("room") then keeperIn() end
end

-- where a door is, as the keeper's feet see it
local function spot(d)
    local at = block.arrive[d]
    return { x = FixedPoint.newFromRaw(at.x), y = FixedPoint.new(0), z = FixedPoint.newFromRaw(at.z) }
end

-- The keeper is in this room: he stands at the door he came by and starts across. With the
-- archivist close to that door, he has already reached the one he will leave by, or failing
-- that the far side of the room.
function keeperIn()
    local body = Entity.Find("Keeper")
    kturn = false
    kgoal = Library.round(level, get("seed"), kstep + 1, kroom, kdoor, get("items"))
    local me, d, most = Player.GetPosition(), 0, -1
    for _, side in ipairs({ kdoor, kgoal or 0, 1, 2, 3, 4 }) do
        local at = block.arrive[side]
        if at and most <= CLOSE then
            local dx, dz = me.x._raw - at.x, me.z._raw - at.z
            if dx * dx + dz * dz > most then d, most = side, dx * dx + dz * dz end
        end
    end
    Entity.SetPosition(body, spot(d))
    Entity.SetActive(body, true)
    sound("keeper", 120)
    say("The keeper is here.")
end

local function keeperOut()
    Agent.Stop(Actor.Find("Keeper"))
    Entity.SetActive(Entity.Find("Keeper"), false)
end

-- his next move, on to the room behind the door he was making for
local function keeperMoves()
    local here = get("room")
    if kroom == here then keeperOut() end
    kstep, kleft = kstep + 1, night.round * SECOND
    local d = Library.round(level, get("seed"), kstep, kroom, kdoor, get("items"))
    if not d then return end
    local edge = level.edges[level.rooms[kroom].links[d]]
    kroom = edge.a == kroom and edge.b or edge.a
    kdoor = Library.opposite(d)
    if kroom == here then
        keeperIn()
        return
    end
    for side = 1, 4 do      -- next door: his steps are heard
        local e = level.edges[room.links[side]]
        if e and (e.a == kroom or e.b == kroom) then
            sound("keeper", 90, PAN[side])
            say("Footsteps, to the " .. COMPASS[side] .. ".")
        end
    end
end

local Stacks = { sound = sound }

-- He sees the archivist, or has reached them. Called by the keeper's own script.
function Stacks.caught()
    if leaving or not room then return end
    sound("snuff")
    candle = candle - SNUFF
    if candle < SECOND then candle = SECOND end
    keeperMoves()
    Persist.Set("room", 1)
    Persist.Set("door", 0)
    Persist.Set("caught", 1)
    leave(Blocks[1].scene)
end

-- Where he walks next: to the door he will leave by, back to where he came in, and round
-- again until his time in the room is up. `again`: he lost sight of the archivist on the way.
function Stacks.keeperGoal(again)
    if not again then kturn = not kturn end
    if kturn then return spot(kgoal or 0) end
    return spot(kdoor ~= kgoal and kdoor or 0)
end

function Stacks.seen()
    say("He has seen you.")
end

-- walking into the door on side d
function Stacks.door(d)
    if leaving or not room then return end
    local e = room.links[d]
    if not e then
        sound("step", 80)
        say("The " .. COMPASS[d] .. " door is walled up tonight.")
        return
    end
    local edge = level.edges[e]
    if edge.lock > 0 and not has(get("turned"), BITS[edge.lock]) then
        if not has(get("items"), BITS[7 + edge.lock]) then
            sound("locked")
            say("Locked. It wants the " .. KEYS[edge.lock] .. " key.")
            return
        end
        mark("turned", BITS[edge.lock])
        sound("key", 80)
    end
    local to = edge.a
    if to == get("room") then to = edge.b end
    sound("door")
    Persist.Set("room", to)
    Persist.Set("door", Library.opposite(d))
    leave(Blocks[level.rooms[to].block].scene)
end

-- a page of a book, over the room; the candle and the keeper wait
local function open(page)
    freeze()
    reading = frame
    text("book", "title", page[1])
    for i = 1, 3 do text("book", "line" .. i, page[i + 1] or "") end
    show("message", false)
    saying = 0
    show("book", true)
end

function Stacks.reading()
    return reading ~= nil
end

function Stacks.take(self, kind, k)
    if leaving or not room then return end
    Entity.SetActive(self, false)
    if kind == "book" then
        mark("items", BITS[room.book])
        sound("book")
        open(Books[get("night")][room.book])
    elseif kind == "stub" then
        mark("stubs", BITS[get("room")])
        candle = candle + STUB
        sound("book", 60)
        clock()
        say("A candle stub: one more minute.")
        return
    else
        mark("items", BITS[7 + k])
        sound("key")
        say("The " .. KEYS[k] .. " key.")
    end
    hud()
end

-- the run is over; `line` and `more` are the ending card
local function endrun(line, more)
    freeze()
    for _, name in ipairs({ "Shelf", "Book", "Key 1", "Key 2", "Key 3", "Stub" }) do
        local thing = Entity.Find(name)
        if thing then Interact.SetEnabled(thing, false) end
    end
    if kroom == get("room") then keeperOut() end
    room = nil
    show("hud", false)
    show("message", false)
    text("ending", "line", line)
    text("ending", "more", more)
    show("ending", true)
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
        local n = get("night")
        if n == #Nights then
            endrun("Every book is home.", "He has put his lantern down. Go.")
        else
            endrun("Every book is home.", "The bell rings, and the doors move.")
            if get("reached") <= n then Persist.Set("reached", n + 1) end
            text("ending", "again", "Saving...")
            saving = frame + 3
            Persist.Set("night", n + 1)
        end
        sound("bell", 110)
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
function Stacks.tick(dt)
    frame = frame + 1
    if leaving then
        if frame >= leaving.at then
            Scene.Load(leaving.scene)
            leaving.at = frame + 1000
        end
        return
    end
    if reading then
        if frame > reading + 12 and Input.IsPressed(1, Input.CROSS) then
            reading = nil
            show("book", false)
            say("A chained book. " .. count(get("items"), level.books) .. " of " .. level.books .. ".")
            controls()
        end
        return
    end
    if saying > 0 then
        saying = saying - dt
        if saying <= 0 then show("message", false) end
    end
    if room then       -- a run is on: the candle burns, not counting door loads
        kleft = kleft - dt
        if kleft <= 0 then keeperMoves() end
        candle = candle - dt
        if candle < 0 then candle = 0 end
        clock()
        if candle == 0 then
            endrun("The candle is out: " .. count(get("shelved"), level.books) .. " of " .. level.books .. " shelved.",
                "The bell will ring all the same.")
            sound("snuff", 110)
            print("stacks: candle out")
        end
    end
    if saving and frame >= saving then
        saving = nil
        -- the card may hold more than this session knows: it was put in later, or did not read at the title
        local card = MemCard.Load(0, SAVE)
        local done = card and card.reached and card.reached >= get("reached")
            or MemCard.Save(0, SAVE, { reached = get("reached") })
        text("ending", "again", done and "Saved. Press Start" or "Not saved. Press Start")
        return
    end
    if not room and not saving then   -- the title, or the ending (Start only: Cross has just shelved the last book)
        if Scene.GetIndex() ~= 0 then
            if Input.IsPressed(1, Input.START) then leave(0) end
        elseif Input.IsPressed(1, Input.START) or Input.IsPressed(1, Input.CROSS) then
            begin()
        else        -- left and right pick a night already reached; with L2 and R2 held, any
            local n, last = get("night"), get("reached")
            if Input.IsHeld(1, Input.L2) and Input.IsHeld(1, Input.R2) then last = #Nights end
            if Input.IsPressed(1, Input.LEFT) and n > 1 then tonight(n - 1) end
            if Input.IsPressed(1, Input.RIGHT) and n < last then tonight(n + 1) end
        end
    end
end

_G.Stacks = Stacks
