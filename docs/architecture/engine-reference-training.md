# CPU reference training

A bounded character bigram model with real softmax cross-entropy and SGD. Run from agent: `python engine_reference_training.py corpus.txt checkpoint.json --steps 500`. Checkpoints are exclusive-create JSON, not GGUF. Limits: 256 tokens, 100000 characters, 10000 updates. This is a standalone experimental reference, not a production training provider, not connected to the UI or job manager. Loss samples are training losses, not held-out evaluation. No GPU or external dependencies. Existing runtime and datasets remain untouched.
