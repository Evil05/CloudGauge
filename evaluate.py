"""Reproduce a labelled, synthetic evaluation. No credentials or installs."""

from statistics import mean
from model import demo, analyze, INJECTIONS


def scores(raw, factor):
    days = analyze(raw, multiplier=factor)["days"]
    flagged = {i for i, d in enumerate(days) if d["spike"]}
    targets = set(INJECTIONS)
    tp, fp, fn = len(flagged & targets), len(flagged - targets), len(targets - flagged)
    return tp, fp, fn, tp / max(1, tp + fp), tp / max(1, tp + fn)


def backtest(raw):
    values = [d["total"] for d in analyze(raw)["days"]]
    # At each origin, predict the NEXT 30-day total without using future data.
    scores = {"previous day": [], "previous 7 days": [], "previous 14 days": []}
    for i in range(14, len(values) - 29):
        actual = sum(values[i : i + 30])
        for k, w in zip(scores, (1, 7, 14)):
            scores[k].append(abs(30 * mean(values[i - w : i]) - actual))
    return scores


if __name__ == "__main__":
    raw = demo()
    print("Synthetic events | USD 5 floor | 53 scored days")
    print("Factor     TP  FP  FN   Precision    Recall")
    for factor in (1.2, 1.5, 1.8):
        tp, fp, fn, p, r = scores(raw, factor)
        print(f"{factor:.1f}x       {tp:2}  {fp:2}  {fn:2}    {p:6.1%}     {r:6.1%}")
    print("\n30-day forecast | overlapping test windows | synthetic data")
    for name, errors in backtest(raw).items():
        print(f"{name:18} {len(errors)} windows, MAE = USD {mean(errors):.2f}")
