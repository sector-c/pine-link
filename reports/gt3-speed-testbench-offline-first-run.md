# GT3 speed bench — first executed offline results

Source archive b246a7ea041181066a66edf1c479ae54f67dbd80. Local relay Git blob b610232db7ec5da7f81c99e5f9a9bc4ad2dc7f95 matches the speed branch. Executed the paced-trial algorithm and both adverse checks in Python 3.13.5 against the actual imported relay class. The local trial function was reconstructed from the committed testbench (equivalent success-path assertions); this is not a claim that GitHub Actions ran. 600 frame submissions per synthetic peer, 7 ms phase offset, 1 ms virtual wall-clock sampling, one outstanding request per peer.

| Rate A/B | Completed A/B | Virtual elapsed ms | Max sampled FIFO | Max sampled completion wait A/B (ms) | Timeout A/B |
| --- | --- | ---: | ---: | --- | --- |
| 100/100 | 600/600 | 10190 | 2 | 0/0 | 0/0 |
| 150/150 | 600/600 | 7195 | 2 | 0/0 | 0/0 |
| 200/200 | 600/600 | 5398 | 2 | 0/0 | 0/0 |
| 300/300 | 600/600 | 3601 | 2 | 1/0 | 0/0 |
| 100/200 | 600/600 | 10183 | 2 | 0/16 | 0/0 |
| 200/100 | 600/600 | 10190 | 2 | 16/0 | 0/0 |

All 7,200 completions submitted successfully, with no payload mismatches, cancellation, or generation changes. Each noninitial completion compared the previous sequence's local and remote synthetic payload bytes. FIFO samples stayed below depth three. Sampling is after the host tick, not an assertion that the instantaneous peak never reached capacity. The fast peer was paced by its slower partner in both asymmetric cases. The 1 ms scheduling granularity affects apparent throughput; these are virtual durations, not measured PCSX2 performance.

Adverse checks executed separately: missing peer still pending at 2.99 s, failure at next checked time 3.01 s, timeout counters [1,0]; reset while PFIS pending returned cancelled completion, generation 1, all frame queues empty. Expected failure/cancellation are successful safeguards, not normal traffic errors.

**Offline 8/8 scenarios passed. Live accelerated races 0/8:** no emulator gameplay or result screen obtained during this checkpoint. The source archive and multipart game/tool assets are present, but the previous extracted runtime is not persisted. No P0 cold-acceptance progress or native post-race unlock claimed.
