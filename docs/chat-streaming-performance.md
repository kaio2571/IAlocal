# Chat stream rendering and transport batching

## Problem

The local chat path previously emitted one NDJSON write and one socket flush for every model fragment. The browser then appended each fragment through repeated `textContent +=`, recalculated scrolling for every fragment, and awaited the live speech queue before reading the next stream event. These independent costs could create visible bursts even when the model was producing continuously.

## Changes

- `agent/chat_streaming.py` coalesces adjacent `delta` and `thinking` events into bounded batches (768 characters or 16 ms). The first visible fragment is emitted immediately. A channel switch, metrics/status event, completion, or error flushes the pending batch first, preserving order.
- `assets/chat-stream-buffer.js` collects visible text and Think text until the next animation frame. The UI appends to persistent text nodes once per frame and scrolls once for that batch.
- Live speech is fed by a separate bounded pump. The response reader never awaits TTS synthesis. When the speech backlog exceeds its safety ceiling, live narration is cancelled and the completed text remains available for normal playback.
- Completion and error paths synchronously flush pending visual text so the final fragment is never stranded in an animation-frame queue.
- The chat page loads the frame-buffer helper before the main application bundle.

## Guarantees

- No text fragment is intentionally dropped or reordered by either batcher.
- The first content fragment is not delayed by batching.
- Backend batching has both a size threshold and a maximum age checked on the next model fragment; there is no timer that holds a fragment after the next fragment is already available.
- The browser batches DOM work to the paint cadence; this does not change model tokenization or the model's underlying tokens/s.
- Structured file generation remains validated before files are exposed.

## Validation

The backend unit tests exercise lossless concatenation, ordering across Think/content channels, immediate first fragment, size/time thresholds and Unicode. The browser buffer tests use a deterministic animation-frame scheduler to verify one update per frame, synchronous final flush, cancellation and invalid input. Existing Python 3.10/3.12, JavaScript and Chromium workflows remain the integration gates.


## Live generation counters

- `agent/chat_streaming.py` emits a throttled intermediate `streaming` metrics event while text fragments arrive.
- During generation, the Chat displays only the approximate output speed in tokens/s (roughly four Unicode characters per token). This is a UI aid, not a tokenizer result.
- On completion, the estimate is replaced with the executor's measured output rate from `eval_duration` (Ollama) or final `completion_tokens` usage (llama.cpp). Token counts, prompt throughput, queue time and first-fragment latency remain internal telemetry and are not displayed in the Chat.
- Structured file generation uses the same live metrics path, including model thinking fragments and streamed JSON content.
