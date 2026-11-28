"""Platform-neutral transport fixture for tests using synthetic PINE clients."""
from platforms.transport import Target


class SyntheticHubBackend:
    observation_only = False

    @staticmethod
    def resolve_endpoint(slot):
        return Target(slot, ('tcp', int(slot)))

    @staticmethod
    def process_identity(pid):
        return None
