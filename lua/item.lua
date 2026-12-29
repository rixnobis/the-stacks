-- Something to pick up: it turns where it lies until it is taken.
-- What it is comes from its name: "Book", "Key 1" to "Key 3", "Stub".
local turn = FixedPoint.new(0)

function onUpdate(self, dt)
    turn._raw = (turn._raw + dt * 77 / 4096) % 8192     -- in place: a new number a frame is work for the collector
    Entity.SetRotationY(self, turn)
end

function onInteract(self)
    if self == Entity.Find("Book") then
        Stacks.take(self, "book")
    elseif self == Entity.Find("Stub") then
        Stacks.take(self, "stub")
    else
        for k = 1, 3 do
            if self == Entity.Find("Key " .. k) then Stacks.take(self, "key", k) end
        end
    end
end
