-- The archivist's body. psxsplash moves the player as a pair of eyes; the mesh has its origin
-- there too, and this carries it along and turns it the way the player faces. The fixed
-- cameras do the looking, so this never touches the camera.
function onUpdate(self, dt)
    Entity.SetPosition(self, Player.GetPosition())
    Entity.SetRotationY(self, Player.GetRotation().y)
end
