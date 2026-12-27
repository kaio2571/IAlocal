# Agent Context Efficiency, Quality and Throughput

Status: implementation proposal and regression coverage for the shared-model Agents runtime.

## Findings from the 2026-12-26 Zyphon run

The supplied execution record shows:

- Model: `qwen3.5:4b`, Ollama, sequential team execution.
- Output generation: 408 tokens in 5.98285 s, or **68.195 output tokens/s**.
- Prompt evaluation: 612 tokens in 115.816 ms, or **5,284.244 prompt tokens/s**.
- Model placement reported by `/api/ps`: 100% of the 3.1 GiB model on VRAM; no host-resident model weights.
- VRAM peak: 4.998 GB of 8.573 GB; edge/junction/memory temperatures peaked at 67/77/76 °C.
- The run failed at peer review and final synthesis with `chat_context_budget_exceeded`.
- A simple greeting (`oi`) was expanded into three specialist tasks, followed by an audit and synthesis.

The 68.195 tokens/s value is already a measured decode rate for that run. Context compaction primarily reduces prompt work, wall-clock time, unnecessary generations and context failures; it must not be advertised as a guaranteed increase in the model's intrinsic decode rate.

## Implemented in this change

1. **Trivial-turn fast path.** Exact short greetings and acknowledgements bypass planning, specialist execution, auditing and model loading. User messages containing an actual task do not match this path.
2. **Single-owner planner fallback.** When the planner response is unusable, the fallback selects one relevant specialist rather than dispatching every role by default.
3. **Bounded map-reduce synthesis.** The final coordinator receives a compact evidence packet with attributed report excerpts, task criteria, failures, audit verdict, artifact metadata and a hash of the original request. Full reports and artifacts remain in the session record.
4. **Context preflight.** Synthesis packets are progressively compacted and admitted against the model's resolved context and output reserve before inference.
5. **Different recovery input.** A context-budget failure triggers one retry with a materially smaller packet, a shorter instruction envelope, tools disabled and a bounded output reserve. It does not blindly replay the same oversized prompt.
6. **No-tool synthesis.** The coordinator's tools are removed from the final synthesis call, reducing prompt/schema overhead and preventing irrelevant tool calls.
7. **Lean no-artifact audit.** When there are no artifacts, the Auditor receives no artifact tools and a smaller output budget. Artifact reviews retain the inspect/read workflow and the requirement for complete semantic coverage before approval.
8. **Prompt throughput telemetry.** The shared runtime now retains prompt-token count, prompt-evaluation duration, cached prompt-token count and measured prompt tokens/s, alongside output tokens/s. Session aggregates expose both phases separately.

## Why these choices

### Context is a working set, not a transcript dump

Long context is not automatically better. The *Lost in the Middle* study found that retrieval quality can fall when relevant facts are positioned in the middle of long contexts, even for models with extended windows. MemGPT presents a complementary systems approach: manage a virtual context with explicit movement between memory tiers instead of requiring every fact to stay in the active prompt.

The team runtime should therefore keep:
- the original request and complete reports as immutable session evidence;
- small task-specific summaries as the active working set;
- provenance IDs, run IDs, artifact hashes and explicit truncation markers in every reduction;
- only the evidence needed by the current phase in the model prompt.

The synthesis step must never be the storage layer. It is a reducer over an already-persisted evidence ledger.

### Use multi-agent orchestration selectively

Orchestrator-worker workflows are appropriate when the number and shape of subtasks cannot be predicted in advance, such as complex multi-file coding and broad research. They are not justified for a greeting or a one-step acknowledgement. Sparse communication research also supports limiting cross-agent communication to the links that carry useful information rather than broadcasting every report to every role.

This implementation retains the six configured roles but makes the number of activated roles depend on the task. For software deliverables, the Tester is a mandatory post-implementation stage; it remains inactive for unrelated research and conversational tasks. A quality/security review remains important for generated artifacts, risky changes and multi-specialist work; it should not be charged to trivial chat.

### Parallelism is a measured resource decision

Ollama documents that parallel requests multiply the context allocation: for example, four parallel requests with a 2K context require an 8K aggregate context allocation. On most non-Metal backends, the default `OLLAMA_NUM_PARALLEL` is 1. The current Zyphon report also says server parallelism was not confirmed and the effective limit was 1.

Do not change the default to 2, 4 or higher merely to claim more agents. First confirm the actual server environment and memory accounting. Compare one and two slots using the same prompt set, model, context, KV-cache mode and thermal starting range. Keep the two-slot result only if aggregate useful throughput improves and task quality/error rate do not regress.

## Performance experiments (not enabled automatically)

| Experiment | Hypothesis | Safety / acceptance |
|---|---|---|
| Flash Attention | Reduces KV-memory use as context grows. | Enable only if supported by the active Ollama/Vulkan backend; compare memory and quality. |
| KV cache `q8_0` | Uses about half the memory of F16 KV with a very small quality impact according to Ollama's documentation. | A/B against F16 on the same fixed prompts; check correctness, context errors, VRAM and latency. |
| KV cache `q4_0` | Uses about one quarter of F16 KV memory. | Experimental only; the documented quality loss can be more noticeable at large contexts. Do not make it the default. |
| `OLLAMA_NUM_PARALLEL=2` | May improve aggregate throughput for independent ready tasks. | Only after server parallelism is observable. Must account for multiplied context/KV memory and prove a quality-neutral aggregate gain. |
| Draft/speculative decoding | A small draft model may reduce decode time when the runtime/model pair supports it. | Research-only until a compatible draft pair, backend support and acceptance-rate benchmarks are established. |
| GPU selection | Explicitly selecting the discrete Vulkan device may remove ambiguity on mixed iGPU/dGPU hosts. | First map Vulkan device indices to PCI IDs with `vulkaninfo --summary`; never assume Linux `card1` equals Vulkan device 1. |

The RX 5700 XT (gfx1010) is not in Ollama's current official ROCm support list. Ollama's maintainer closed its gfx1010 ROCm support request as not planned and points users to Vulkan. Keep the current Vulkan route; do not set `HSA_OVERRIDE_GFX_VERSION` as a speculative speed tweak.

## Measurement contract

Use Ollama's actual response metrics, not estimates alone:

- Output decode rate: `eval_count / eval_duration_ns * 1e9`.
- Prompt prefill rate: `prompt_eval_count / prompt_eval_duration_ns * 1e9`.
- Prompt cache reuse: retain `prompt_eval_cached_count` separately from total prompt tokens.
- End-to-end latency: monotonic wall-clock from request acceptance to final answer.
- Team efficiency: total completed useful tasks and final artifacts per wall-clock second.
- Reliability: context-budget failures, protocol repairs, retries, blocked dependencies and unverified audits per 100 runs.
- Quality: blinded rubric score for correctness, completeness, evidence use, instruction adherence and regression count.

Do not combine prompt tokens/s with output tokens/s. They measure different phases. Do not treat a faster response as better unless the same fixed evaluation set passes the same quality rubric.

## Zyphon A/B procedure

1. Fix the model digest, quantization, system prompt, 4K context, Think setting and the same 30-task evaluation corpus.
2. Run the current architecture and record per-stage prompt/output metrics, wall time, retries, context rejections, quality score, VRAM, RAM and temperatures.
3. Run the compacted architecture on the identical corpus. Report median and p95, not just the best run.
4. Only after that, compare F16 KV vs Q8 KV. Keep all other settings unchanged.
5. Only after the KV test, compare parallelism 1 vs 2. Confirm `OLLAMA_NUM_PARALLEL`, `OLLAMA_MAX_LOADED_MODELS`, actual model placement and available RAM before the run.
6. Reject a configuration if it increases raw token rate but lowers correctness, completeness or artifact integrity.

## References

- [Ollama FAQ: concurrency, context allocation, Flash Attention and KV-cache quantization](https://docs.ollama.com/faq)
- [Ollama API: generation metrics and token-per-second calculation](https://docs.ollama.com/api/generate)
- [Ollama GPU support: Vulkan and GPU selection](https://docs.ollama.com/gpu)
- [Anthropic: Building effective agents](https://www.anthropic.com/research/building-effective-agents)
- [MemGPT: Towards LLMs as Operating Systems](https://arxiv.org/abs/2310.08560)
- [Lost in the Middle: How Language Models Use Long Contexts](https://arxiv.org/abs/2307.03172)
- [Improving Multi-Agent Debate with Sparse Communication Topology](https://arxiv.org/abs/2406.11776)
- [Ollama issue #2503: RX 5700 XT / gfx1010 ROCm support status](https://github.com/ollama/ollama/issues/2503)


## Functional quality gate for interactive artifacts

The sequential team routes interactive HTML artifacts through the existing isolated Chromium verifier instead of treating static structure inspection as a functional test. The Testador must inspect and read the full session artifact, then invoke the declarative `artifact_runtime_test` tool. Known calculator and Tic-Tac-Toe tasks use deterministic domain suites; other interfaces require bounded interaction-and-assertion cases. Arbitrary JavaScript/Python test payloads are rejected. Reports include executed checks and are bound to the artifact SHA-256. Missing, unavailable, stale or failing runtime evidence blocks Auditor approval. When the Engineer repairs the artifact, the same cases are rerun before the second audit.
