import asyncio,subprocess
from pupil_labs.realtime_api import Device,Network
async def go():
 async with Network() as n:
  for _ in range(5):
   d=await n.wait_for_new_device(timeout_seconds=2)
   if not d:continue
   async with Device.from_discovered_device(d) as dev:
    s=await dev.get_status()
    v=s.direct_eyes_sensor()
    if v and v.connected and v.url.startswith('rtsp://'):
     print(v.url,flush=True)
     return
asyncio.run(go())
