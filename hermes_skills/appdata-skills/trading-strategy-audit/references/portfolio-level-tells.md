# Portfolio-level tells that flatter a book

Run these before crediting any aggregate return from a paper or backtest book. Each one has made a losing book look merely mediocre.

## 1. Dedupe duplicated symbols by AVERAGING their legs

Several strategies holding the same ticker produce several rows for one position. Collapse them per symbol and use the **mean** of those legs.

Never keep the best leg. Best-leg selection is indistinguishable from cherry-picking: on one audit it moved a book's mean by ~1.9 pp because a tripled index position kept its least-bad entry. If you report either number, report both and say which is which.

## 2. State the beta share explicitly

Compute the fraction of legs whose universe is broad-index ETFs (or, more generally, whose returns are the market). When that share is most of the book, the headline is a disguised market return. Report it as its own exposure line next to strategy performance, not folded into one number.

## 3. Excluding beta is a diagnosis, not a fix

Recompute excess return vs the cash hurdle twice: with the beta legs, and without them. If most of the shortfall survives the exclusion, the finding is "there is little independent edge here". Quoting only the improved post-exclusion number overstates the result.

## 4. Do not let stop-breached legs keep their weight in the mean

Mark them exited and recompute. A book where half the legs are through their stops is not a book to hold, whatever the average says, and averaging broken positions in with live ones hides the decision that is actually pending.

## 5. Check concentration after dedupe

If every surviving leg belongs to a single strategy, concentration moved rather than disappeared. Say so in the same sentence as the dedupe result, or the reader concludes the book is diversified when only the row count changed.

## 6. Report the breached set by name

A count ("5 of 10 breached") is not actionable on its own when the operator is deciding what to close. Name the symbols and their per-leg P&L so the exit list can be acted on without re-deriving it.
