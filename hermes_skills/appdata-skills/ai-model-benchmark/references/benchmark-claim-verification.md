# Verifying someone else's benchmark claim

Use when a third party reports throughput, context size, or a launch command for a local model and
the question is "can this be true on that hardware, and should I reproduce it?". The deliverable is
a verdict grounded in arithmetic and artifact sizes, not an opinion.

## Order of work

1. **Confirm the artifact exists before doubting the claim.** Query the model repo's file list and
   read the real size; a filename that looks invented is often real under a different org
   (`hf api` siblings list, then `curl -I -L` on the resolve URL and read `X-Linked-Size` /
   `content-length` — a redirect body of ~1 KB without `-L` is not the file size).
2. **Read the architecture from the base model's `config.json`**, not from the vendor's marketing
   number. Layer count, `num_key_value_heads`, `head_dim`, and `num_experts`/`num_experts_per_tok`
   decide both the KV cost and the per-token weight traffic.
3. **Compute the two bounds.**
   - KV per token at N-bit cache: `2 x layers x kv_heads x head_dim x bytes`. A small KV-head count
     makes huge context surprisingly cheap; assuming a conventional 8-head GQA will make you
     declare a feasible configuration impossible.
   - Decode ceiling: `card_bandwidth_GBps / (active_params x bytes_per_param)`. NVFP4 is ~0.57 B/param
     once scales are counted. Use the routed-expert count for an MoE (`k` of `n` experts), and show
     the vendor's claimed-active figure as the pessimistic alternative rather than picking one.
4. **Check the parameters against each other.** A config is a set of numbers that must agree:
   `--gpu N` requires that GPU index to exist on the stated machine; a concurrent-request result
   cannot come from a `--max-running` lower than that count; a context figure must fit in
   VRAM + RAM alongside the weights.
5. **Separate peak from sustained.** Benchmark tools report a cold first repetition well above the
   mean. Quote mean +/- sd over `-r 5` and name run 1 separately; a "peak tok/s" claim and a
   "mean tok/s" measurement are different quantities and comparing them is not a comparison.
6. **State what you did NOT measure.** Different pack, different GPU, or different active-expert
   count makes a row non-comparable. Label every number with the box and the pack that produced it.

## Pitfalls that cost real time

- **Do not call a claim impossible from the wrong card's spec.** Bandwidth ceilings differ by more
  than a third between adjacent SKUs (e.g. a 12 GB part at ~672 GB/s vs its 16 GB sibling at ~896
  GB/s). Confirm the exact GPU first; a retraction costs more credibility than the check.
- **Do not accept "no such pack" from one registry.** The same weights are re-hosted: a quantised
  pack with a house prefix may exist under a different org than the canonical conversion.
- **`find` over a drive-letter path may be blocked by the tool's deny rules.** For locating model or
  binary files, use `os.listdir`/`glob` on the few plausible roots instead of a recursive filesystem
  scan.
- **A model that does not fit in VRAM is a different measurement, not a failure.** If weights spill
  to RAM, the per-token traffic is bounded by PCIe (~25-32 GB/s effective), so decode collapses by an
  order of magnitude. Report that as the honest "what this costs on my box" figure and never present
  it as the card's capability.
- **Record the environment with the result:** engine version, build hash, CUDA runtime source, load
  time, and whether the process exited and freed VRAM. A benchmark row without those is not
  reproducible.
