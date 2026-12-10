import socket
import threading
from collections.abc import Iterator

import pytest
from sqlalchemy import make_url

from reading_list.settings import database_url

BUFFER_SIZE_BYTES = 65536


class StallingProxy:
    """A TCP forwarder to PostgreSQL that can stop forwarding while keeping every socket open, like docker pause."""

    def __init__(self, upstream_url: str) -> None:
        upstream = make_url(upstream_url)
        if upstream.host is None or upstream.port is None:
            raise ValueError("the upstream URL needs a host and a port")
        self._upstream_address: tuple[str, int] = (upstream.host, upstream.port)
        self._listener: socket.socket = socket.create_server(("127.0.0.1", 0))
        port: int = self._listener.getsockname()[1]
        self.url: str = upstream.set(host="127.0.0.1", port=port).render_as_string(hide_password=False)
        self._flowing: threading.Event = threading.Event()
        self._flowing.set()
        self._resume: threading.Timer | None = None
        self._sockets: list[socket.socket] = []
        self._sockets_lock: threading.Lock = threading.Lock()
        threading.Thread(target=self._accept_forever, daemon=True).start()

    def stall(self, seconds: float) -> None:
        self._flowing.clear()
        self._resume = threading.Timer(seconds, self._flowing.set)
        self._resume.daemon = True
        self._resume.start()

    def close(self) -> None:
        if self._resume is not None:
            self._resume.cancel()
        self._flowing.set()
        self._listener.close()
        with self._sockets_lock:
            for open_socket in self._sockets:
                open_socket.close()

    def _accept_forever(self) -> None:
        while True:
            try:
                client, _ = self._listener.accept()
            except OSError:
                return
            try:
                upstream = socket.create_connection(self._upstream_address)
            except OSError:
                client.close()
                continue
            with self._sockets_lock:
                self._sockets.extend([client, upstream])
            threading.Thread(target=self._forward, args=(client, upstream), daemon=True).start()
            threading.Thread(target=self._forward, args=(upstream, client), daemon=True).start()

    def _forward(self, source: socket.socket, destination: socket.socket) -> None:
        try:
            while data := source.recv(BUFFER_SIZE_BYTES):
                self._flowing.wait()
                destination.sendall(data)
        except OSError:
            pass
        finally:
            source.close()
            destination.close()


@pytest.fixture
def stalling_proxy() -> Iterator[StallingProxy]:
    proxy = StallingProxy(database_url())
    yield proxy
    proxy.close()
