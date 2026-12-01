"""DA09-proven *wire shapes*, independent of its replacement IOP IRX.

Contract for the existing PINE/EE resident bridge, not the DA09 HostFS
transport. Cross-checked against original two-console GT3 USA v1.10 DA09
RPC codec and native SIF proxy. No game files are needed.

Live reference: >6900 native PFIS calls per console during multiplayer
racing, but no completed results screen. Shapes alone cannot qualify the
EE-memory transport timing.
"""
from engines.ee_rpc_relay import STATUS, RESET, MESSAGE

PFIM_CONTROL_BYTES = 8
PFIS_FRAME_BYTES = 124
PFIS_REPLY_BYTES = 992
PFWE_CALLBACK_BYTES = {STATUS: 76, RESET: 0, MESSAGE: 12}
PFWE_FIFO_LIMIT = 64


def request_shape_valid(lane, selector, send_bytes, reply_bytes):
    """Match DA09's original EE PFIM/PFIS SIF service request shapes."""
    if any(type(x) is not int for x in (lane, selector, send_bytes, reply_bytes)):
        return False
    if not 0 <= selector <= 0xffffffff:
        return False
    if lane == 0:
        return send_bytes == (PFIM_CONTROL_BYTES if selector >> 30 == 0 else 0) and reply_bytes == 0
    if lane == 1:
        return send_bytes == PFIS_FRAME_BYTES and reply_bytes == PFIS_REPLY_BYTES
    return False


def callback_shape_valid(selector, payload):
    """DA09 delivered only STATUS, RESET and MESSAGE to original PFWE."""
    return (type(selector) is int and type(payload) is bytes
            and selector in PFWE_CALLBACK_BYTES
            and len(payload) == PFWE_CALLBACK_BYTES[selector])
