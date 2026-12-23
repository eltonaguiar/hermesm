# Same-box head-to-head engine benchmarking

For "is engine A faster than engine B" claims — a hand-written runtime, an
assembly inference kernel, a new GGML fork. The question is not whether the claim
is honest; it is whether it survives your hardware.

## Procedure

### 1. Confirm architecture and ISA before planning the build

```bash
uname -m; nproc
grep -m1 Features /proc/cpuinfo
```

x86-64 assembly that requires AVX2/FMA/F16C **cannot run on an ARM host at all**.
Check this first: a plan that ends in "build it on the LAN box" collapses if that
box is ARM. Feature lists differ by architecture (`asimd`/`fphp` on ARM vs
`avx2`/`fma`/`f16c` on x86), and a masked `/proc/cpuinfo` returning empty is not
evidence the CPU lacks the feature — confirm with `uname -m`.

### 2. Verify the claimed artifacts byte-exactly — it is a free credibility test

Before benchmarking, check the numbers the project publishes that cost nothing to
confirm: binary size, model file size, quantized size. Matching a claim like
`14,712 B` or `613.66 MiB` exactly to the byte is strong evidence the rest of the
write-up was measured rather than invented. Also confirm the static/no-libc
claim:

```bash
file ./binary           # "statically linked, stripped"
ldd ./binary            # "not a dynamic executable"
stat -c%s ./binary
```

### 3. Build both engines on the SAME box and fetch the same model in each format

Comparing across machines invalidates everything. Build the reference engine from
source so version and flags match what you measure. Obtain the same base model in
each engine's native quantization so the comparison is apples-to-apples, and
record both file sizes — a large format gap means you are not comparing equivalents.

### 4. Guarantee an idle box

```bash
cat /proc/loadavg    # confirm ~0 before each sweep
```

Never run two benchmarks concurrently — not even a model download in the same
session. The signature of contamination is a huge reported deviation with a
plausible mean (`42.11 ± 35.73`). Single-threaded results survive contamination
and multi-threaded ones collapse, so a sweep that degrades as threads increase
while 1T looks fine is **external load**, not an engine property. Discard and
re-run sequentially; do not report the contaminated numbers with a caveat and
hope the reader notices.

### 5. Measure prefill AND decode separately

Most projects publish only decode (text generation, `tg`). Prefill (prompt
processing, `pp`) is where hand-optimized kernels usually lose badly, and it
dominates latency for short replies. Measure both at matched prompt and thread
counts, best-of-N. A prefill measured on a handful of tokens is dominated by
fixed overhead and means nothing — use a prompt of comparable length on both
engines.

### 6. Compute the end-to-end crossover, not a single tok/s ratio

A decode win means nothing until you net it against the prefill gap:

```python
asm_pre_ms   = prompt_tokens / asm_prefill_tps   * 1000
ref_pre_ms   = prompt_tokens / ref_prefill_tps   * 1000
save_per_tok = (1/ref_decode_tps - 1/asm_decode_tps) * 1000   # ms saved/token
crossover    = (asm_pre_ms - ref_pre_ms) / save_per_tok
```

Report the crossover in generated tokens: below it the reference engine wins
end-to-end regardless of the decode headline. This single number is the honest
answer to "is it faster".

### 7. Report variance and thread scaling

Give mean ± deviation. Where the reference engine's variance explodes (large `±`
on a desktop/VM host at high thread counts) say the comparison is unreliable at
that setting rather than quoting the ratio. Prefer the thread count with the
tightest variance as the headline comparison.

## Pitfalls

- **A decode-only benchmark table is selective reporting.** If a project's table
  has `tg`/`tok/s` but no `pp`/prefill column, assume prefill is the weak side and
  measure it yourself before believing the headline.
- **The speedup is usually one kernel, not "assembly".** When a project ships a
  fast path and a plain path, compare both against the reference. If the plain
  path loses to the reference engine at low thread counts, the win belongs to a
  specific SIMD kernel and the surrounding language choice is not the cause.
- **Benchmark claims are hardware-bound.** Numbers measured on a many-core server
  CPU with large L3 and many memory channels do not transfer to a desktop chip;
  expect the advantage to shrink. Say which hardware you measured on.
- **A CPU-only engine on a GPU-equipped box leaves the GPU idle.** Check whether
  the engine has any GPU path before recommending it for a workload the GPU could
  serve.
- **Verify capability claims by running the thing, not by reading the README.**
  Build it, feed it a prompt, confirm coherent output, then benchmark. A project
  can be entirely honest about its sizes and still be slower where it matters.
