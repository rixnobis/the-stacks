-- Holds Up on pad 1 from HOLD_FROM, screenshots every SHOT_EVERY frames into SHOT_OUT, quits at SHOT_TO.
local outdir = os.getenv('SHOT_OUT')
local from, to, every = tonumber(os.getenv('SHOT_FROM')), tonumber(os.getenv('SHOT_TO')), tonumber(os.getenv('SHOT_EVERY'))
local holdFrom = tonumber(os.getenv('HOLD_FROM'))
local frame = 0
function DrawImguiFrame()
  frame = frame + 1
  if frame == holdFrom then PCSX.SIO0.slots[1].pads[1].setOverride(4) end
  if frame >= from and (frame - from) % every == 0 then
    local ss = PCSX.GPU.takeScreenShot()
    local f = Support.File.open(outdir .. '/shot-' .. frame .. '.raw', 'TRUNCATE')
    f:writeMoveSlice(ss.data); f:close()
    print('SHOT ' .. frame .. ' ' .. ss.width .. ' ' .. ss.height)
  end
  if frame >= to then PCSX.quit(0) end
end
