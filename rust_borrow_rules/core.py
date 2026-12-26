"""Offline Python simulation of Rust borrowing, slices, and lifetimes.

Teaching model only: not compiled Rust, and not the real borrow checker.
It enforces the one rule everything else follows from — at any moment you
may have many shared references (&T) XOR one mutable reference (&mut T),
never both — plus slice bounds and reference-must-not-outlive-owner checks.
"""
from __future__ import annotations

from dataclasses import dataclass, field


class BorrowError(Exception):
    """Base error for every borrowing rule violation in this simulation."""


class MutableBorrowConflict(BorrowError):
    """A &mut was requested (or used) while another borrow is active."""


class SharedBorrowConflict(BorrowError):
    """A shared & was requested while a &mut is active."""


class SliceError(BorrowError):
    """A slice range is out of bounds or otherwise invalid."""


class LifetimeError(BorrowError):
    """A reference would outlive the value it points at."""


class UnknownValueError(BorrowError):
    """The named value was never declared or already left scope."""


@dataclass
class _Value:
    name: str
    data: object
    scope_depth: int
    alive: bool = True
    shared_borrowers: set[str] = field(default_factory=set)
    mut_borrower: str | None = None


@dataclass
class Slice:
    """A view into part of an owned sequence, like Rust's &[T] or &str."""

    owner: str
    start: int
    end: int
    borrower: str
    checker: "BorrowChecker"
    released: bool = False

    def view(self) -> object:
        if self.released:
            raise BorrowError(f"slice held by {self.borrower!r} was already released")
        value = self.checker._require(self.owner)
        return value.data[self.start:self.end]

    def __len__(self) -> int:
        return self.end - self.start

    def is_empty(self) -> bool:
        return len(self) == 0

    def release(self) -> None:
        if not self.released:
            self.checker.release(self.borrower)
            self.released = True


@dataclass
class BorrowChecker:
    """Enforce many-readers-XOR-one-writer, slice validity, and lifetimes."""

    values: dict[str, _Value] = field(default_factory=dict)
    scope_depth: int = 0
    _borrow_owner: dict[str, str] = field(default_factory=dict)  # borrower -> value

    # -- declaration and scope -------------------------------------------
    def declare(self, name: str, data: object) -> None:
        if name in self.values and self.values[name].alive:
            raise BorrowError(f"{name!r} is already declared and alive")
        self.values[name] = _Value(name=name, data=data, scope_depth=self.scope_depth)

    def enter_scope(self) -> int:
        self.scope_depth += 1
        return self.scope_depth

    def exit_scope(self) -> list[str]:
        """Values declared in the inner scope die; borrows of them must be gone."""
        if self.scope_depth == 0:
            raise BorrowError("cannot exit the outermost scope")
        dying = [v for v in self.values.values() if v.alive and v.scope_depth == self.scope_depth]
        for value in dying:
            if value.shared_borrowers or value.mut_borrower:
                holders = sorted(value.shared_borrowers) + ([value.mut_borrower] if value.mut_borrower else [])
                raise LifetimeError(
                    f"{value.name!r} does not live long enough: still borrowed by {holders} "
                    "when its scope ends"
                )
        for value in dying:
            value.alive = False
        self.scope_depth -= 1
        return [v.name for v in dying]

    def _require(self, name: str) -> _Value:
        value = self.values.get(name)
        if value is None:
            raise UnknownValueError(f"{name!r} was never declared")
        if not value.alive:
            raise LifetimeError(f"{name!r} has left scope; references to it dangle")
        return value

    # -- borrowing ---------------------------------------------------------
    def borrow_shared(self, name: str, borrower: str) -> object:
        """Rust `let borrower = &name;` — unlimited readers, no writer."""
        value = self._require(name)
        if value.mut_borrower is not None:
            raise SharedBorrowConflict(
                f"cannot borrow {name!r} as shared because it is also borrowed as mutable "
                f"by {value.mut_borrower!r}"
            )
        if borrower in self._borrow_owner:
            raise BorrowError(f"{borrower!r} already holds a borrow; release it first")
        value.shared_borrowers.add(borrower)
        self._borrow_owner[borrower] = name
        return value.data

    def borrow_mut(self, name: str, borrower: str) -> object:
        """Rust `let borrower = &mut name;` — exactly one writer, no readers."""
        value = self._require(name)
        if value.mut_borrower is not None:
            raise MutableBorrowConflict(
                f"cannot borrow {name!r} as mutable more than once at a time "
                f"(already held by {value.mut_borrower!r})"
            )
        if value.shared_borrowers:
            raise MutableBorrowConflict(
                f"cannot borrow {name!r} as mutable because it is also borrowed as "
                f"immutable by {sorted(value.shared_borrowers)}"
            )
        if borrower in self._borrow_owner:
            raise BorrowError(f"{borrower!r} already holds a borrow; release it first")
        value.mut_borrower = borrower
        self._borrow_owner[borrower] = name
        return value.data

    def release(self, borrower: str) -> None:
        """End a borrow early — the simulation's version of NLL last-use."""
        name = self._borrow_owner.pop(borrower, None)
        if name is None:
            raise BorrowError(f"{borrower!r} holds no active borrow")
        value = self.values[name]
        value.shared_borrowers.discard(borrower)
        if value.mut_borrower == borrower:
            value.mut_borrower = None

    def active_borrows(self, name: str) -> dict[str, object]:
        value = self._require(name)
        return {"shared": sorted(value.shared_borrowers), "mut": value.mut_borrower}

    def mutate(self, name: str, borrower: str, new_data: object) -> None:
        value = self._require(name)
        if value.mut_borrower != borrower:
            raise MutableBorrowConflict(f"{borrower!r} does not hold the &mut borrow of {name!r}")
        value.data = new_data

    def read(self, name: str, borrower: str) -> object:
        value = self._require(name)
        if borrower not in value.shared_borrowers and value.mut_borrower != borrower:
            raise BorrowError(f"{borrower!r} holds no borrow of {name!r}; borrow before reading")
        return value.data

    # -- slices --------------------------------------------------------------
    def make_slice(self, name: str, start: int, end: int, borrower: str) -> Slice:
        """Create &[start..end]; a slice is a shared borrow, so it blocks &mut."""
        value = self._require(name)
        if not hasattr(value.data, "__len__"):
            raise SliceError(f"{name!r} has no length and cannot be sliced")
        length = len(value.data)  # type: ignore[arg-type]
        if start < 0 or end < start or end > length:
            raise SliceError(f"slice [{start}..{end}] is out of bounds for {name!r} of length {length}")
        self.borrow_shared(name, borrower)
        return Slice(owner=name, start=start, end=end, borrower=borrower, checker=self)

    # -- lifetime check --------------------------------------------------------
    def check_reference_lifetime(self, name: str, reference_scope_depth: int) -> bool:
        """A reference may only be used in scopes where its owner is still alive.

        If the reference escapes to a shallower (longer-lived) scope than the
        owner was declared in, it would dangle — reject it.
        """
        value = self._require(name)
        if reference_scope_depth < value.scope_depth:
            raise LifetimeError(
                f"reference to {name!r} would outlive it: owner declared at scope depth "
                f"{value.scope_depth}, reference used at depth {reference_scope_depth}"
            )
        return True
