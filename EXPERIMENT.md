# Reproduction notes

One local Windows 11 x64 run used MSVC 19.50.35728, CMake Release, Python 3.14.3 and an Intel64 Family 6 Model 142 Stepping 10 processor. The Windows build enabled /W4 and /WX. Run the following at the project root.

~~~powershell
.\build.cmd
python tools\bench.py build\pagelab.exe
~~~

## Input

The generator uses Python Random(42) to draw 100,000 references. Each draw picks the range 0–15 with probability 0.9 or 0–255 otherwise, then samples uniformly from that range. The ranges overlap. Each policy starts with 32 empty frames.

| Policy | Hits | Faults | Evictions |
|---|---:|---:|---:|
| FIFO | 84,344 | 15,656 | 15,624 |
| LRU | 91,287 | 8,713 | 8,681 |
| Clock | 90,895 | 9,105 | 9,073 |
| OPT | 93,487 | 6,513 | 6,481 |

Clock incurred 392 more faults than LRU on this particular input. Both exploit repeated access to the small hot set. FIFO can remove hot pages simply because they arrived early.

## What was timed

After one untimed invocation, the runner timed five separate CLI processes with perf_counter. Observed milliseconds were 181.79, 152.22, 163.84, 228.98 and 234.62. Median was 181.79 ms. The runner checked that all five outputs matched the warm-up.

Each interval includes process launch, reading and parsing the same file, next-use preparation, simulating all four policies and capturing CSV. Trace generation is excluded. The timings depend on machine load and file caching. They cannot tell us which policy consumes less CPU or how fast a physical page fault would be.
