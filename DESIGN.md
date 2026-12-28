# How a reference becomes an event

## Boundary between languages

The C++ process owns policy decisions, slots and counters. The Python runner calls the same binary a user runs and packages its CSV events. The browser replays slot assignments and sums fault flags. No policy decisions happen in the report. A separate Python test program deliberately uses different algorithms for validation.

## Invariants

Each policy begins empty. An access to a resident page is a hit and updates metadata in place. A miss fills the next empty frame before any eviction is allowed. Once full, exactly one slot changes on a fault. At most one copy of each page is resident. These rules imply hits + faults = references and evictions = max(0, faults − frame count).

A vector in physical slot order makes changes easy to inspect. A linear lookup keeps the implementation small at the cost of extra comparisons. Each frame stores a page ID, last access position, next access position and reference bit. Only OPT consults next access. Frame indices stay fixed even when recency changes.

| Policy | Victim on a full miss | Hit behavior relevant to policy |
|---|---|---|
| FIFO | Replace at the hand and advance cyclically | Arrival order stays fixed |
| LRU | Minimum last access position | Refresh last access |
| Clock | Clear set bits while advancing, replace at first clear bit and advance | Set reference bit |
| OPT | Maximum next access position, lowest slot breaks ties | Refresh next access |

New pages enter Clock with a set bit. The hand starts at slot 0 once full. Even if all bits are set, one sweep clears them and the next inspection finds a victim. This models a second chance without maintaining a complete recency order.

OPT uses a reverse pass to record where each reference occurs next. Never used again sorts beyond every real step. The offline result bounds what can be achieved for this trace when every miss has equal cost and prefetching is disallowed.

## Cost and testing

For N references and F slots the reverse pass takes expected O(N) time using a hash map. Simulation costs O(NF) time per policy and O(N + F) space including the trace. Detailed CSV streams as events occur. Small F favors a transparent scan. A larger simulator could index page IDs to slots and maintain a linked LRU order.

Tests reconstruct frame state from CSV. Queue order models FIFO and LRU, and rotating marked entries models Clock. For OPT the test recursively considers every resident page as a possible victim and memoizes by input position and resident set. Only the total optimal fault count matters because several eviction sequences can tie. This search grows combinatorially, so it runs only on tiny inputs.
