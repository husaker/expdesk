import math
import re

KNOWN_METRICS = frozenset(
    [
        "n_sessions",
        "n_events",
        "n_views",
        "n_carts",
        "n_purchases",
        "revenue",
        "converted",
    ]
)
Shares = dict[str, float]
Registry = dict[str, tuple[Shares, tuple[str, ...]]]


def normalize_name(name: str) -> str:
    """function that returns the name in lowercase"""

    if not isinstance(name, str):
        raise TypeError("name must be a string")

    norm_name = name.lower().strip()

    _PATTERN = re.compile(r"[A-Za-z][A-Za-z0-9-]{1,38}[A-Za-z0-9]")
    if _PATTERN.fullmatch(norm_name) is None:
        raise ValueError(f"name {name!r} must not contain any special characters")
    return norm_name


def equal_shares(variants: list[str]) -> Shares:
    """A dictionary giving each variant the share 1/n in the order given"""
    length = len(set(variants))
    if length < 2:
        raise ValueError(f"there should be two or more unique variant in {variants!r}")
    if len(variants) != length:
        raise ValueError(f"there are duplicate variant in {variants!r}")

    Shares = {}
    for var in variants:
        Shares[var] = 1 / length

    return Shares


def validate_shares(shares: Shares) -> None:
    """Raise unless the shares describe a valid design."""
    if len(shares) < 2:
        raise ValueError("an experiment needs at least two variants")
    if "control" not in shares:
        raise ValueError("no control group in shares")
    total_shares = 0.0

    for group, share in shares.items():
        if not (isinstance(share, (int, float)) and not isinstance(share, bool)):
            raise TypeError(f"{group} does not have a valid share: {share!r}")
        if not 0 < share < 1:
            raise ValueError("shares should be between 0 and 1")
        if group != normalize_name(group):
            raise ValueError(f"{group} is not cleaned")

        total_shares += share

    if not math.isclose(total_shares, 1, abs_tol=1e-9):
        raise ValueError("shares should add up to 1")


def validate_metrics(metrics: list[str]) -> tuple[str, ...]:
    """returns the metrics in a tuple in the given order"""
    if len(metrics) < 1:
        raise ValueError("an experiment needs at least one metric")
    if len(metrics) != len(set(metrics)):
        raise ValueError(f"there is repeat metric in {metrics!r}")
    not_known_metrics = []

    for metric in metrics:
        if metric not in KNOWN_METRICS:
            not_known_metrics.append(metric)

    if len(not_known_metrics) > 0:
        raise ValueError(f"{sorted(not_known_metrics)!r} are not valid metrics")

    return tuple(metrics)


def register(registry: Registry, name: str, shares: Shares, metrics: list[str]) -> str:
    """register the experiment with the registry"""

    key = normalize_name(name)
    if key in registry:
        raise ValueError(f"experiment {name!r} already registered")

    validate_shares(shares)
    value = validate_metrics(metrics)

    registry[key] = (dict(shares), value)

    return key


def summary(registry: Registry, name: str) -> str:
    """summarize the experiment from the registry"""
    name_norm = normalize_name(name)
    if name_norm not in registry:
        raise KeyError(f"experiment {name!r} not registered in {sorted(registry)}")

    widht = max(len(g) for g in registry[name_norm][0])
    variants = len(registry[name_norm][0])
    metrics = len(registry[name_norm][1])
    string = f"{name_norm}: {variants} variants, {metrics} metrics\n"
    for group, share in registry[name_norm][0].items():
        string += f"  {group:<{widht}}  {share:6.1%}\n"

    string += f"metrics: {', '.join(registry[name_norm][1])}"
    return string


def srm_inputs(
    shares: Shares, counts: dict[str, int]
) -> tuple[tuple[int, ...], tuple[float, ...]]:
    """Lines observed user counts up with the design, both in the order of shares"""

    share = []
    count = []
    all_groups = sorted(shares.keys() | counts.keys())
    missing = []
    extra = []
    for group in all_groups:
        if group not in counts:
            missing.append(group)
        if group not in shares:
            extra.append(group)

    if missing:
        raise ValueError(f"missing {sorted(missing)} groups from counts")

    if extra:
        raise ValueError(f"extra {sorted(extra)} groups from shares")

    for group in shares:
        share.append(shares[group])
        count.append(counts[group])

    return tuple(count), tuple(share)