"""Eval gate: assert the key borrow behaviours, print PASS."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from rust_borrow_rules.core import (
    BorrowChecker, LifetimeError, MutableBorrowConflict,
    SharedBorrowConflict, SliceError,
)


def expect(error, fn):
    try:
        fn()
    except error:
        return
    raise AssertionError(f"{error.__name__} was not raised")


def main() -> None:
    c = BorrowChecker()
    c.declare("s", "hello world")
    c.borrow_shared("s", "r1"); c.borrow_shared("s", "r2")
    expect(MutableBorrowConflict, lambda: c.borrow_mut("s", "w"))
    c.release("r1"); c.release("r2")
    c.borrow_mut("s", "w")
    expect(SharedBorrowConflict, lambda: c.borrow_shared("s", "r3"))
    expect(MutableBorrowConflict, lambda: c.borrow_mut("s", "w2"))
    c.release("w")
    sl = c.make_slice("s", 6, 11, "word")
    assert sl.view() == "world"
    expect(SliceError, lambda: c.make_slice("s", 0, 99, "bad"))
    sl.release()
    c.enter_scope(); c.declare("inner", "temp"); c.borrow_shared("inner", "r")
    expect(LifetimeError, c.exit_scope)
    print("PASS borrow-rules eval gate")


if __name__ == "__main__":
    main()
