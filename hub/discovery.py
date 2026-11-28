"""Compatibility facade for configured local PINE slots."""
from platforms import get_backend
from platforms.transport import DIR_PREFIX, Target, normalize_endpoint


def resolve_endpoint(slot):
    return get_backend().resolve_endpoint(slot)
