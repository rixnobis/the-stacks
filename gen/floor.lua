-- The Stacks' block set and floor spec, shared by the generator, the game and the
-- tests. A block is one kind of room: which of the four compass sides it has a door
-- on (1 north, 2 east, 3 south, 4 west) and how many of it the generator may use.
-- `scene` (filled in by the generator at build time) is the scene index that block
-- is exported as. `count` only steers variety; it is not a hard cap.
_G.Blocks = {
    { name = "reading",     doors = { true,  true,  false, true  }, count = 1 },
    { name = "aisle",       doors = { true,  false, true,  false }, count = 3 },
    { name = "cross",       doors = { true,  true,  true,  true  }, count = 2 },
    { name = "scriptorium", doors = { false, true,  true,  false }, count = 2 },
    { name = "chapel",      doors = { true,  false, true,  true  }, count = 2 },
    { name = "alcove",      doors = { false, false, true,  false }, count = 2 },
}
_G.FloorSpec = { rooms = 8, locks = 2, books = 3 }
return Blocks
