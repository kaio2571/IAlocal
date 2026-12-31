# CPU reference training

A bounded character bigram model with real softmax cross-entropy and SGD. Run from agent: `python engine_reference_training.py corpus.txt checkpoint.json --steps 500`. Checkpoints are exclusive-create JSON, not GGUF. Limits: 256 tokens, 100000 characters, 10000 updates. This is a standalone experimental reference, not a production training provider, not connected to the UI or job manager. Loss samples are training losses, not held-out evaluation. No GPU or external dependencies. Existing runtime and datasets remain untouched.

## Checkpoint lifecycle

Python API: BigramModel.load(path), train(text), evaluate(text), generate(prefix, count, seed), save(new_path). Reload validates format, dimensions and finite bounded weights. Training clips logits to [-100,100] for bounded numerical behavior. Generation is seeded categorical sampling. Evaluation reports mean transition cross-entropy and perplexity; callers must supply an independent corpus for held-out evaluation. Resuming starts a new SGD sampling sequence, not an exact optimizer/RNG continuation. No UI or production provider integration yet.
