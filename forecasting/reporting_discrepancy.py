"""Evaluation-only discrepancy metrics. Never feed final comparisons into replay.

Positive additions cannot be separated into newly counted ballots and positive
reporting errors without independent batch/correction evidence. Preserve that
non-identifiability instead of calling every difference from final an error.
"""
from dataclasses import dataclass
import math
import statistics


def compare(previous, current, *, statewide_scale, leader=0, opponent=1,
            confirmed_correction=False, observed_error_sd=None, impact_bps=1.0):
    if (len(previous) != len(current) or len(previous) < 2 or
            any(type(v) is not int or v < 0 for v in (*previous, *current)) or
            not math.isfinite(statewide_scale) or statewide_scale <= 0 or
            not math.isfinite(impact_bps) or impact_bps <= 0 or
            observed_error_sd is not None and (not math.isfinite(observed_error_sd) or observed_error_sd < 0)):
        raise ValueError('Complete comparable nonnegative totals and positive scale required')
    deltas = tuple(b-a for a,b in zip(previous,current))
    absolute = sum(abs(d) for d in deltas)
    removed = sum(-min(0,d) for d in deltas)
    margin = deltas[leader]-deltas[opponent]
    threshold = statewide_scale * impact_bps / 10000
    if observed_error_sd is not None:
        threshold = max(threshold, 3 * observed_error_sd)
    return dict(net_added=sum(deltas), absolute_change=absolute,
        relative_change=absolute / sum(previous) if sum(previous) else None,
        downward_revision_lower_bound=removed,
        confirmed_revision_absolute=absolute if confirmed_correction else None,
        outstanding_or_revision_net=sum(deltas), # Not an identified outstanding-ballot count.
        margin_change_votes=margin, margin_change_statewide_bps=10000*margin/statewide_scale,
        threshold_votes=threshold,
        quality_event=(removed > 0 and (absolute >= threshold or abs(margin) >= threshold)),
        interpretation='CONFIRMED_CORRECTION' if confirmed_correction else
            'REVISION_PRESENT_ADDITIONS_UNCLASSIFIED' if removed else 'ADDITIONS_UNCLASSIFIED')


@dataclass(frozen=True)
class ErrorSample:
    county: str
    period: str
    stage: str
    available_at: object
    margin_error_rate: float
    confirmed_correction: bool


def pooled_uncertainty(samples, *, cutoff, county, period, stage, prior_strength=10,
                       variance_floor=1e-8):
    """Descriptive shrinkage of confirmed error rates, not calibrated coverage.

    Pool within stage using only labels already available at training cutoff.
    Sparse local samples retain pooled second-moment uncertainty. No samples
    means unknown, not a zero-error county. Repeated dependent events must be
    deduplicated/clustered by the caller before fitting.
    """
    from .archive_replay import instant
    cutoff = instant(cutoff)
    if prior_strength <= 0 or variance_floor <= 0:
        raise ValueError('Positive pooling strength and variance floor required')
    eligible = [s for s in samples if instant(s.available_at) <= cutoff and s.stage == stage
                and s.confirmed_correction]
    if any(not math.isfinite(s.margin_error_rate) for s in eligible):
        raise ValueError('Nonfinite error rate')
    if not eligible:
        return dict(status='INSUFFICIENT_DATA', n=0, mean=None, sd=None)
    pool = [s.margin_error_rate for s in eligible]
    local = [s.margin_error_rate for s in eligible if s.county == county and s.period == period]
    mean = (sum(local)+prior_strength*statistics.mean(pool))/(len(local)+prior_strength)
    second = (sum(x*x for x in local)+prior_strength*statistics.mean(x*x for x in pool))/(len(local)+prior_strength)
    return dict(status='EXPERIMENTAL_CONDITIONAL_ON_CONFIRMED_EVENTS', n=len(local), pooled_n=len(pool),
                mean=mean, sd=math.sqrt(max(variance_floor, second-mean*mean)))
