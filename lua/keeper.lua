-- The keeper, in the room. The engine walks him along the floor; this decides where:
-- up and down between the door he leaves by and the one he came by, or after the archivist
-- while he can see them.
local REACH = 900               -- raw units squared: about 0.75 m
local HOLD = 36 * 4096          -- he stands 1.2 s before his first step: time to turn round and go
local chasing, wait = false, 0

local function near(a, b)
    local dx, dz = a.x._raw - b.x._raw, a.z._raw - b.z._raw
    return dx * dx + dz * dz < REACH
end

function onEnable(self)
    chasing, wait = false, HOLD
end

function onUpdate(self, dt)
    wait = wait - dt
    if wait > 0 then return end
    wait = 4096 * 4             -- looks about seven times a second
    local me = Actor.Find("Keeper")
    if Stacks.reading() then
        Agent.Stop(me)
        chasing = false
        return
    end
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
        Agent.MoveTo(me, Stacks.keeperGoal(chasing))
    end
    chasing = sees
end
