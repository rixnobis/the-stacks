-- The archivist's body. psxsplash moves the player as a pair of eyes; the mesh has its origin
-- there too, and this carries it along and turns it the way the player faces. The fixed
-- cameras do the looking, so this never touches the camera.
-- His steps are heard too: one each STRIDE of ground, whatever the speed.
local STRIDE = 28               -- raw units, about 0.7 m
local x, z, ground = 0, 0, 0

function onUpdate(self, dt)
    local at = Player.GetPosition()
    Entity.SetPosition(self, at)
    local dx, dz = at.x._raw - x, at.z._raw - z
    if dx ~= 0 or dz ~= 0 then
        x, z = at.x._raw, at.z._raw
        if dx < 0 then dx = -dx end
        if dz < 0 then dz = -dz end
        ground = ground + (dx > dz and dx or dz)
        if ground >= STRIDE then
            if ground < 4 * STRIDE then Stacks.sound("step", 45) end
            ground = 0
        end
    end
    Entity.SetRotationY(self, Player.GetRotation().y)
end
