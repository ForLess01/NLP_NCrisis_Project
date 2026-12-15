"""Exact binomial confidence bounds for error rates of automated decisions."""
import functools
import math


@functools.lru_cache(maxsize=None)
def upper_bound(errors, n, confidence=0.95):
    """One-sided exact (Clopper-Pearson) upper confidence bound on an error rate; 1.0 when nothing was decided."""
    if n == 0 or errors >= n:
        return 1.0
    alpha = 1 - confidence

    def cdf(p):
        return sum(math.exp(math.lgamma(n+1) - math.lgamma(i+1) - math.lgamma(n-i+1) + i*math.log(p) + (n-i)*math.log1p(-p))
                   for i in range(errors + 1))
    low, high = errors / n, 1.0
    for _ in range(100):
        middle = (low + high) / 2
        low, high = (middle, high) if cdf(middle) > alpha else (low, middle)
    return high
