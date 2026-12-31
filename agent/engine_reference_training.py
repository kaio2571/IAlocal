# SPDX-License-Identifier: GPL-2.0-only
"""Bounded CPU reference language model; independent of production runtimes."""
import argparse
import json
import math
import random
from pathlib import Path

class BigramModel:
    def __init__(self, vocab, seed=42):
        if not 2 <= len(vocab) <= 256:
            raise ValueError("invalid vocabulary")
        if any(not isinstance(c, str) or len(c) != 1 for c in vocab):
            raise ValueError("invalid token")
        if len(set(vocab)) != len(vocab):
            raise ValueError("duplicate token")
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
                self.weights[x][j] = max(-100., min(100., self.weights[x][j] - rate * (value - (j == y))))
        return losses

    def evaluate(self, text):
        if not 2 <= len(text) <= 100000:
            raise ValueError("invalid evaluation corpus length")
        lookup = {c: i for i, c in enumerate(self.vocab)}
        tokens = [lookup[c] for c in text]
        loss = sum(-math.log(self.probabilities(x)[y])
                   for x, y in zip(tokens, tokens[1:])) / (len(tokens)-1)
        return {"loss": loss, "perplexity": math.exp(loss), "transitions": len(tokens)-1}

    @classmethod
    def load(cls, path):
        with Path(path).open(encoding="utf-8") as stream:
            raw = stream.read(2_000_001)
        if len(raw) > 2_000_000:
            raise ValueError("checkpoint too large")
        data = json.loads(raw)
        if not isinstance(data, dict) or set(data) != {"format", "vocab", "weights"} or data["format"] != "ialocal-bigram-v1":
            raise ValueError("invalid checkpoint format")
        if not isinstance(data["vocab"], list):
            raise ValueError("invalid vocabulary")
        model = cls(data["vocab"])
        n = len(model.vocab)
        weights = data["weights"]
        if not isinstance(weights, list) or len(weights) != n:
            raise ValueError("invalid weight shape")
        for row in weights:
            if not isinstance(row, list) or len(row) != n:
                raise ValueError("invalid weight shape")
            if any(type(x) not in (int, float) or not -100 <= x <= 100 for x in row):
                raise ValueError("invalid weight value")
        model.weights = weights
        return model

    def generate(self, prefix, count=100, seed=42):
        if not prefix or type(count) is not int or not 0 <= count <= 4096:
            raise ValueError("invalid generation request")
        lookup = {c: i for i, c in enumerate(self.vocab)}
        token = lookup[prefix[-1]]
        rng = random.Random(seed)
        output = []
        for _ in range(count):
            token = rng.choices(range(len(self.vocab)), weights=self.probabilities(token))[0]
            output.append(self.vocab[token])
        return prefix + "".join(output)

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
