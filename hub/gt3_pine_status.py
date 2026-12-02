"""Read-only PINE EE GT3 session summary for the existing managed hub.

This never probes/writes guest memory or changes session admission.
Counters indicate host observations, not proof of completed gameplay.
"""


def summarize_native_relay(status):
    if not isinstance(status, dict):
        return {'state': 'not-attached', 'peers': []}
    traffic = status.get('traffic')
    if not isinstance(traffic, dict):
        return {'state': status.get('stage', 'unavailable'), 'peers': []}
    ready = status.get('native_workers_ready', [])
    rows = []
    for i, row in enumerate(traffic.get('peers', [])):
        if not isinstance(row, dict):
            continue
        pfis = row.get('pfis_requests', 0)
        completed = row.get('pfis_completions_published', 0)
        rows.append({
            'console': i + 1,
            'native_worker_ready': bool(ready[i]) if i < len(ready) else False,
            'pfim_requests': row.get('pfim_requests', 0),
            'pfis_requests': pfis,
            'pfis_completions': completed,
            'pfis_inflight': max(0, pfis - completed),
            'pfis_failures': row.get('pfis_failure_replies', 0),
            'pfis_future_replies': row.get('pfis_future_replies', 0),
            'pfwe_pending': row.get('pfwe_pending'),
            'pfwe_inflight': row.get('pfwe_inflight'),
            'pfwe_ack_age_ms': row.get('pfwe_ack_age_ms'),
            'pfwe_acknowledged': row.get('callbacks_acknowledged'),
        })
    return {
        'state': status.get('stage', 'unknown'),
        'topology_generation': traffic.get('topology_generation'),
        'peers': rows,
    }
