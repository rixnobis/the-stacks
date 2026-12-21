-- The archivist's body, and its face and candle hand. psxsplash moves the player as a pair of eyes; this
-- stands the body under them every frame and turns it the way the player faces.
-- The fixed cameras do the looking, so this never touches the camera.
--
-- Positions are GTE units: one metre is 1/100 at the scene's GTE scaling of
-- 100, and Y points down while the game runs.

local EYES = FixedPoint.new(18) / 1000   -- player height, 1.8 m: eyes to feet

function onUpdate(self, dt)
    local eyes = Player.GetPosition()
    local turn = Player.GetRotation()
    Entity.SetPosition(self, Vec3.new(eyes.x, eyes.y + EYES, eyes.z))
    Entity.SetRotationY(self, turn.y)
end
