"""Read-only race activity and return diagnostics, not result qualification."""
from dataclasses import dataclass


@dataclass(frozen=True)
class RaceDiagnostic:
    state: str
    return_samples: int = 0
    completed: bool = False

    @property
    def membership_locked(self):
        return True


class RaceLifecycle:
    def __init__(self):
        self.invalidate()

    def invalidate(self):
        self.generation = None
        self.return_key = None
        self.samples = 0

    def observe(self, observation):
        transport, menu = observation.transport, observation.menu
        if transport.phase == 'unknown' or menu.phase == 'unknown':
            self.invalidate()
            return RaceDiagnostic('unknown')
        if self.generation != transport.generation:
            self.invalidate()
            self.generation = transport.generation
        if transport.phase == 'frame-exchange':
            self.return_key, self.samples = None, 0
            return RaceDiagnostic('frame-exchange')
        if not transport.frame_history:
            self.return_key, self.samples = None, 0
            return RaceDiagnostic('pre-frame')
        if (menu.phase in ('arcade-candidate', 'role-settings', 'course-selection')
                and len(menu.peers) >= 2 and len(set(menu.peers)) == 1):
            key = (transport.generation, menu.phase)
            self.samples = self.samples+1 if self.return_key == key else 1
            self.return_key = key
            return RaceDiagnostic('menu-return-unverified' if self.samples >= 2
                                  else 'menu-return-candidate', self.samples)
        self.return_key, self.samples = None, 0
        return RaceDiagnostic('frame-history-unresolved')
