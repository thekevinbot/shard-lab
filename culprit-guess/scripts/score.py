"""Score suspect lists against the labeled dataset."""
import json, sys

events = [e for e in json.load(open(sys.argv[1])) if "suspects" in e and e["kind"] in ("culprit", "no-culprit")]


def score(name, subset):
    c = [e for e in subset if e["kind"] == "culprit"]
    f = [e for e in subset if e["kind"] == "no-culprit"]
    def sus(e):
        return [s for s in e["suspects"].get(name, []) if s in {r["pr"] for r in e["riders"]}]
    top1 = sum(1 for e in c if sus(e) and sus(e)[0] in e["guilty"])
    anyin = sum(1 for e in c if set(sus(e)) & set(e["guilty"]))
    allin = sum(1 for e in c if set(e["guilty"]) <= set(sus(e)))
    empty = sum(1 for e in c if not sus(e))
    def known_innocent(e):
        return {int(p) for p, l in e["labels"].items() if l in ("innocent", "flaky-blamed")}
    accuse = sum(1 for e in c if set(sus(e)) & known_innocent(e))
    n_sus = sum(len(sus(e)) for e in c)
    n_inn = sum(len(set(sus(e)) & known_innocent(e)) for e in c)
    n_riders = sum(len(e["riders"]) for e in c)
    n_inn_riders = sum(len(known_innocent(e)) for e in c)
    f_ok = sum(1 for e in f if not sus(e))
    flag = sum(1 for e in f if e.get("haiku_flake")) if name == "haiku" else None
    return dict(
        culprit_events=len(c), top1=top1, any_in=anyin, all_in=allin, empty=empty,
        accuses_innocent=accuse, suspects=n_sus, innocent_suspects=n_inn,
        innocent_riders=n_inn_riders, riders=n_riders,
        flake_events=len(f), flake_no_suspect=f_ok, flake_flagged=flag,
    )


def pct(a, b):
    return f"{a}/{b} ({100 * a / b:.0f}%)" if b else "-"


for tier in ("all", "confirmed"):
    sub = events if tier == "all" else [e for e in events if e["kind"] == "no-culprit" or e.get("tier") == "confirmed"]
    print(f"\n### {tier}\n")
    print("| strategy | top guess is a culprit | a culprit in suspects | every culprit in suspects | no suspect named | accuses a known-innocent PR | known-innocent PRs accused / known-innocent PRs | no-culprit cases with no suspect |")
    print("|---|---|---|---|---|---|---|---|")
    for name in ("heuristic", "haiku"):
        s = score(name, sub)
        n = s["culprit_events"]
        fl = pct(s["flake_no_suspect"], s["flake_events"])
        if s["flake_flagged"] is not None:
            fl += f"; flagged flake/main {s['flake_flagged']}/{s['flake_events']}"
        print(f"| {name} | {pct(s['top1'], n)} | {pct(s['any_in'], n)} | {pct(s['all_in'], n)} | {pct(s['empty'], n)} | {pct(s['accuses_innocent'], n)} | {pct(s['innocent_suspects'], s['innocent_riders'])} | {fl} |")
    base = sum(len(e["guilty"]) / len(e["riders"]) for e in sub if e["kind"] == "culprit") / max(1, sum(1 for e in sub if e["kind"] == "culprit"))
    print(f"\nRandom pick of one PR hits a culprit {100 * base:.0f}% of the time on these cases.")
