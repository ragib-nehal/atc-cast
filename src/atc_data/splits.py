"""Assign clips to splits by recording group."""

import hashlib
import json


def assign_splits(records: list[dict], families: list[str], seed: str, demo_sessions: set[str]) -> None:
    # Connected components keep duplicate audio and shared script families together,
    # including when they link two otherwise separate recording sessions.
    parents = list(range(len(records)))

    def find(i: int) -> int:
        while parents[i] != i:
            parents[i] = parents[parents[i]]
            i = parents[i]
        return i

    seen: dict[tuple, int] = {}
    for i, record in enumerate(records):
        keys = [("session", record["source_id"], record["session_id"]), ("audio", record["sha256"])]
        if families[i]:
            keys.append(("script", families[i]))
        for key in keys:
            if key in seen:
                parents[find(i)] = find(seen[key])
            seen[key] = i
    groups: dict[int, list[dict]] = {}
    for i, record in enumerate(records):
        groups.setdefault(find(i), []).append(record)
    available = {f"{r['source_id']}:{r['session_id']}" for r in records}
    if not demo_sessions <= available:
        raise ValueError("Requested demo session is absent from the catalog")
    for members in groups.values():
        identity = json.dumps(sorted({(r["source_id"], r["session_id"]) for r in members}))
        group = hashlib.sha256(identity.encode()).hexdigest()
        draw = int(hashlib.sha256(f"{seed}:{group}".encode()).hexdigest(), 16) / 2**256
        split = "development" if draw < 0.5 else "validation" if draw < 2/3 else "test"
        if any(f"{r['source_id']}:{r['session_id']}" in demo_sessions for r in members):
            split = "demo"
        for record in members:
            record.update(group_id=group, split=split)
