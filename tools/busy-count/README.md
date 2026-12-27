# Busy ant counts

Complete counts for the [busy ant](https://nasqret.github.io/langton/#busy), a question by Malo Tarpin.

The ant starts at the origin facing north. White turns it right and black turns it left. It flips the square and moves one step. Coordinates increase east and north. The square at the origin may start black.

A row gives the largest onset **T** over starts with at most **n** black squares in the closed box [−R,R]². Move 0 reads the origin. From move T on, the turns repeat every 104 moves, with translation (±2,±2). The field `steps` is T, `shift` is the translation, and `black` gives one maximizing start. Ties can give different witnesses. `lists_exact_n` counts distinct lists of exactly n black squares in first-read order within the box.

| n | R | Lists of length n | Maximum T |
|--:|--:|--:|--:|
| 3 | 20 | 172,533,923 | 357,650 |
| 4 | 4 | 1,345,287 | 149,266 |
| 4 | 6 | 23,626,335 | 234,881 |
| 4 | 10 | 764,926,888 | 353,829 |
| 4 | 20 | 50,238,589,169 | 443,580 |
| 5 | 10 | 60,483,965,799 | 455,333 |

## Reproduce

Use Python 3 and a C++20 toolchain. The first command checks the supplied tables without a GPU. It verifies every winner, the least onset, the rectangular tables and agreement of counts and maxima on their overlaps. These checks certify the lower bounds. The upper bounds require the enumeration.

```sh
python3 certify.py count-*.jsonl
g++ -O3 -std=c++20 walk.cpp -o walk
./walk check 4 11 11 16 -11 5 1 -11
./walk 3 6 > cpu.jsonl
python3 certify.py cpu.jsonl count-4-20.jsonl
```

For the full counter use a recent NVIDIA GPU and CUDA with C++20 support. Set the architecture for your card. Six warps per multiprocessor need about 5 GB of free device memory on the card used here. The arguments after the radius are CPU workers, replay interval and warps per multiprocessor.

```sh
nvcc -O3 -std=c++20 -arch=native -lpthread -x cu fast.cu -o fast
./fast 4 4 10 65536 6 > small.jsonl
./fast 4 20 10 65536 6 > full.jsonl
./fast 5 10 10 65536 6 > five.jsonl
python3 certify.py small.jsonl full.jsonl five.jsonl count-*.jsonl
```

Use a complete, successful run. A failed board check, a coordinate overflow on the CPU or a CPU step limit aborts the count. The optional final arguments for splitting work produce partial tables. Omit them for the commands here.

## Why this covers the box

**First reads.** Walk first with no marks. At each first read of a square inside the box, one branch keeps it white and another makes it initially black if the budget allows. No earlier move can depend on that choice. For any physical board, follow its choices on first reads in order. All its read marks occur on this branch. Removing marks never read leaves every move unchanged. The tree keeps each shorter list as well as its extensions. It stops looking for more marks only when a proved highway has cleared the whole box forever.

**Highway test.** Suppose k consecutive laps have the same turns and heading, each displaced by d = (±2,±2). Project onto d/2, so the projection increases by 4 per lap. The last lap must be strictly beyond every mark and read preceding this run. Each lap must have projected width less than 4k. The CPU uses five laps. The GPU uses at least five. The next lap then misses all earlier paint preceding the run and cannot meet lap zero. Its interactions with the remaining laps copy those of the last lap, translated by d. Induction proves repetition forever. To branch no further the CPU also requires the next lap to lie beyond projection 2R. The GPU samples at intervals of eight moves and expands the projection bounds by four at both ends.

**Upper bounds.** The CPU enumerates prefixes. At the final black square the GPU starts again from time zero with the entire list. It returns the beginning of a proved repeating run as an upper bound. An ambiguous case or a storage or time limit goes back to the CPU. The CPU replays every possible improvement, every exception and one sample per 65,536 lists. A record for a smaller radius also bounds the maximum from below at every larger radius. A leaf may be skipped only when its upper bound cannot beat such a confirmed record. For exact onsets the CPU scans back to the last disagreement 104 moves apart.

**Witness check.** `certify.py` walks through T and one more lap. It requires the same translated pose and compares the two boards on every forward translate of every read in that lap. Those rays contain every future read by induction. Only finitely many black squares in the two boards need comparison. A different turn at T−1 and T+103 excludes every earlier onset when T is positive.

## Checks and timings

The full (4,20) and (5,10) tables were made before the source was tidied for publication. Since then names, comments and the limits on the arguments have changed, and one mode for tests was removed. The counting itself is the same. On an NVIDIA GeForce RTX 5090 with ten CPU workers, (4,20) took 3,548.753 seconds, including 3,220.188 seconds in GPU batches. The CPU replayed 766,682 leaves. For (5,10) the corresponding figures were 3,371.439 seconds, 2,062.325 seconds and 923,025 replays. Neither run had a device fallback.

The four smaller tables were regenerated with the supplied CUDA sources on a second kind of NVIDIA card. Use `./fast n R 32 65536 6` for their four pairs. Compare counts and maxima with `certify.py`. Witness ordering can change with scheduling.

A second simulator starts with physical boards, uses a plain byte array and compares every cell along each relevant ray. It shares no enumeration or simulator code with the counter.

```sh
python3 certify.py count-4-20.jsonl --export cases.txt
g++ -O3 -std=c++20 -fopenmp sample.cpp -o sample
./sample 8 < cases.txt
```

The expected output is in `sample.txt`. This checks all 105 table witnesses including repeated winners, 2,000 distinct random four-mark starts in the radius-20 box, and all 1,752,382 physical starts with up to four marks in the radius-4 box. It exhausts the small box. Sampling the larger box can catch an error but cannot establish its maximum.
