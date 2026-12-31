# PageLab

[Technical specification and code walkthrough](TECHNICAL_SPEC.md)

Can an extra frame make a program fault more often? This C++17 simulator replays the same sequence of virtual page IDs with four page replacement policies. A Python runner turns the emitted CSV into an offline interactive replay.

**Try the 12-reference experiment.** With FIFO, going from three frames to four takes the fault count from 9 to 10. With LRU it drops from 10 to 8. The trace is small enough to verify by hand.

## Run on Windows

From PowerShell at the repository root, with Visual Studio Build Tools (Desktop development with C++, CMake and Ninja), and Python 3.9+ on PATH. Both languages use only their standard libraries.

~~~powershell
.\build.cmd
.\build\pagelab.exe traces\anomaly.txt 3
.\build\pagelab.exe traces\anomaly.txt 4
.\build\pagelab.exe traces\anomaly.txt 4 --steps
python tools\report.py build\pagelab.exe traces\anomaly.txt
Start-Process .\out\pagelab.html
~~~

The batch file finds MSVC with vswhere, configures a Release build, compiles and runs CTest. The report embeds simulator results for one through eight frames. Open it locally with JavaScript enabled. Generating another report replaces out/pagelab.html. Try traces/phases.txt to explore changes in locality.

### Portable build

With a C++17 compiler, Python 3.9+ and CMake 3.20+ on PATH, use a single-configuration generator such as Ninja. The following is a proposed Unix workflow. Only the Windows workflow has been exercised here.

~~~sh
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build build
ctest --test-dir build --output-on-failure
./build/pagelab traces/anomaly.txt 3
python3 tools/report.py build/pagelab traces/anomaly.txt
~~~

## CLI contract

`pagelab TRACE FRAMES [--steps]`

- Supply 1 to 1,000,000 whitespace-separated page IDs in a plain ASCII text file. Use decimal integers from 0 through 4294967295. No comments, signs or commas. FRAMES is 1 through 256.
- Default CSV reports references, hits, faults and evictions per policy. A fault can use an empty slot. An eviction always replaces a page.
- With --steps, each row gives policy, one-based step, page, zero-based slot, fault (1 or 0) and evicted ID. Empty means no eviction. Page zero is valid.
- Errors go to stderr with a nonzero exit code. For legibility the report tool accepts at most 64 references and 4096 bytes.

## Inspect the result

| Policy | 3 frames | 4 frames | Change in faults |
|---|---:|---:|---:|
| FIFO | 9 | 10 | +1 |
| LRU | 10 | 8 | −2 |
| Clock | 9 | 10 | +1 |
| OPT | 7 | 6 | −1 |

In the replay, select step 7 (page 5). With three frames, FIFO evicts 4 and keeps 1 and 2, so both following requests hit. With four frames, FIFO evicts 1. The next two requests miss, evicting 2 and then 3. At step 12 the larger memory also misses on 5. Earlier hits at steps 5 and 6 saved two faults, but the three later misses cost one more overall.

## Verify and benchmark

~~~powershell
python tests\check.py build\pagelab.exe -v
python tools\bench.py build\pagelab.exe
~~~

The tests compare individual decisions with independent Python models, check an exhaustive minimum on short traces, and exercise invalid input. The benchmark prints both counts and end-to-end process times. See [experiment notes](EXPERIMENT.md) for a measured run and [design](DESIGN.md) for algorithms and invariants.

## Scope

This is a trace-driven model of a single address space with equal-size pages and initially empty memory. It does not measure OS faults, CPU cache misses, disk latency or kernel performance. There are no dirty-page costs, TLBs, prefetching or concurrent processes. OPT sees future references and serves only as a comparison baseline.

## Future experiments

1. Introduce reads and writes, track dirty pages and compare writebacks alongside fault counts.
2. Run controlled scans and looping workloads at different working-set sizes to locate where Clock diverges from LRU.
3. Add a separate address-to-page trace converter and compare page sizes while holding total memory bytes fixed.

## License

Apache License 2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
