# SPDX-License-Identifier: GPL-2.0-only
"""Bounded CPU reference language model; independent of production runtimes."""
import argparse
import json
import math
import random
from pathlib import Path

class BigramModel:
    def __init__(self, vocab, seed=42):
        if not 2 <= len(vocab) <= 256 or len(set(vocab)) != len(vocab):
            raise ValueError("invalid vocabulary")
        if any(not isinstance(c, str) or len(c) != 1 for c in vocab):
            raise ValueError("invalid token")
        self.vocab = list(vocab)
        rng = random.Random(seed)
        self.weights = [[rng.uniform(-.01, .01) for _ in vocab] for _ in vocab]

    def probabilities(self, token):
        row = self.weights[token]
        peak = max(row)
        values = [math.exp(x - peak) for x in row]
        total = sum(values)
        return [x / total for x in values]

    def train(self, text, steps=100, rate=.1, seed=42):
        if type(steps) is not int or not 1 <= steps <= 10000:
            raise ValueError("invalid steps")
        if not math.isfinite(rate) or not 0 < rate <= 1:
            raise ValueError("invalid learning rate")
        if not 2 <= len(text) <= 100000:
            raise ValueError("invalid corpus length")
        lookup = {c: i for i, c in enumerate(self.vocab)}
        tokens = [lookup[c] for c in text]
        rng = random.Random(seed)
        losses = []
        for _ in range(steps):
            i = rng.randrange(len(tokens)-1)
            x, y = tokens[i:i+2]
            p = self.probabilities(x)
            losses.append(-math.log(p[y]))
            for j, value in enumerate(p):
                self.weights[x][j] -= rate * (value - (j == y))
        return losses

    def save(self, path):
        # Exclusive creation: never overwrite a checkpoint.
        with Path(path).open("x", encoding="utf-8") as stream:
            json.dump({"format":"ialocal-bigram-v1","vocab":self.vocab,
                       "weights":self.weights}, stream, allow_nan=False)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corpus", type=Path)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("--steps", type=int, default=100)
    args = parser.parse_args()
    with args.corpus.open(encoding="utf-8") as stream:
        corpus = stream.read(100001)
    model = BigramModel(sorted(set(corpus)))
    losses = model.train(corpus, args.steps)
    model.save(args.checkpoint)
    print(json.dumps({"parameters":len(model.vocab)**2,"loss_first":losses[0],
                      "loss_last":losses[-1],"steps":len(losses)}))

if __name__ == "__main__":
    main()
