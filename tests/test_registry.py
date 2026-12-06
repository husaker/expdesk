"""Stage 1: an in-memory registry of experiments, built from strings, lists, sets and dictionaries."""

import pytest
from abkit.srm import srm_test

from expdesk.registry import (
    KNOWN_METRICS,
    equal_shares,
    normalize_name,
    register,
    srm_inputs,
    summary,
    validate_metrics,
    validate_shares,
)

HALVES = {"control": 0.5, "treatment": 0.5}
THREE_ARMS = {"control": 0.8, "new-button": 0.1, "new-layout": 0.1}


# ---------------------------------------------------------------- names


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("jan-test", "jan-test"),
        ("  Jan-Test \n", "jan-test"),
        ("CHECKOUT2", "checkout2"),
        ("abc", "abc"),
    ],
)
def test_a_name_is_stripped_and_lower_cased(given, expected):
    assert normalize_name(given) == expected


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "  ",
        "ab",
        "a" * 41,
        "2fast",
        "-jan",
        "jan-",
        "jan test",
        "jan_test",
        "тест-один",
        "jan.test",
    ],
    ids=[
        "empty",
        "blank",
        "too short",
        "too long",
        "digit first",
        "hyphen first",
        "hyphen last",
        "space",
        "underscore",
        "not ascii",
        "dot",
    ],
)
def test_a_badly_formed_name_is_a_value_error_that_quotes_it(bad):
    with pytest.raises(ValueError, match="name") as caught:
        normalize_name(bad)
    assert repr(bad) in str(caught.value)


def test_forty_characters_is_still_a_name():
    assert normalize_name("a" * 40) == "a" * 40


@pytest.mark.parametrize("not_a_string", [None, 7, ["jan-test"]])
def test_a_name_that_is_not_a_string_is_a_type_error(not_a_string):
    with pytest.raises(TypeError, match="string"):
        normalize_name(not_a_string)


# ---------------------------------------------------------------- shares


def test_equal_shares_splits_one_evenly_in_the_order_given():
    shares = equal_shares(["control", "treatment", "holdout", "pilot"])
    assert shares == {
        "control": 0.25,
        "treatment": 0.25,
        "holdout": 0.25,
        "pilot": 0.25,
    }
    assert list(shares) == ["control", "treatment", "holdout", "pilot"]


def test_the_sum_is_compared_with_a_tolerance_of_one_in_a_billion():
    # shares computed elsewhere rarely add up to exactly 1.0; a difference below 1e-9 is rounding, not a mistake
    validate_shares({"control": 0.5, "treatment": 0.5 + 1e-12})
    validate_shares(equal_shares(["control", "b-arm", "c-arm"]))
    with pytest.raises(ValueError, match="add up to 1"):
        validate_shares({"control": 0.5, "treatment": 0.5 + 1e-6})


@pytest.mark.parametrize(
    "variants", [[], ["control"], ["control", "treatment", "control"]]
)
def test_equal_shares_needs_two_or_more_different_variants(variants):
    with pytest.raises(ValueError, match="variant"):
        equal_shares(variants)


@pytest.mark.parametrize(
    "shares", [HALVES, THREE_ARMS, {"control": 0.1, "treatment": 0.2, "holdout": 0.7}]
)
def test_valid_shares_pass_and_nothing_is_returned(shares):
    assert validate_shares(shares) is None


@pytest.mark.parametrize(
    ("shares", "message"),
    [
        ({}, "two variants"),
        ({"control": 1.0}, "two variants"),
        ({"a-arm": 0.5, "b-arm": 0.5}, "control"),
        ({"control": 0.5, "Treatment": 0.5}, "Treatment"),
        ({"control": 0.5, "new button": 0.5}, "new button"),
        ({"control": 0.5, "treatment": 0.6}, "add up to 1"),
        ({"control": 0.5, "treatment": 0.4}, "add up to 1"),
        ({"control": 1.0, "treatment": 0.0}, "between 0 and 1"),
        ({"control": 1.2, "treatment": -0.2}, "between 0 and 1"),
        ({"control": 0.5, "treatment": float("nan")}, "between 0 and 1"),
    ],
)
def test_invalid_shares_are_value_errors_that_say_what_is_wrong(shares, message):
    with pytest.raises(ValueError, match=message):
        validate_shares(shares)


@pytest.mark.parametrize("share", ["0.5", None, True])
def test_a_share_that_is_not_a_number_is_a_type_error_naming_the_variant(share):
    with pytest.raises(TypeError, match="treatment"):
        validate_shares({"control": 0.5, "treatment": share})


# ---------------------------------------------------------------- metrics


def test_the_known_metrics_are_the_seven_columns_of_the_user_month_table():
    assert KNOWN_METRICS == {
        "n_sessions",
        "n_events",
        "n_views",
        "n_carts",
        "n_purchases",
        "revenue",
        "converted",
    }
    assert isinstance(KNOWN_METRICS, frozenset)


def test_metrics_come_back_as_a_tuple_in_the_order_given():
    assert validate_metrics(["revenue", "converted", "n_views"]) == (
        "revenue",
        "converted",
        "n_views",
    )


@pytest.mark.parametrize(
    ("metrics", "message"),
    [
        ([], "at least one"),
        (["revenue", "profit", "clicks"], r"\['clicks', 'profit'\]"),
        (["revenue", "revenue"], "repeat"),
    ],
)
def test_bad_metrics_are_value_errors(metrics, message):
    with pytest.raises(ValueError, match=message):
        validate_metrics(metrics)


# ---------------------------------------------------------------- the registry


def test_register_stores_the_experiment_under_its_normalized_name_and_returns_it():
    registry = {}
    assert (
        register(registry, " Jan-Test ", HALVES, ["converted", "revenue"]) == "jan-test"
    )
    assert registry == {"jan-test": (HALVES, ("converted", "revenue"))}


def test_the_registry_keeps_its_own_copy_of_the_shares():
    registry = {}
    shares = dict(HALVES)
    register(registry, "jan-test", shares, ["converted"])
    shares["treatment"] = 0.9
    assert registry["jan-test"][0] == HALVES


def test_the_same_name_cannot_be_registered_twice_even_in_another_case():
    registry = {}
    register(registry, "jan-test", HALVES, ["converted"])
    with pytest.raises(ValueError, match="already registered"):
        register(registry, "JAN-TEST", THREE_ARMS, ["revenue"])
    assert registry["jan-test"][0] == HALVES


@pytest.mark.parametrize(
    ("name", "shares", "metrics"),
    [
        ("x", HALVES, ["converted"]),
        ("jan-test", {"control": 0.5, "treatment": 0.6}, ["converted"]),
        ("jan-test", HALVES, ["profit"]),
    ],
    ids=["bad name", "bad shares", "bad metrics"],
)
def test_nothing_is_stored_when_any_part_is_invalid(name, shares, metrics):
    registry = {}
    with pytest.raises(ValueError):
        register(registry, name, shares, metrics)
    assert registry == {}


# ---------------------------------------------------------------- the summary


def test_summary_of_a_two_variant_experiment():
    registry = {}
    register(registry, "jan-test", HALVES, ["converted", "revenue"])
    assert summary(registry, "jan-test") == (
        "jan-test: 2 variants, 2 metrics\n"
        "  control     50.0%\n"
        "  treatment   50.0%\n"
        "metrics: converted, revenue"
    )


def test_summary_pads_names_to_the_longest_and_keeps_the_order_of_the_shares():
    registry = {}
    register(registry, "three-arms", THREE_ARMS, ["n_views"])
    assert summary(registry, " Three-Arms ") == (
        "three-arms: 3 variants, 1 metrics\n"
        "  control      80.0%\n"
        "  new-button   10.0%\n"
        "  new-layout   10.0%\n"
        "metrics: n_views"
    )


def test_summary_rounds_shares_to_one_decimal():
    registry = {}
    register(
        registry, "thirds", equal_shares(["control", "b-arm", "c-arm"]), ["revenue"]
    )
    assert "  control   33.3%\n" in summary(registry, "thirds")


def test_summary_of_an_unknown_experiment_is_a_key_error_listing_the_known_ones():
    registry = {}
    register(registry, "jan-test", HALVES, ["converted"])
    with pytest.raises(KeyError, match="feb-test") as caught:
        summary(registry, "feb-test")
    assert "jan-test" in str(caught.value)


# ---------------------------------------------------------------- handing counts to abkit


def test_counts_are_lined_up_with_the_shares_whatever_order_they_arrive_in():
    counts = {"new-layout": 1_010, "control": 8_000, "new-button": 990}
    assert srm_inputs(THREE_ARMS, counts) == ((8_000, 990, 1_010), (0.8, 0.1, 0.1))


def test_the_result_goes_straight_into_abkit():
    observed, designed = srm_inputs(HALVES, {"treatment": 49_600, "control": 50_400})
    assert srm_test(observed, designed).p_value == pytest.approx(0.0114, abs=0.0001)


@pytest.mark.parametrize(
    ("counts", "message"),
    [
        ({"control": 10}, "missing.*treatment"),
        ({"control": 10, "treatment": 9, "holdout": 3}, "extra.*holdout"),
    ],
)
def test_counts_for_other_variants_than_the_design_are_a_value_error(counts, message):
    with pytest.raises(ValueError, match=message):
        srm_inputs(HALVES, counts)
