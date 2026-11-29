"""Offline cross-root budget demonstration; no market data is requested."""

from decimal import Decimal

from .market import Candidate, MarketAllocator


def main() -> None:
    allocator = MarketAllocator("synthetic-session", global_limit=2, per_root_limit=1)
    candidates = (
        Candidate("ALPHA/synthetic-session/0", "ALPHA", "synthetic-session", 1,
                  1, "active", 2, Decimal("0.04")),
        Candidate("BETA/synthetic-session/0", "BETA", "synthetic-session", 1,
                  1, "active", 3, Decimal("0.03")),
        Candidate("GAMMA/synthetic-session/0", "GAMMA", "synthetic-session", 1,
                  1, "active", 2, Decimal("0.04")),
    )
    for decision in allocator.allocate_close(candidates):
        print(decision.episode_key, decision.disposition, decision.reason or "")


if __name__ == "__main__":
    main()
