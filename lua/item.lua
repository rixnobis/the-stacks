-- Something to pick up: it turns where it lies until it is taken.
-- What it is comes from its name: "Book", "Key 1", "Key 2", "Stub".
local turn = FixedPoint.new(0)

function onUpdate(self, dt)
    turn._raw = (turn._raw + 64) % 8192     -- in place: a new number a frame is work for the collector
    Entity.SetRotationY(self, turn)
end

function onInteract(self)
    if self == Entity.Find("Book") then
        Stacks.take(self, "book")
    elseif self == Entity.Find("Stub") then
        Stacks.take(self, "stub")
    elseif self == Entity.Find("Key 1") then
        Stacks.take(self, "key", 1)
    else
        Stacks.take(self, "key", 2)
    end
end
