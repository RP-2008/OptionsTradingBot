"""Immutable, point-in-time root universe for one synthetic session.

The manifest identifies which roots are eligible for a decision. It does not
establish that market messages for those roots were actually observed; interval
coverage must be supplied independently by the replay intake.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class UniverseManifest:
    session_id: str
    roots: tuple[str, ...]
    published_at_ns: int
    effective_at_ns: int
    source: str
    version: str

    def __post_init__(self) -> None:
        if not self.session_id or not self.session_id.strip():
            raise ValueError("session ID is required")
        if not self.source or not self.source.strip() or not self.version or not self.version.strip():
            raise ValueError("universe source and version are required")
        if (not isinstance(self.published_at_ns, int) or isinstance(self.published_at_ns, bool)
                or not isinstance(self.effective_at_ns, int)
                or isinstance(self.effective_at_ns, bool)
                or self.published_at_ns < 0 or self.effective_at_ns < 0):
            raise ValueError("manifest timestamps must be nonnegative integer nanoseconds")
        if not isinstance(self.roots, tuple) or not self.roots:
            raise ValueError("roots must be a nonempty immutable tuple")
        if any(not isinstance(root, str) or not root or root != root.strip()
               for root in self.roots):
            raise ValueError("root symbols must be nonempty strings without outer spaces")
        if len(set(self.roots)) != len(self.roots):
            raise ValueError("duplicate root in universe")

    def require_as_of(self, session_id: str, decision_time_ns: int) -> tuple[str, ...]:
        """Return eligible roots only if this manifest was knowable at decision time."""
        if session_id != self.session_id:
            raise ValueError("universe session does not match decision session")
        if not isinstance(decision_time_ns, int) or isinstance(decision_time_ns, bool):
            raise ValueError("decision time must be integer nanoseconds")
        if decision_time_ns < self.published_at_ns:
            raise ValueError("universe was not published by decision time")
        if decision_time_ns < self.effective_at_ns:
            raise ValueError("universe was not effective by decision time")
        return tuple(sorted(self.roots))
