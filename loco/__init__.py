"""PiNE.LoCo experimental local peripheral utilities.

No emulator hooks, memory writes, or third-party GPL implementation are included.
"""
from .sanwa import Packet, SanwaStream, decode_packet, encode_packet
from .cards import CardStore
