"""Demo: many readers XOR one writer, slices, and lifetimes."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from rust_borrow_rules.core import BorrowChecker, MutableBorrowConflict


def main() -> None:
    c = BorrowChecker()
    c.declare("s", "hello world")
    word = c.make_slice("s", 0, 5, "word")
    print("slice view:", word.view())
    c.borrow_shared("s", "reader2")
    print("two readers active:", c.active_borrows("s"))
    try:
        c.borrow_mut("s", "writer")
    except MutableBorrowConflict as exc:
        print("writer correctly blocked:", exc)
    word.release(); c.release("reader2")
    c.borrow_mut("s", "writer")
    c.mutate("s", "writer", "hello rust")
    print("after NLL release + mutate:", c.read("s", "writer"))


if __name__ == "__main__":
    main()
