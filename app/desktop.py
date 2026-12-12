"""Private loopback server owned by the Tauri window."""
import asyncio
import socket
import sys
import threading

import uvicorn

from app import app


async def run():
    # Keep one origin for WebKit drafts across launches. Never attach to a
    # foreign process that happens to be listening on this port.
    with socket.socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("127.0.0.1", 17860))
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))

        def watch_parent():
            sys.stdin.buffer.read(1)
            server.should_exit = True

        threading.Thread(target=watch_parent, daemon=True).start()
        task = asyncio.create_task(server.serve(sockets=[sock]))
        while not server.started and not task.done():
            await asyncio.sleep(0.025)
        if server.started:
            print("studio-ready", flush=True)
        await task


if __name__ == "__main__":
    asyncio.run(run())
