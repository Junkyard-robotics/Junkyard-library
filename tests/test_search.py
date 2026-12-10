"""The search, second pass: how a need is read, how well a result matches, and
shape distances that keep the phases of a motion."""

from __future__ import annotations

import numpy as np
import pytest

from junkyard.api import Library
from junkyard.kin import signature as sig
from junkyard.search import stem

from .conftest import REPO


@pytest.fixture(scope="module")
def library():
    return Library(REPO)


def ids(answer, n=3):
    return [r["id"] for r in answer["results"][:n]]


# -- reading a need ------------------------------------------------------------


def test_stemmer_joins_word_forms_and_keeps_short_stems():
    assert stem("rotation") == stem("rotate") == stem("rotating")
    assert stem("translation") == stem("translate")
    assert stem("stopping") == stem("stop")
    assert stem("move") == stem("moving") == stem("moved") and stem("boxes") == stem("box")
    assert [stem(w) for w in ("speed", "spring", "string", "need")] == [
        "speed", "spring", "string", "need",
    ]  # fmt: skip


def test_a_motion_conversion_is_read_as_input_and_output(library):
    answer = library.search_mechanisms("turn rotation into a straight push", limit=5)
    assert answer["resolution"]["motions"] == {"input": ["rotation"], "output": ["straight"]}
    for hit in answer["results"][:3]:
        assert hit["input_motion"].startswith("rotary") and hit["output_motion"].startswith(
            "linear"
        )
    # Said the other way round, the sides swap.
    back = library.search_mechanisms("convert a straight push into rotation")
    assert back["resolution"]["motions"] == {"input": ["straight"], "output": ["rotation"]}
    # Word forms do not matter, and "from" names the input.
    assert library.search_mechanisms("pushes into rotations")["resolution"]["motions"] == {
        "input": ["straight"], "output": ["rotation"],
    }  # fmt: skip
    got = library.search_mechanisms("get rotation from a linear push")["resolution"]["motions"]
    assert got == {"input": ["straight"], "output": ["rotation"]}
    lifted = library.search_mechanisms("lift a rod from a shaft that keeps turning")
    assert lifted["resolution"]["motions"] == {"input": ["continuous_rotation"]}


def test_words_written_apart_meet_a_name_written_together(library):
    assert ids(library.search_mechanisms("contra-parallelogram"), 1) == [
        "linkage.antiparallelogram"
    ]


def test_an_exact_name_beats_a_name_that_only_contains_the_word(library):
    assert ids(library.search_mechanisms("hinge"), 1) == ["linkage.pin_joint"]


def test_a_single_common_word_no_longer_outweighs_the_need(library):
    # 'transmission' names the function 'transmit', held by dozens of linkages;
    # it must not push the chain drive out of the first three.
    answer = library.search_mechanisms("bicycle style chain transmission")
    assert "flexible_drive.chain_drive" in ids(answer)


# -- how well a result matches -------------------------------------------------


def test_a_need_outside_the_library_is_marked_weak_with_a_note(library):
    for need in ("make tea", "charge a phone battery wirelessly", "compile python code faster"):
        answer = library.search_mechanisms(need)
        assert all(r["match"] == "weak" for r in answer["results"]), need
        assert "note" in answer, need


def test_a_plain_need_inside_the_library_is_matched_strongly(library):
    answer = library.search_mechanisms("Geneva drive")
    assert answer["results"][0]["id"] == "cam_intermittent.geneva_drive"
    assert answer["results"][0]["match"] == "strong" and "note" not in answer
    assert 0 <= answer["results"][0]["match_percent"] <= 100


def test_filters_alone_give_no_match_label(library):
    answer = library.search_mechanisms("", family="gear", limit=3)
    assert all(r["match"] is None for r in answer["results"])


# -- shape distances -----------------------------------------------------------

T = np.linspace(0, 2 * np.pi, 90, endpoint=False)
#: A closed curve with no symmetry, so backwards and mirrored can be told apart.
CURVE = np.c_[
    np.cos(T) + 0.3 * np.cos(2 * T + 0.7) + 0.1 * np.sin(3 * T),
    0.6 * np.sin(T) + 0.2 * np.sin(3 * T + 0.4) + 0.15 * np.cos(2 * T),
]


def _turned(p, angle=1.1, scale=4.0, shift=(3.0, -2.0), roll=17):
    c, s = np.cos(angle), np.sin(angle)
    return np.roll(scale * p @ np.array([[c, -s], [s, c]]).T + shift, roll, axis=0)


@pytest.mark.parametrize(
    ("change", "reversed_", "mirrored"),
    [
        (lambda p: _turned(p), False, False),
        (lambda p: p[::-1], True, False),
        (lambda p: p * [-1, 1], False, True),
        (lambda p: (p * [1, -1])[::-1], True, True),
    ],
)
def test_path_distance_ignores_placement_and_says_which_flip(change, reversed_, mirrored):
    distance, how = sig.path_distance(
        sig.path_descriptor(change(CURVE)), sig.path_descriptor(CURVE)
    )
    assert distance < 0.01
    assert how == {"reversed": reversed_, "mirrored": mirrored}


def test_path_distance_keeps_phases_so_different_shapes_differ():
    circle = np.c_[np.cos(T), np.sin(T)]
    square = np.array([[0, 0], [1, 0], [1, 1], [0, 1]])
    d = lambda a, b: sig.path_distance(sig.path_descriptor(a), sig.path_descriptor(b))[0]  # noqa: E731
    assert d(circle, np.c_[np.cos(T), 0.95 * np.sin(T)]) < 0.05
    assert 0.05 < d(circle, square) < 0.15
    assert d(circle, np.c_[np.cos(T), 0.6 * np.sin(T)]) > 0.15
    assert d(CURVE, circle) > 0.2


def test_profile_distance_ignores_start_direction_and_sign():
    t = np.linspace(0, 2 * np.pi, 120, endpoint=False)
    rise_dwell_return = np.where(t < 2, t, np.where(t < 4, 2.0, 2 - (t - 4) * 0.9))
    base = sig.profile_descriptor(rise_dwell_return)
    for values, flags in (
        (np.roll(rise_dwell_return, 31), {"reversed": False, "inverted": False}),
        (rise_dwell_return[::-1], {"reversed": True, "inverted": False}),
        (5 - 2 * rise_dwell_return, {"reversed": False, "inverted": True}),
    ):
        distance, how = sig.profile_distance(sig.profile_descriptor(values), base)
        assert distance < 0.01 and how == flags
    assert sig.profile_distance(sig.profile_descriptor(np.sin(t)), base)[0] > 0.15


def test_open_and_closed_paths_are_told_apart():
    arc = np.c_[np.cos(np.linspace(0, 1.2, 30)), np.sin(np.linspace(0, 1.2, 30))]
    assert sig.is_open(arc) and sig.is_open(np.array([[0, 0], [1, 0], [2, 0]]))
    assert not sig.is_open(CURVE) and not sig.is_open(np.array([[0, 0], [1, 0], [1, 1], [0, 1]]))
    there = sig.there_and_back(arc)
    assert len(there) == 2 * len(arc) - 2 and np.allclose(there[len(arc)], arc[-2])


# -- search by motion ------------------------------------------------------------


def test_a_path_drawn_backwards_and_mirrored_finds_the_same_mechanism(library):
    run = library.simulate_mechanism("linkage.jansen_leg", trajectory=True)
    foot = np.asarray(next(iter(run["trajectory"]["traces"].values())))
    for drawn in (foot, foot[::-1], foot * [-1, 1]):
        answer = library.search_by_motion(path=drawn.tolist(), limit=1)
        assert answer["results"][0]["id"] == "linkage.jansen_leg"
        assert answer["results"][0]["distance"] < 0.01
    assert library.search_by_motion(path=(foot * [-1, 1]).tolist(), limit=1)["results"][0][
        "mirrored"
    ]


def test_an_open_stroke_is_read_as_swept_there_and_back(library):
    arc = [[np.cos(a), np.sin(a)] for a in np.linspace(0, 1.0, 20)]
    answer = library.search_by_motion(path=arc, limit=3)
    assert answer["resolution"]["path_read_as"] == "open, swept there and back"
    assert answer["results"][0]["distance"] < 0.05
    closed = library.search_by_motion(path=arc, closed=True, limit=1)
    assert closed["resolution"]["path_read_as"] == "closed"
    assert closed["results"][0]["distance"] > answer["results"][0]["distance"]


def test_like_finds_other_mechanisms_with_the_same_motion(library):
    answer = library.search_by_motion(like="linkage.jansen_leg", limit=5)
    assert answer["resolution"]["like"] == "linkage.jansen_leg"
    assert "linkage.jansen_leg" not in ids(answer, 5)
    assert all("like_matched" in r for r in answer["results"])
    assert library.search_by_motion(like="linkage.nothing")["error"]["code"] == "unknown_mechanism"
    both = library.search_by_motion(like="linkage.jansen_leg", path=[[0, 0], [1, 0], [0, 1]])
    assert both["error"]["code"] == "bad_request"


def test_a_search_by_motion_types_alone_has_no_distance(library):
    answer = library.search_by_motion(input_motion="rotary_continuous", limit=3)
    assert all(r["distance"] is None for r in answer["results"])


def test_a_flat_profile_or_a_point_is_a_bad_request(library):
    assert library.search_by_motion(profile=[1, 1, 1, 1])["error"]["code"] == "bad_request"
    assert library.search_by_motion(path=[[1, 1], [1, 1], [1, 1]])["error"]["code"] == "bad_request"
