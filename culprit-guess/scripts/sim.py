"""Replay failed trains under split strategies against a ground-truth oracle.

A run of subset X fails iff X holds a guilty rider, or (with probability p_flake) by flake.
All fix trains started in a round run in parallel; a round is RUN_MIN minutes.
"""
import json, random, sys, statistics as st
from collections import defaultdict

RUN_MIN = 32
KINDS = ("culprit", "no-culprit")
GUILTY = "guilty"
MAX_SINGLETONS = 3


def halves(xs):
    s = sorted(xs)
    h = (len(s) + 1) // 2
    return [s[:h], s[h:]]


class Sim:
    def __init__(self, guilty, p_flake, rng):
        self.g, self.p, self.rng = set(guilty), p_flake, rng
        self.runs = 0
        self.land = {}      # pr -> round it landed
        self.named = {}     # pr -> round it was named culprit
        self.rounds = 0

    def fails(self, xs):
        self.runs += 1
        return bool(self.g & set(xs)) or self.rng.random() < self.p

    def go(self, queue):
        # queue: list of (members, policy) to run this round
        rnd = 0
        while queue:
            rnd += 1
            nxt = []
            for xs, pol in queue:
                if not xs:
                    continue
                if not self.fails(xs):
                    for x in xs:
                        self.land[x] = rnd
                elif len(xs) == 1:
                    self.named[xs[0]] = rnd
                else:
                    nxt += [(h, pol) for h in halves(xs)]
            queue = nxt
        self.rounds = rnd


def first_round(riders, suspects, hedge=False):
    """Fix trains started right after the failed train, given a suspect list (or None for plain halving)."""
    sus = [s for s in (suspects or []) if s in riders]
    if not sus or len(sus) == len(riders):
        return [(h, "half") for h in halves(riders)]
    rest = [r for r in riders if r not in sus]
    rest_trains = halves(rest) if hedge and len(rest) >= 4 else [rest]
    if len(sus) <= MAX_SINGLETONS:
        return [([s], "half") for s in sus] + [(r, "half") for r in rest_trains]
    return [(sus, "half")] + [(r, "half") for r in rest_trains]


def replay(riders, guilty, suspects, p_flake, seed, hedge=False):
    s = Sim(guilty, p_flake, random.Random(seed))
    s.go(first_round(riders, suspects, hedge))
    inn = [r for r in riders if r not in guilty]
    landed = [s.land.get(r) for r in inn]
    return dict(
        runs=s.runs,
        rounds=s.rounds,
        last_innocent_min=(max((x or 0) for x in landed) * RUN_MIN) if inn else 0,
        mean_innocent_min=(st.mean((x or 0) for x in landed) * RUN_MIN) if inn else 0,
        culprits_min=(max(s.named.get(g, 0) for g in guilty) * RUN_MIN) if guilty else 0,
        false_named=sum(1 for r in inn if r in s.named),
        missed_suspect=bool(suspects) and bool(set(guilty) - set(suspects)),
        innocent_suspects=len([x for x in (suspects or []) if x in riders and x not in guilty]),
    )


def main(path, strategies, p_flake, reps):
    events = json.load(open(path))
    out = defaultdict(list)
    for e in events:
        if "suspects" not in e or e["kind"] not in KINDS:
            continue
        riders = [r["pr"] for r in e["riders"]]
        guilty = e[GUILTY]
        for name in strategies:
            base = name.removesuffix("+hedge")
            sus = None if base == "halve" else guilty if base == "oracle" else e["suspects"].get(base)
            rs = [replay(riders, guilty, sus, p_flake, seed, name.endswith("+hedge")) for seed in range(reps)]
            agg = {k: st.mean(float(r[k]) for r in rs) for k in rs[0]}
            out[name].append(dict(run=e["run"], n=len(riders), g=len(guilty), **agg))
    return out


if __name__ == "__main__":
    path, p = sys.argv[1], float(sys.argv[2])
    if len(sys.argv) > 5:
        GUILTY = sys.argv[5]
    strategies = sys.argv[3].split(",")
    res = main(path, strategies, p, 200 if p > 0 else 1)
    json.dump(res, open(sys.argv[4], "w"), indent=1)
