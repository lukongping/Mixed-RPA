import asyncio
from datetime import datetime,timezone
class EventBus:
    def __init__(self):self.queues=set()
    def subscribe(self):q=asyncio.Queue(maxsize=500);self.queues.add(q);return q
    def unsubscribe(self,q):self.queues.discard(q)
    async def publish(self,event,data):
        msg={'event':event,'time':datetime.now(timezone.utc).isoformat(),'data':data}
        for q in list(self.queues):
            try:q.put_nowait(msg)
            except asyncio.QueueFull:self.queues.discard(q)
