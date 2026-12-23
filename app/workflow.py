"""Pure workflow rules, kept independent of HTTP and persistence."""
TRANSITIONS = {"todo": {"coding"}, "coding": {"testing"}, "testing": {"coding", "done"}, "done": set()}

def can_transition(source: str, target: str) -> bool:
    return target in TRANSITIONS.get(source, set())

def ready_to_close(verdicts: list[str | None], code_documented: bool) -> bool:
    return bool(verdicts) and all(v == "PASS" for v in verdicts) and code_documented

def prioritized(tasks: list[dict]) -> list[dict]:
    """Stable priority queue view: highest priority (1) first, then FIFO by ID."""
    return sorted(tasks, key=lambda t: (t["priority"], t["id"]))
