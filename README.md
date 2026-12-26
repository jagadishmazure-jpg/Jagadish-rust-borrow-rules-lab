# Rust Borrow Rules Lab

By Aventure Cloud

An offline Python simulation of Rust borrowing: many shared references
(`&T`) XOR one mutable reference (`&mut T`), slice validity for `&str` /
`&[T]`-style views, and lifetime checks that a reference never outlives
its owner. Includes non-lexical-lifetime (NLL) style early release.

## Honest limits

- This is a Python simulation of Rust concepts, not compiled Rust. No Rust
  toolchain is used and no Rust code is compiled or run.
- The model covers shared/mutable borrow conflicts, slice bounds, and
  scope-based lifetime checks. Reborrowing, two-phase borrows, and
  Polonius-style flow-sensitive cases are out of scope.
- All data is fictional and offline. Standard library only.

## Run

```bash
python3 scripts/demo.py
python3 scripts/eval_gate.py
python3 -m pytest -q
```

## What to notice

- Unlimited readers, or one writer — never both at the same time.
- A slice is a shared borrow, so it blocks mutation while it is alive.
- Releasing the last reader (NLL last use) unblocks the writer.
- A borrow still active when its owner's scope ends is a lifetime error.
