import asyncio
from collections import defaultdict
from typing import Awaitable, Callable, Dict, List


class InMemoryBroker:
    def __init__(self):
        self._subscribers: Dict[str, List[Callable[[dict], Awaitable[None]]]] = defaultdict(list)
        self._history: List[dict] = []

    def subscribe(self, topic: str, handler: Callable[[dict], Awaitable[None]]):
        self._subscribers[topic].append(handler)

    async def publish(self, topic: str, event: dict):
        self._history.append({"topic": topic, "event": event})
        for handler in self._subscribers.get(topic, []):
            asyncio.create_task(handler(event))

    def history(self):
        return self._history


broker = InMemoryBroker()