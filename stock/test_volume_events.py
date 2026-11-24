import numpy as np

from volume_events import accumulate, baseline_ratio, disjoint_events, window_returns


def test_baseline_uses_only_prior_positive_days():
    volume = np.array([10.] * 19 + [0., 10., 30.])
    ratio = baseline_ratio(volume)
    assert np.isnan(ratio[:-1]).all()
    assert ratio[-1] == 3


def test_longest_window_includes_prior_close():
    events = np.zeros(90, dtype=bool)
    events[[20, 61, 62]] = True
    assert list(np.flatnonzero(disjoint_events(events))) == [20, 62]


def test_prior_excludes_event_and_screen_respects_endpoints():
    close = np.arange(100., 150.)
    close[25:] *= 2
    raw, clean = window_returns(close)
    assert raw[25, 2] == close[24] / close[19] - 1
    assert np.isnan(clean[25, 3])
    assert clean[25, 4] == close[30] / close[25] - 1
    assert np.isnan(raw[-1, 4])


def test_matching_weights_controls_by_comparable_event_counts():
    totals = np.zeros((2, 3))
    accumulate(totals, np.array([[.1, np.nan], [.3, np.nan], [.4, .7], [.5, .1]]),
               np.array([True, True, False, False]), np.array([False, False, True, True]))
    np.testing.assert_allclose(totals, [[2, .9, .4], [0, 0, 0]])
