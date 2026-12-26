import pytest

from rust_borrow_rules.core import (
    BorrowChecker, BorrowError, LifetimeError, MutableBorrowConflict,
    SharedBorrowConflict, SliceError, UnknownValueError,
)


def checker():
    c = BorrowChecker()
    c.declare("s", "hello world")
    return c


def test_many_shared_readers_allowed():
    c = checker()
    for r in ("r1", "r2", "r3"):
        assert c.borrow_shared("s", r) == "hello world"
    assert c.active_borrows("s")["shared"] == ["r1", "r2", "r3"]


def test_single_mut_writer_allowed():
    c = checker(); c.borrow_mut("s", "w")
    c.mutate("s", "w", "hello rust")
    assert c.read("s", "w") == "hello rust"


def test_second_mut_writer_rejected():
    c = checker(); c.borrow_mut("s", "w1")
    with pytest.raises(MutableBorrowConflict):
        c.borrow_mut("s", "w2")


def test_mut_while_shared_active_rejected():
    c = checker(); c.borrow_shared("s", "r1")
    with pytest.raises(MutableBorrowConflict):
        c.borrow_mut("s", "w")


def test_shared_while_mut_active_rejected():
    c = checker(); c.borrow_mut("s", "w")
    with pytest.raises(SharedBorrowConflict):
        c.borrow_shared("s", "r1")


def test_release_shared_then_mut_allowed_nll():
    c = checker(); c.borrow_shared("s", "r1"); c.release("r1")
    c.borrow_mut("s", "w")
    assert c.active_borrows("s")["mut"] == "w"


def test_release_mut_then_many_readers_allowed():
    c = checker(); c.borrow_mut("s", "w"); c.release("w")
    c.borrow_shared("s", "r1"); c.borrow_shared("s", "r2")
    assert len(c.active_borrows("s")["shared"]) == 2


def test_mutate_without_mut_borrow_rejected():
    c = checker(); c.borrow_shared("s", "r1")
    with pytest.raises(MutableBorrowConflict):
        c.mutate("s", "r1", "changed")


def test_read_without_borrow_rejected():
    c = checker()
    with pytest.raises(BorrowError):
        c.read("s", "stranger")


def test_release_unknown_borrower_rejected():
    with pytest.raises(BorrowError):
        checker().release("nobody")


def test_slice_view_returns_substring():
    c = checker(); sl = c.make_slice("s", 0, 5, "word")
    assert sl.view() == "hello" and len(sl) == 5 and not sl.is_empty()


def test_slice_blocks_mut_borrow():
    c = checker(); c.make_slice("s", 6, 11, "word")
    with pytest.raises(MutableBorrowConflict):
        c.borrow_mut("s", "w")


def test_slice_release_unblocks_mut():
    c = checker(); sl = c.make_slice("s", 0, 5, "word"); sl.release()
    c.borrow_mut("s", "w")
    assert c.active_borrows("s")["mut"] == "w"


def test_slice_out_of_bounds_rejected():
    c = checker()
    with pytest.raises(SliceError):
        c.make_slice("s", 0, 99, "word")


def test_slice_reversed_range_rejected():
    c = checker()
    with pytest.raises(SliceError):
        c.make_slice("s", 5, 2, "word")


def test_empty_slice_allowed():
    c = checker(); sl = c.make_slice("s", 5, 5, "empty")
    assert sl.is_empty() and sl.view() == ""


def test_exit_scope_with_active_borrow_is_lifetime_error():
    c = BorrowChecker(); c.enter_scope(); c.declare("inner", "temp")
    c.borrow_shared("inner", "r")
    with pytest.raises(LifetimeError):
        c.exit_scope()


def test_exit_scope_after_release_drops_value():
    c = BorrowChecker(); c.enter_scope(); c.declare("inner", "temp")
    c.borrow_shared("inner", "r"); c.release("r")
    assert c.exit_scope() == ["inner"]
    with pytest.raises(LifetimeError):
        c.borrow_shared("inner", "r2")


def test_reference_outliving_owner_rejected():
    c = BorrowChecker(); c.enter_scope(); c.declare("inner", "temp")
    with pytest.raises(LifetimeError):
        c.check_reference_lifetime("inner", reference_scope_depth=0)
    assert c.check_reference_lifetime("inner", reference_scope_depth=1)


def test_unknown_value_and_double_borrower():
    c = checker()
    with pytest.raises(UnknownValueError):
        c.borrow_shared("nope", "r")
    c.borrow_shared("s", "r")
    with pytest.raises(BorrowError):
        c.borrow_shared("s", "r")
