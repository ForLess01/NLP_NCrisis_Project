import json

import pytest

from ncrisis.calibration import collect
from ncrisis.providers import AnalysisEvents, ProviderError


class FakeJev:
    """Mimics Providers.analyze('jev', ...) outcomes without network access."""
    def __init__(self, script):
        self.script, self.calls = script, []

    def analyze(self, provider, text, language='unknown'):
        self.calls.append(text)
        kind, answers = self.script[text]
        evidence = {'answers': {k: {'probability': p, 'decision': 'x'} for k, p in answers.items()}}
        if kind == 'ok':
            return AnalysisEvents([{'event_type': 'flood'}], evidence), 'typesafe-ai/jev-1.14.0'
        raise ProviderError(kind, evidence if answers else None, 'typesafe-ai/jev-1.14.0')


RECORDS = [{'id': 'a', 'text': 'A', 'relevant': True}, {'id': 'b', 'text': 'B', 'relevant': False},
           {'id': 'c', 'text': 'C', 'relevant': True}]


def test_collect_keeps_probabilities_for_decided_and_abstaining_records(tmp_path):
    jev = FakeJev({'A': ('ok', {'event_0': 0.95}), 'B': ('provider_uncertain', {'event_0': 0.4}),
                   'C': ('relevant_event_outside_lexicon', {'report_relevance': 0.97})})
    out = tmp_path / 'raw.jsonl'
    assert collect(jev, RECORDS, out) == 3
    rows = [json.loads(line) for line in out.read_text().splitlines()]
    assert [(r['id'], r['outcome'], r['probabilities'], r['model']) for r in rows] == [
        ('a', 'decided', {'event_0': 0.95}, 'typesafe-ai/jev-1.14.0'),
        ('b', 'provider_uncertain', {'event_0': 0.4}, 'typesafe-ai/jev-1.14.0'),
        ('c', 'relevant_event_outside_lexicon', {'report_relevance': 0.97}, 'typesafe-ai/jev-1.14.0')]
    assert rows[0]['relevant'] is True and rows[1]['relevant'] is False


def test_collect_resumes_without_repeating_paid_calls(tmp_path):
    out = tmp_path / 'raw.jsonl'
    collect(FakeJev({'A': ('ok', {'event_0': 0.95})}), RECORDS[:1], out)
    jev = FakeJev({'B': ('ok', {'event_0': 0.2}), 'C': ('ok', {'event_0': 0.9})})
    assert collect(jev, RECORDS, out) == 2
    assert jev.calls == ['B', 'C'] and len(out.read_text().splitlines()) == 3


def test_collect_stops_on_rejected_credentials_and_keeps_earlier_rows(tmp_path):
    out = tmp_path / 'raw.jsonl'
    jev = FakeJev({'A': ('ok', {'event_0': 0.95}), 'B': ('http_401', {}), 'C': ('ok', {'event_0': 0.9})})
    with pytest.raises(ProviderError, match='http_401'):
        collect(jev, RECORDS, out, workers=1)
    assert [json.loads(line)['id'] for line in out.read_text().splitlines()] == ['a']
    assert 'C' not in jev.calls


def test_failed_transport_is_recorded_without_probabilities(tmp_path):
    out = tmp_path / 'raw.jsonl'
    collect(FakeJev({'A': ('timeout', {})}), RECORDS[:1], out)
    row = json.loads(out.read_text())
    assert row['outcome'] == 'timeout' and row['probabilities'] == {}


from ncrisis.calibration import choose_thresholds, simulate, upper_bound


def _row(relevant, **probabilities):
    return {'id': str(id(probabilities)), 'relevant': relevant, 'probabilities': probabilities, 'outcome': 'x'}


def test_upper_bound_matches_the_exact_clopper_pearson_value():
    assert upper_bound(0, 10) == pytest.approx(1 - 0.05 ** (1/10), abs=1e-6)
    assert upper_bound(10, 10) == 1.0
    assert upper_bound(0, 0) == 1.0


def test_simulation_reproduces_the_production_decision_rule():
    rows = [
        _row(True, event_0=0.95),                 # accepted -> relevant
        _row(False, event_0=0.95, event_1=0.02),  # one accepted candidate -> relevant (wrong)
        _row(False, event_0=0.03),                # rejected -> not relevant
        _row(True, event_0=0.5),                  # between thresholds -> abstain
        _row(True, report_relevance=0.97),        # no lexicon candidate, accepted -> nothing to cite -> abstain
        _row(False, report_relevance=0.02),       # no candidate, rejected -> not relevant
        _row(True),                               # transport failure -> no decision
    ]
    result = simulate(rows, accept=0.9, reject=0.1)
    assert result['decided'] == 4 and result['total'] == 7
    assert (result['accepted'], result['accepted_wrong']) == (2, 1)
    assert (result['rejected'], result['rejected_wrong']) == (2, 0)
    assert result['outcomes'] == {'decided': 4, 'provider_uncertain': 1, 'relevant_event_outside_lexicon': 1, 'no_probabilities': 1}


def test_thresholds_maximize_coverage_under_the_error_bound():
    rows = [_row(True, event_0=0.8) for _ in range(300)] + [_row(False, event_0=0.3) for _ in range(300)]
    rows += [_row(False, event_0=0.6) for _ in range(30)]  # confident-looking negatives: accepting them breaks the bound
    chosen = choose_thresholds(rows, max_error=0.05)
    assert chosen['reject'] >= 0.3 and 0.6 < chosen['accept'] <= 0.8   # every row decided except the 30 at 0.6
    assert chosen['calibration']['decided'] == 600
    assert chosen['calibration']['accepted_upper_bound'] <= 0.05 and chosen['calibration']['rejected_upper_bound'] <= 0.05


def test_no_threshold_pair_meeting_the_bound_is_reported_not_invented():
    rows = [_row(True, event_0=0.7) for _ in range(20)] + [_row(False, event_0=0.7) for _ in range(20)]
    assert choose_thresholds(rows, max_error=0.05) is None
