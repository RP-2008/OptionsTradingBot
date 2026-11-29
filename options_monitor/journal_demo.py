"""Offline demonstration of a restart between an alert and its cancellation."""

from tempfile import TemporaryDirectory
from pathlib import Path

from .fixture import events
from .journal import Journal


def main() -> None:
    tape = events()
    with TemporaryDirectory() as directory:
        path = Path(directory) / "replay.sqlite3"
        with Journal(path) as journal:
            for event in tape[:-1]:
                journal.append(event)
            print("Before restart:", [(a["version"], a["status"])
                                      for a in journal.pending_outbox()])
        with Journal(path) as journal:
            journal.append(tape[-1])
            print("After cancellation:", [(a["version"], a["status"])
                                          for a in journal.pending_outbox()])


if __name__ == "__main__":
    main()
