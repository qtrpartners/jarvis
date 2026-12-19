"""Staging-only WebSocket heartbeat transport fixture; never emits market data."""

import asyncio

from websockets.asyncio.server import serve
from websockets.exceptions import ConnectionClosed


async def heartbeat(socket):
    try:
        while True:
            await socket.send('{"type":"heartbeat"}')
            await asyncio.sleep(1)
    except ConnectionClosed:
        pass


async def main():
    async with serve(heartbeat, "0.0.0.0", 8765):
        await asyncio.Future()


if __name__ == "__main__":
    asyncio.run(main())
