# PageLab | Technical specification

**Why FIFO can fault more often with an extra frame**

I wanted a memory experiment I could check with pencil and paper and then run on a larger workload. My input is a sequence of page IDs. I hold that sequence fixed, change the number of available frames, and record which page each policy removes. Looking only at a final hit rate would hide the decision that caused the difference.

[Build and run](README.md) · [Design notes](DESIGN.md) · [Measured experiment](EXPERIMENT.md) · [C++ implementation](src/main.cpp) · [Test models](tests/check.py)

| Component | What I put there | Why |
|---|---|---|
| `src/main.cpp` | C++17 parser, frame state, replacement, events and CSV output | One executable owns all simulation decisions. |
| `tests/check.py` | Independent queue models, exhaustive minimum and CLI checks | I can challenge the C++ output with different data structures. |
| `tools/report.py` and `tools/report.html` | CSV collection, offline HTML and JavaScript replay | A reader can inspect decisions in a browser without installing a web server. |
| `tools/bench.py` | Deterministic workload and repeated process timing | I can reproduce the counts separately from machine-dependent timings. |
| `CMakeLists.txt` and `build.cmd` | Build configuration, compiler warnings and CTest registration | On Windows one command locates the compiler, builds and runs the tests. |

## 1. Start with the result I want to explain

~~~powershell
.\build.cmd
.\build\pagelab.exe traces\anomaly.txt 3
.\build\pagelab.exe traces\anomaly.txt 4
.\build\pagelab.exe traces\anomaly.txt 4 --steps
~~~

[traces/anomaly.txt, lines 1–1](traces/anomaly.txt#L1-L1)

~~~text
1 2 3 4 1 2 5 1 2 3 4 5
~~~

I start every run with empty memory. Each request names one page. A hit means the page is already present. A fault loads it. A fault counts as an eviction only if every slot was occupied. I assume equal-sized pages, equal fault costs, no prefetching and a single address space.

| Policy | Faults with 3 frames | Faults with 4 frames | Change |
|---|---:|---:|---:|
| FIFO | 9 | 10 | +1 |
| LRU | 10 | 8 | −2 |
| Clock | 9 | 10 | +1 |
| OPT | 7 | 6 | −1 |

Here is how I account for every difference in FIFO. I list slots in physical index order. A hit leaves their order unchanged.

| Step | Page | 3 frames after access | Result | 4 frames after access | Result |
|---:|---:|---|---|---|---|
| 1 | 1 | 1 · · | Fault | 1 · · · | Fault |
| 2 | 2 | 1 2 · | Fault | 1 2 · · | Fault |
| 3 | 3 | 1 2 3 | Fault | 1 2 3 · | Fault |
| 4 | 4 | 4 2 3 | Fault | 1 2 3 4 | Fault |
| 5 | 1 | 4 1 3 | Fault | 1 2 3 4 | Hit |
| 6 | 2 | 4 1 2 | Fault | 1 2 3 4 | Hit |
| 7 | 5 | 5 1 2 | Fault | 5 2 3 4 | Fault |
| 8 | 1 | 5 1 2 | Hit | 5 1 3 4 | Fault |
| 9 | 2 | 5 1 2 | Hit | 5 1 2 4 | Fault |
| 10 | 3 | 5 3 2 | Fault | 5 1 2 3 | Fault |
| 11 | 4 | 5 3 4 | Fault | 4 1 2 3 | Fault |
| 12 | 5 | 5 3 4 | Hit | 4 5 2 3 | Fault |

Step 7 is where I would pause the replay. Both runs fault, so a cumulative count misses the important difference. The smaller memory keeps page 1 and the larger one evicts it. The resident set in three frames is no longer a subset of the one in four. Two earlier hits saved the larger run two faults. Three later misses at steps 8, 9 and 12 more than cancel that saving. This is Belady's anomaly.

## 2. From a text file to four independent runs

`main` accepts a path, a frame count from 1 through 256, and an optional `--steps`. It disables synchronization with C stdio, validates arguments, invokes `simulate` and explicitly checks the flushed output stream. A caught exception produces a diagnostic on stderr and exit code 1.

[src/main.cpp, lines 17–25](src/main.cpp#L17-L25)

~~~cpp
Page number(std::string_view text) {
    Page value = 0;
    const auto end = text.data() + text.size();
    const auto parsed = std::from_chars(text.data(), end, value);
    if (parsed.ec != std::errc{} || parsed.ptr != end) {
        throw std::runtime_error("expected an unsigned 32-bit decimal integer");
    }
    return value;
}
~~~

I use a 32-bit unsigned integer for page IDs and `std::size_t` for positions. `from_chars` gives me both a conversion error and the point where parsing stopped. I check both because accepting the numeric prefix of `12x` would silently change the workload.

`read_trace` splits input on whitespace and rejects empty files, unreadable streams, out-of-range values and traces beyond one million references. It reports the one-based reference number for malformed page IDs. I buffer the trace so all policies use the same sequence and the offline baseline can examine future requests.

`simulate` computes the next-use array once. It constructs a new `Memory` inside the loop over the four algorithms. That placement resets the slots, counters and hand for every policy. The online policies never consult the next-use values when choosing a victim.

## 3. One access, one event

[src/main.cpp, lines 76–88](src/main.cpp#L76-L88)

~~~cpp
struct Frame {
    Page page;
    std::size_t last;
    std::size_t next;
    bool referenced;
};

struct Event {
    std::size_t slot;
    bool fault;
    bool evicted;
    Page old;
};
~~~

I keep frames in a vector. Its size is the number of occupied slots. `reserve` makes room for the configured capacity without constructing any fake pages. A page ID of zero is legal. I use an explicit eviction flag so that evicting page zero and evicting nothing produce different output.

[src/main.cpp, lines 129–145](src/main.cpp#L129-L145)

~~~cpp
Event access(Page page, std::size_t time, std::size_t next) {
    const Frame updated{page, time, next, true};
    for (std::size_t i = 0; i < slots_.size(); ++i) {
        if (slots_[i].page == page) {
            slots_[i] = updated;
            return {i, false, false, 0};
        }
    }
    if (slots_.size() < capacity_) {
        slots_.push_back(updated);
        return {slots_.size() - 1, true, false, 0};
    }
    const auto i = victim();
    const auto old = slots_[i].page;
    slots_[i] = updated;
    return {i, true, true, old};
}
~~~

Every access creates the same metadata update. The page was just used, so its last-use position becomes the current index and its reference bit is set. On a hit I replace metadata in place. On a cold miss I append a slot. Only a full miss reaches `victim`. I capture the previous page before overwriting it so the event describes the exact eviction.

I expect three identities to hold for every run. Hits plus faults equals trace length. Evictions equal the larger of zero and faults minus capacity. No page appears in two slots. The first two check aggregate counts. The third requires replaying the individual events.

## 4. Four meanings of “replace this page”

### FIFO and Clock

[src/main.cpp, lines 96–113](src/main.cpp#L96-L113)

~~~cpp
std::size_t advance() {
    const auto old = hand_;
    hand_ = (hand_ + 1) % capacity_;
    return old;
}

// Only called when every slot is occupied.
std::size_t victim() {
    if (policy_ == Policy::fifo) {
        return advance();
    }
    if (policy_ == Policy::clock) {
        while (slots_[hand_].referenced) {
            slots_[hand_].referenced = false;
            advance();
        }
        return advance();
    }
~~~

`advance` returns the previous hand position before moving forward modulo capacity. That order makes the returned index the victim. The first full miss starts at slot zero because initial fills append in arrival order. FIFO ignores later hits when deciding who leaves.

Clock uses the same circular order but examines reference bits. It clears a set bit and moves on. If all F bits are set, it clears all F and returns to the first slot, now clear. Since one access runs to completion before another begins, the loop terminates after at most F clears. Clock and FIFO happen to tie on the example. They can diverge when a hit marks a slot the hand previously cleared.

### LRU and OPT

[src/main.cpp, lines 114–122](src/main.cpp#L114-L122)

~~~cpp
    std::size_t best = 0;
    for (std::size_t i = 1; i < capacity_; ++i) {
        if (policy_ == Policy::lru ? slots_[i].last < slots_[best].last
                                   : slots_[i].next > slots_[best].next) {
            best = i;
        }
    }
    return best;
}
~~~

LRU takes the smallest last-use index. OPT takes the largest next-use index. With a strict comparison the first slot wins ties, including several pages that never return. The time variable is a reference position. Wall-clock speed cannot change the ordering.

[src/main.cpp, lines 52–64](src/main.cpp#L52-L64)

~~~cpp
std::vector<std::size_t> next_uses(const Trace& pages) {
    std::unordered_map<Page, std::size_t> last;
    std::vector<std::size_t> next(pages.size(), never);
    for (auto i = pages.size(); i > 0; --i) {
        const auto pos = i - 1;
        auto [entry, fresh] = last.emplace(pages[pos], pos);
        if (!fresh) {
            next[pos] = entry->second;
            entry->second = pos;
        }
    }
    return next;
}
~~~

I scan backward so the hash table already contains the nearest occurrence to the right. For `7 9 7 7` the zero-based next-use array is `[2, never, 3, never]`. At the final 7, insertion succeeds and its output remains `never`. At the preceding 7, insertion finds position 3. I copy 3 into the output and replace the table entry with 2. The first 7 then sees 2.

I use the largest representable position for `never`. That makes a page with no future request the first choice for eviction. Knowing the future makes OPT useful as a lower bound under this model. A running operating system cannot rely on that information.

## 5. CSV as the interface between languages

The default row contains policy, frame count, references, hits, faults and evictions. In detailed mode I use one row per reference per policy. Here are the first request and the seventh request under four-frame FIFO, with intervening rows omitted.

~~~csv
policy,step,page,slot,fault,evicted
FIFO,1,1,0,1,
FIFO,7,5,0,1,1
~~~

Steps start at one for readers. Slot indices start at zero to match the vector. A blank last column means no eviction. In Python I convert that blank to `None`, which becomes JSON null.

[tools/report.py, lines 10–20](tools/report.py#L10-L20)

~~~python
def replay(exe, trace, capacity):
    output = subprocess.check_output(
        [exe, trace, str(capacity), "--steps"], text=True, timeout=30
    )
    events = {}
    for row in csv.DictReader(output.splitlines()):
        events.setdefault(row["policy"], []).append([
            int(row["page"]), int(row["slot"]), int(row["fault"]),
            int(row["evicted"]) if row["evicted"] else None,
        ])
    return events
~~~

For a report I cap the input at 64 references and 4,096 bytes. I snapshot those bytes in a temporary file so eight calls to the simulator see identical input. Each call yields all four policies. The template embeds the resulting arrays in one offline file.

[tools/report.html, lines 133–135](tools/report.html#L133-L135)

~~~javascript
const events=runs[k][p].slice(0,i+1), slots=Array(k).fill('·');
events.forEach(([page,slot])=>slots[slot]=page);
const [,index,miss,old]=events[i], status=miss?'fault':'hit';
~~~

When the reader jumps backward, `move` rebuilds the slots from the selected prefix. I can avoid reverse transitions entirely because I bound the replay length. The browser sums emitted fault flags. It never chooses a victim.

## 6. How I check the optimal result

If I implemented the same next-use algorithm twice, I could repeat the same mistake twice. For short traces I instead ask what the best possible remaining cost would be for each set of resident pages.

[tests/check.py, lines 16–29](tests/check.py#L16-L29)

~~~python
def oracle(trace, capacity):
    """Minimize faults over every legal choice of victim, for tiny inputs."""
    @lru_cache(None)
    def cost(i, resident):
        if i == len(trace):
            return 0
        p = trace[i]
        if p in resident:
            return cost(i + 1, resident)
        if len(resident) < capacity:
            return 1 + cost(i + 1, resident | {p})
        return 1 + min(cost(i + 1, (resident - {q}) | {p}) for q in resident)

    return cost(0, frozenset())
~~~

A hit costs zero. A free slot leaves only one possible resident set after the load. On a full miss I add one fault and minimize the remaining cost across every eviction. The cache key is the input index and a frozen set of pages. Physical slot order cannot change the minimum. Several eviction sequences can be equally good, so I compare OPT's total cost. For FIFO, LRU and Clock I compare individual misses and victims against queue-based models.

`test_reference_models` checks four hand-picked and twelve seeded traces at four capacities. It reconstructs the slots, checks step numbers, eviction IDs and hit positions. `test_anomaly` checks the FIFO totals, and `test_bad_inputs` covers CLI errors including oversized input. The exhaustive search grows combinatorially, which is why I keep those traces small.

~~~powershell
python tests\check.py build\pagelab.exe -v
python tools\report.py build\pagelab.exe traces\anomaly.txt
python tools\bench.py build\pagelab.exe
~~~

## 7. What I can infer from the benchmark

For N references and F frames the reverse pass takes expected O(N) time with hashing. The vector scan takes O(NF) time per policy. The simulation uses O(N + F) memory including the trace and next-use table. I accept a linear slot scan at F ≤ 256 because it makes the physical state easy to inspect. At larger capacities I would measure an index from page ID to slot.

`bench.py` uses seed 42, 100,000 requests and 32 frames. It picks from 0–15 with probability 0.9 and from 0–255 otherwise. The ranges overlap. After a warm-up it times five full CLI invocations and checks each output against the first. In the [recorded run](EXPERIMENT.md), Clock incurred 9,105 faults and LRU incurred 8,713. The difference is 392 simulated misses on that workload. The timer covers all four policies in a single process, so it cannot identify the fastest individual policy.

I would next add dirty bits and separate read and write costs. A policy with fewer faults could still be more expensive if it repeatedly evicts modified pages. Answering that question requires a different workload and cost model. The current simulator measures neither OS page faults nor physical I/O.
