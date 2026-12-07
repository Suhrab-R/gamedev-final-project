"""Reliable, in-order messages over UDP (used by both the host and the clients).

UDP can lose, repeat or reorder packets, which is fine for the updates
sent every frame (a lost one is replaced a frame later) but not for the
few messages that must arrive, like the level or who is on which team.
A ReliableChannel makes those arrive anyway:

- Every message gets the next number (1, 2, 3, ...). A message too big for
  one packet (a level can be several KB) is split into pieces.
- The receiver puts the pieces back together and hands messages to the
  game strictly in number order, holding back any that arrive early.
- The receiver answers every message packet with an "ack": "I have every
  message up to number N". The sender keeps resending (every
  RESEND_INTERVAL) any message not acked yet.

Messages are dicts, sent as JSON. There's one channel per connection on
each side: the host has one per client, a client has one to the host.
"""

import json
import struct
import time

from net.protocol import PACKET_ACK, PACKET_MESSAGE

PIECE_SIZE = 1000  # bytes of message per packet (well under the usual 1500-byte network limit)
RESEND_INTERVAL = 0.2  # seconds before an unacked message is sent again

# packet type, message number, which piece this is (from 0), how many pieces; then the piece's bytes
MESSAGE_HEADER = struct.Struct("<BIHH")
# packet type, the highest message number such that it and every one before it has arrived
ACK_PACKET = struct.Struct("<BI")


class ReliableChannel:
    def __init__(self, send_packet):
        """send_packet(data): sends one UDP packet to the other side."""
        self._send_packet = send_packet
        # Sending.
        self._next_number = 1
        self._unacked = {}  # message number -> [its packets, when they were last sent]
        # Receiving.
        self._next_expected = 1  # the number of the next message to hand to the game
        self._pieces = {}  # message number -> {piece index: bytes}, while pieces are still missing
        self._ready = {}  # message number -> message, complete but waiting for an earlier one

    def send(self, message):
        """Send a message (a dict). It's resent until the other side acks it."""
        data = json.dumps(message, separators=(",", ":")).encode("utf-8")
        pieces = [data[start:start + PIECE_SIZE] for start in range(0, len(data), PIECE_SIZE)]
        number = self._next_number
        self._next_number += 1
        packets = [MESSAGE_HEADER.pack(PACKET_MESSAGE, number, index, len(pieces)) + piece
                   for index, piece in enumerate(pieces)]
        self._unacked[number] = [packets, time.perf_counter()]
        for packet in packets:
            self._send_packet(packet)

    def resend_due(self):
        """Call every frame: resends every message that has waited RESEND_INTERVAL for its ack."""
        now = time.perf_counter()
        for entry in self._unacked.values():
            packets, last_sent = entry
            if now - last_sent >= RESEND_INTERVAL:
                for packet in packets:
                    self._send_packet(packet)
                entry[1] = now

    def receive(self, data):
        """Handle a message or ack packet from the other side. Returns the
        messages that are now complete, in order (often none)."""
        if data[0] == PACKET_ACK:
            try:
                _, acked_up_to = ACK_PACKET.unpack(data)
            except struct.error:
                return []
            for number in [number for number in self._unacked if number <= acked_up_to]:
                del self._unacked[number]
            return []

        try:
            _, number, index, count = MESSAGE_HEADER.unpack_from(data)
        except struct.error:
            return []
        # Ignore pieces of messages already handed over (a resend whose ack got lost).
        if number >= self._next_expected and number not in self._ready and index < count:
            pieces = self._pieces.setdefault(number, {})
            pieces[index] = data[MESSAGE_HEADER.size:]
            if len(pieces) == count:  # every piece is here: rebuild the message
                del self._pieces[number]
                try:
                    self._ready[number] = json.loads(b"".join(pieces[i] for i in range(count)))
                except (ValueError, UnicodeDecodeError):
                    self._ready[number] = None  # broken: skip it, but keep the order going

        delivered = []
        while self._next_expected in self._ready:
            message = self._ready.pop(self._next_expected)
            if isinstance(message, dict):
                delivered.append(message)
            self._next_expected += 1
        # Ack every message packet, even repeats, so a lost ack gets replaced.
        self._send_packet(ACK_PACKET.pack(PACKET_ACK, self._next_expected - 1))
        return delivered
