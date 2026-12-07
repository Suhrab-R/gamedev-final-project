"""One connected client, as seen by the server.

Everything goes through the server's one UDP socket, so a connection is
just the client's address, its reliable message channel (net/reliable.py)
and when the server last heard from it. No threads: the server's game
loop reads every packet and hands each one to the right connection.
"""

import time

from net import protocol
from net.reliable import ReliableChannel


class ClientConnection:
    def __init__(self, udp_socket, address):
        self.id = None  # the player id, given by the server when it adds the player
        self.address = address  # (ip, port) the client's packets come from; snapshots go back there
        # The token this client puts in its input and ping packets, so the
        # server knows whose keys they are.
        self.udp_token = None
        self.last_heard = time.perf_counter()
        self._socket = udp_socket
        self.channel = ReliableChannel(self.send_packet)

    def send(self, message):
        """Send a message (a dict) that must arrive (see net/reliable.py)."""
        self.channel.send(message)

    def send_packet(self, data):
        """Send one UDP packet to this client (best effort)."""
        try:
            self._socket.sendto(data, self.address)
        except OSError:
            pass  # if it's lost, a resend or the next frame's packet follows

    def heard_from(self):
        """Call whenever a packet arrives from this client."""
        self.last_heard = time.perf_counter()

    def timed_out(self):
        """True once the client has been silent for CONNECTION_TIMEOUT seconds."""
        return time.perf_counter() - self.last_heard > protocol.CONNECTION_TIMEOUT

    def say_bye(self):
        """Tell the client the host is leaving (a few times, in case one gets lost)."""
        for _ in range(protocol.BYE_REPEATS):
            self.send_packet(bytes([protocol.PACKET_BYE]))
