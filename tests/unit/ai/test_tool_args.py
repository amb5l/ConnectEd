"""parseToolArgs: a model's arguments are checked before a tool sees them."""

import json

from ConnectEd.ai.tools.items import _point
from ConnectEd.ai.tools.utils import MAX_ARRAY_ITEMS, MAX_STRING_CHARS, parseToolArgs

PARAMETERS = {
    "type"       : "object",
    "properties" : {
        "view"   : {"type" : "string"},
        "x"      : {"type" : "number"},
        "count"  : {"type" : "integer"},
        "closed" : {"type" : "boolean"},
        "items"  : {"type" : "array"},
        "props"  : {"type" : "object"},
        "edge"   : {"type" : "string", "enum" : ["left", "right"]},
    },
    "required"   : ["view"],
}


def _error(arguments) -> str:
    values, err = parseToolArgs(arguments, PARAMETERS)
    assert values is None and err is not None
    result = json.loads(err)
    assert result["ok"] is False
    return result["error"]


def test_valid_arguments_pass_and_numbers_become_floats() -> None:
    values, err = parseToolArgs(
        {"view" : "view:1", "x" : 3, "count" : 2, "closed" : True, "edge" : "left"},
        PARAMETERS,
    )
    assert err is None
    assert values == {"view" : "view:1", "x" : 3.0, "count" : 2, "closed" : True, "edge" : "left"}
    assert isinstance(values["x"], float)


def test_null_or_empty_optional_counts_as_not_given() -> None:
    values, err = parseToolArgs({"view" : "view:1", "x" : None, "edge" : ""}, PARAMETERS)
    assert err is None
    assert values == {"view" : "view:1"}


def test_missing_required_argument() -> None:
    assert _error({}) == "view is required"
    assert _error({"view" : ""}) == "view is required"


def test_unknown_argument_lists_the_known_ones() -> None:
    error = _error({"view" : "view:1", "veiw" : "x"})
    assert "'veiw'" in error and "view, x, count" in error


def test_wrong_types_are_named() -> None:
    assert _error({"view" : 1}) == "view must be a string"
    assert _error({"view" : "v", "x" : "3"}) == "x must be a number"
    assert _error({"view" : "v", "x" : True}) == "x must be a number"
    assert _error({"view" : "v", "count" : 1.5}) == "count must be an integer"
    assert _error({"view" : "v", "closed" : "yes"}) == "closed must be true or false"
    assert _error({"view" : "v", "items" : {}}) == "items must be an array"
    assert _error({"view" : "v", "props" : []}) == "props must be an object"


def test_enum_is_enforced() -> None:
    assert _error({"view" : "v", "edge" : "top"}) == "edge must be one of: left, right"


def test_arguments_must_be_an_object() -> None:
    assert _error([1, 2]) == "Arguments must be an object"


def test_size_limits() -> None:
    assert "longer than" in _error({"view" : "v" * (MAX_STRING_CHARS + 1)})
    assert "more than" in _error({"view" : "v", "items" : [0] * (MAX_ARRAY_ITEMS + 1)})


def test_numbers_must_be_finite() -> None:
    """JSON can carry infinity, as 1e999 (review December #69)."""
    for text in ("1e999", "-1e999", "NaN", "1" + "0" * 400):
        arguments = json.loads(f'{{"view" : "view:1", "x" : {text}}}')
        assert _error(arguments) == "x must be a finite number"


def test_points_must_be_finite() -> None:
    for text in ("1e999", "NaN", "1" + "0" * 400):
        point, err = _point(json.loads(f'{{"x" : 0, "y" : {text}}}'), "points[0]")
        assert point is None
        assert err == "points[0] needs finite x and y"
