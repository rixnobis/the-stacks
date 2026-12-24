-- The keeper, in the room. The engine walks him along the floor; this decides where:
-- up and down between the door he leaves by and the one he came by, or after the archivist
-- while he can see them.
local REACH = 900               -- raw units squared: about 0.75 m
local HOLD = 36 * 4096          -- he stands 1.2 s before his first step: time to turn round and go
local chasing, wait = false, 0
local walking, going = false, false     -- on his way; and whether he has set out in this room at all

local function near(a, b)
    local dx, dz = a.x._raw - b.x._raw, a.z._raw - b.z._raw
    return dx * dx + dz * dz < REACH
end

function onEnable(self)
    chasing, wait, walking, going = false, HOLD, false, false
end

function onUpdate(self, dt)
    if Stacks.reading() then    -- the archivist has a page open
        if walking then Agent.Stop(Actor.Find("Keeper")) end
        chasing, walking = false, false
        return
    end
    wait = wait - dt
    if wait > 0 then return end
    wait = 4096 * 4             -- looks about seven times a second
    local me = Actor.Find("Keeper")
    if near(Entity.GetPosition(self), Player.GetPosition()) then
        Stacks.caught()
        return
    end
    local sees = Agent.CanSee(me, Actor.GetPlayer())
    if sees then
        if not chasing then
            Agent.SetTarget(me, Actor.GetPlayer())
            Stacks.seen()
        end
    elseif chasing or not Agent.IsMoving(me) then
        Agent.MoveTo(me, Stacks.keeperGoal(chasing or not walking and going))
        going = true
    end
    walking = true
    chasing = sees
end
