"""PiNE.LAN: reserved interface for the deferred LAN transport."""
from dataclasses import dataclass

@dataclass(frozen=True)
class LanSettings:
    role: str = 'host'
    bind: str = '127.0.0.1'
    peer: str = ''
    port: int = 7777
    auto_connect: bool = False

    def validate(self):
        if self.role not in ('host', 'join'):
            raise ValueError('PiNE.LAN role must be host or join')
        if not self.bind or any(c.isspace() for c in self.bind):
            raise ValueError('PiNE.LAN bind must be a single address')
        if not 1 <= self.port <= 65535:
            raise ValueError('PiNE.LAN port must be 1..65535')
        if self.role == 'join' and (not self.peer or any(c.isspace() for c in self.peer)):
            raise ValueError('PiNE.LAN join requires a peer address')

AVAILABLE = False

def require_transport():
    raise NotImplementedError('PiNE.LAN is planned, not implemented; no network or emulator connection opened.')
