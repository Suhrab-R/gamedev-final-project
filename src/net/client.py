"""A client's connection to the host.

Everything goes over one non-blocking UDP socket (see net/protocol.py), and
nothing here ever waits: ClientSession calls update() once per frame, which
reads every packet that has arrived and sends whatever is due.

Joining: the client sends "hello" packets until the host's welcome message
arrives (or gives up after CONNECT_TIMEOUT). Messages that must arrive go
through a ReliableChannel (net/reliable.py). The connection counts as lost
if the host says bye, or goes silent for CONNECTION_TIMEOUT seconds.
"""

import socket
import time

from net import protocol
from net.reliable import ReliableChannel


class NetworkClient:
    def __init__(self, address, port):
        self.address = address
        self.port = port
        self.connected = False  # True once the first message from the host has arrived
        self._udp = protocol.make_udp_socket()
        self._target = None  # (host ip, port)
        self._channel = ReliableChannel(self._send_packet)
        self._messages = []  # messages (dicts) received since the last poll()
        self._packets = []  # snapshots and ping replies received since the last poll_udp()
        self._started = time.perf_counter()
        self._last_heard = self._started
        self._next_hello = 0.0
        self._gone = False  # the connection has ended (DISCONNECTED was reported)
        try:
            self._target = (socket.gethostbyname(address), port)
        except OSError:
            self._disconnect(f"Could not find a computer called {address}.")

    def update(self):
        """Call once per frame: read every packet waiting, say hello while
        joining, resend unacked messages and notice a lost connection."""
        if self._gone:
            return
        now = time.perf_counter()
        while True:
            try:
                data, sender = self._udp.recvfrom(protocol.MAX_PACKET_SIZE)
            except BlockingIOError:
                break  # nothing left to read
            except OSError:
                continue  # a bad packet; skip it
            if not data or sender[0] != self._target[0]:
                continue  # not from the host
            self._last_heard = now
            kind = data[0]
            if kind in (protocol.PACKET_MESSAGE, protocol.PACKET_ACK):
                messages = self._channel.receive(data)
                if messages:
                    self.connected = True
                self._messages += messages
            elif kind == protocol.PACKET_BYE:
                self._disconnect("The host left the game.")
                return
            else:
                self._packets.append(data)

        if not self.connected:
            if now - self._started > protocol.CONNECT_TIMEOUT:
                self._disconnect(f"Could not connect to a game hosted at {self.address}:{self.port}.")
                return
            if now >= self._next_hello:
                self._next_hello = now + protocol.HELLO_INTERVAL
                self._send_packet(bytes([protocol.PACKET_HELLO]))
        elif now - self._last_heard > protocol.CONNECTION_TIMEOUT:
            self._disconnect("Lost connection to the host.")
            return
        self._channel.resend_due()

    def _disconnect(self, reason):
        """Report the connection as gone (once)."""
        if self._gone:
            return
        self._gone = True
        self.connected = False
        self._messages.append({"type": protocol.DISCONNECTED, "reason": reason})

    def _send_packet(self, data):
        if self._target is None or self._gone:
            return
        try:
            self._udp.sendto(data, self._target)
        except OSError:
            pass  # UDP is best effort; a resend or the next frame's packet follows

    def send(self, message):
        """Send a message (a dict) that must arrive (see net/reliable.py)."""
        if not self._gone:
            self._channel.send(message)

    def poll(self):
        """Return every message received since the last call (plus DISCONNECTED if the connection ended)."""
        messages, self._messages = self._messages, []
        return messages

    def send_udp(self, data):
        """Send one every-frame packet (input, ping) to the host."""
        self._send_packet(data)

    def poll_udp(self):
        """Return every snapshot and ping reply received since the last call."""
        packets, self._packets = self._packets, []
        return packets

    def close(self):
        """Tell the host we're leaving (a few times, in case one gets lost) and close the socket."""
        if not self._gone:
            for _ in range(protocol.BYE_REPEATS):
                self._send_packet(bytes([protocol.PACKET_BYE]))
            self._gone = True
        self._udp.close()
