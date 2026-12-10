"""P1 (pipeline-speed-2026-12-10) — vectorized `facedec.decode_yunet`.

Contract: the PUBLIC behavior of `decode_yunet` is UNCHANGED by the
vectorization (same boxes, same scores, same order, same ValueErrors).
These tests pin that against an embedded SCALAR REFERENCE (the pre-P1
algorithm, kept here as the behavioral spec) plus a perf guard that the
old scalar implementation FAILS (14.2 ms/frame measured 2026-12-10) and
the vectorized one passes (2.2 ms).

Also pins: the anchor grid is CACHED (repeated decodes at the same size
rebuild it at most once) — the old code rebuilt 8400 anchors per frame.
"""

import math
import time

import numpy as np
import pytest

from clipper import facedec

DET = 640


# --- scalar reference: the PRE-P1 algorithm, verbatim semantics ------------

def _scalar_reference_decode(
    loc, conf, input_w=DET, input_h=DET, score_threshold=0.6
):
    """Exact pre-P1 `decode_yunet` semantics (list/np inputs coerced the
    old way). Test-only behavioral spec for the vectorized path."""

    def as_2d(seq, k):
        arr = np.asarray(seq, dtype=np.float64)
        if arr.ndim == 3:
            assert arr.shape[0] == 1
            arr = arr[0]
        assert arr.ndim == 2
        if arr.shape[1] == k:
            return arr.tolist()
        if arr.shape[0] == k:
            return arr.T.tolist()
        raise ValueError("bad shape")

    locs = as_2d(loc, 4)
    confs = as_2d(conf, 2)
    assert len(locs) == len(confs)
    anchors = facedec.anchor_grid(
        facedec.YUNET_STRIDES, facedec.YUNET_MIN_SIZES, input_w, input_h
    )
    assert len(locs) == len(anchors)
    boxes = []
    for (cx, cy, w, h), (dx, dy, dw, dh), (bg, fg) in zip(
        anchors, locs, confs, strict=True
    ):
        m = max(bg, fg)
        e_bg, e_fg = math.exp(bg - m), math.exp(fg - m)
        p = e_fg / (e_bg + e_fg)
        if p < score_threshold:
            continue
        cx_p = cx + dx * w
        cy_p = cy + dy * h
        w_p = w * math.exp(dw)
        h_p = h * math.exp(dh)
        x1 = min(max(cx_p - w_p / 2.0, 0.0), float(input_w))
        y1 = min(max(cy_p - h_p / 2.0, 0.0), float(input_h))
        x2 = min(max(cx_p + w_p / 2.0, 0.0), float(input_w))
        y2 = min(max(cy_p + h_p / 2.0, 0.0), float(input_h))
        if x2 <= x1 or y2 <= y1:
            continue
        boxes.append((x1, y1, x2, y2, p))
    return boxes


def _random_outputs(rng, n=8400, fg_count=9):
    loc = rng.normal(0.0, 2.0, (1, 4, n))
    conf = rng.normal(-3.0, 4.0, (1, 2, n))
    for i in rng.choice(n, size=fg_count, replace=False):
        conf[0, 1, i] = 5.0
        conf[0, 0, i] = -5.0
        loc[:, :, i] = rng.normal(0.0, 6.0, 4)
    return loc, conf


# --- equivalence: vectorized == scalar reference ----------------------------

def test_vectorized_matches_scalar_reference_randomized():
    np_rng = np.random.default_rng(11)
    for _ in range(5):
        loc, conf = _random_outputs(np_rng)
        got = facedec.decode_yunet(loc, conf, None)
        want = _scalar_reference_decode(loc, conf)
        assert len(got) == len(want)
        for g, w in zip(got, want, strict=True):
            for gv, wv in zip(g, w, strict=True):
                assert abs(gv - wv) < 1e-9, (g, w)


def test_vectorized_matches_scalar_reference_float32_inputs():
    """ORT hands us float32 tensors; coercion must be value-identical."""
    np_rng = np.random.default_rng(3)
    loc, conf = _random_outputs(np_rng)
    loc32 = loc.astype(np.float32)
    conf32 = conf.astype(np.float32)
    got = facedec.decode_yunet(loc32, conf32, None)
    # reference on the SAME float32 values (the coercion itself must be
    # value-identical: float32 -> float64 is exact)
    want = _scalar_reference_decode(loc32, conf32)
    assert len(got) == len(want)
    for g, w in zip(got, want, strict=True):
        for gv, wv in zip(g, w, strict=True):
            assert abs(gv - wv) < 1e-9


def test_zero_deltas_gives_exact_anchor_box_and_softmax_score():
    n = 8400
    loc = np.zeros((n, 4), dtype=np.float32)
    conf = np.full((n, 2), 3.0, dtype=np.float32)
    IDX = 3240  # mid-image anchor (row 40, col 40 of the stride-8 level)
    conf[IDX, 0], conf[IDX, 1] = 0.0, 3.0
    boxes = facedec.decode_yunet(loc, conf, None)
    assert len(boxes) == 1
    x1, y1, x2, y2, score = boxes[0]
    anchors = facedec.anchor_grid(
        facedec.YUNET_STRIDES, facedec.YUNET_MIN_SIZES, DET, DET
    )
    cx, cy, side, _ = anchors[IDX]
    assert (x1, y1, x2, y2) == pytest.approx(
        (cx - side / 2, cy - side / 2, cx + side / 2, cy + side / 2)
    )
    assert score == pytest.approx(1.0 / (1.0 + math.exp(-3.0)))


def test_deterministic_across_repeated_calls():
    np_rng = np.random.default_rng(5)
    loc, conf = _random_outputs(np_rng)
    a = facedec.decode_yunet(loc, conf, None)
    b = facedec.decode_yunet(loc, conf, None)
    assert a == b


# --- contract preservation: shapes, errors, input types ---------------------

def test_channel_first_shapes_accepted():
    n = 8400
    loc = np.zeros((n, 4), dtype=np.float32)
    conf = np.zeros((n, 2), dtype=np.float32)
    conf[:, 0], conf[:, 1] = 3.0, 0.0
    conf[3, 0], conf[3, 1] = 0.0, 3.0
    plain = facedec.decode_yunet(loc, conf, None)
    cf = facedec.decode_yunet(
        loc.transpose(1, 0)[np.newaxis, ...],
        conf.transpose(1, 0)[np.newaxis, ...],
        None,
    )
    assert plain == cf


def test_plain_nested_lists_still_accepted():
    n = 8400
    loc = [[0.0, 0.0, 0.0, 0.0] for _ in range(n)]
    conf = [[3.0, 0.0] for _ in range(n)]
    conf[11] = [0.0, 3.0]
    boxes = facedec.decode_yunet(loc, conf, None)
    assert len(boxes) == 1


def test_all_below_threshold_is_empty():
    n = 8400
    loc = np.zeros((n, 4), dtype=np.float32)
    conf = np.full((n, 2), 3.0, dtype=np.float32)  # bg wins everywhere
    assert facedec.decode_yunet(loc, conf, None) == []


@pytest.mark.parametrize(
    "loc,conf",
    [
        (np.zeros((4, 4)), np.zeros((4, 4))),  # neither axis is 4/2
        (None, None),
        (np.zeros((1, 3, 8400)), np.zeros((1, 2, 8400))),  # loc inner=3
    ],
)
def test_bad_shapes_raise_value_error(loc, conf):
    with pytest.raises(ValueError):
        facedec.decode_yunet(loc, conf, None)


def test_mismatched_loc_conf_lengths_raise():
    loc = np.zeros((100, 4), dtype=np.float32)
    conf = np.zeros((200, 2), dtype=np.float32)
    with pytest.raises(ValueError):
        facedec.decode_yunet(loc, conf, None)


def test_wrong_anchor_count_raises():
    loc = np.zeros((10, 4), dtype=np.float32)
    conf = np.zeros((10, 2), dtype=np.float32)
    with pytest.raises(ValueError):
        facedec.decode_yunet(loc, conf, None)


# --- the point of the lane: anchors cached + wall-clock guard ---------------

def test_anchor_grid_built_at_most_once_for_same_size(monkeypatch):
    calls = []
    real = facedec.anchor_grid

    def counting(*a, **k):
        calls.append(1)
        return real(*a, **k)

    monkeypatch.setattr(facedec, "anchor_grid", counting)
    np_rng = np.random.default_rng(2)
    loc, conf = _random_outputs(np_rng, fg_count=2)
    for _ in range(3):
        facedec.decode_yunet(loc, conf, None)
    assert len(calls) <= 1, f"anchor grid rebuilt {len(calls)}x"


def test_decode_wall_clock_guard():
    """Pre-P1 measured 14.2 ms/call at 8400 anchors; the vectorized path
    measured 2.2 ms. Guard at 6 ms — generous for a loaded box, still
    fails the old implementation by >2x."""
    np_rng = np.random.default_rng(4)
    loc, conf = _random_outputs(np_rng, fg_count=20)
    facedec.decode_yunet(loc, conf, None)  # warm
    n = 300
    t0 = time.perf_counter()
    for _ in range(n):
        facedec.decode_yunet(loc, conf, None)
    dt = (time.perf_counter() - t0) / n
    assert dt < 0.006, f"decode_yunet took {dt*1000:.2f} ms/call (> 6 ms)"
