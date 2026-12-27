"""Every port and generic of an interface list is read (review December
#72, #73)."""

import pytest

from io import StringIO

from ConnectEd.hdl.vhdl import VhdlDocument, VhdlEntity


def _entity(ports : str = "", generics : str = "") -> VhdlEntity:
    text = "entity e is\n"
    if generics:
        text += f"generic (\n{generics}\n);\n"
    if ports:
        text += f"port (\n{ports}\n);\n"
    doc = VhdlDocument.fromStream(StringIO(text + "end entity e;\n"))
    assert len(doc.entities) == 1, "the entity was dropped"
    return doc.entities[0]


def _ports(text : str) -> list[tuple[str, str, str, str]]:
    return [(p.name, p.mode, p.datatype, p.default) for p in _entity(text).ports]


def test_each_name_in_a_list_is_a_port() -> None:
    assert _ports("clk, rst : in std_logic;\na, b, c : out bit := '0'") == [
        ("clk", "in",  "std_logic", ""),
        ("rst", "in",  "std_logic", ""),
        ("a",   "out", "bit",       "'0'"),
        ("b",   "out", "bit",       "'0'"),
        ("c",   "out", "bit",       "'0'"),
    ]


def test_each_name_in_a_list_is_a_generic() -> None:
    generics = _entity(generics="W, D : positive := 8;\nconstant N : natural").generics
    assert [(g.name, g.datatype, g.default) for g in generics] == [
        ("W", "positive", "8"), ("D", "positive", "8"), ("N", "natural", ""),
    ]


def test_names_in_a_list_stay_in_one_group() -> None:
    entity = _entity("clk, rst : in bit;\n\nd, q : out bit")
    assert [[p.name for p in g.ports] for g in entity.port_groups] \
        == [["clk", "rst"], ["d", "q"]]


@pytest.mark.parametrize("text, expected", [
    ("a : bit",                     ("a", "in",   "bit", "")),
    ("a : bit := '1'",              ("a", "in",   "bit", "'1'")),
    ("signal a : bit",              ("a", "in",   "bit", "")),
    ("signal a : out bit",          ("a", "out",  "bit", "")),
    ("a : view master of bus_t",    ("a", "view", "master of bus_t", "")),
    ("a : view (master) of bus_a",  ("a", "view", "(master) of bus_a", "")),
])
def test_optional_parts_of_a_port(
    text     : str,
    expected : tuple[str, str, str, str],
) -> None:
    """A port with no mode is an input, as the language says."""
    assert _ports(text + ";\nz : out bit") == [expected, ("z", "out", "bit", "")]


def test_components_read_the_same_way() -> None:
    doc = VhdlDocument.fromStream(StringIO(
        "package p is\ncomponent c is\ngeneric (W, D : natural);\n"
        "port (clk, rst : bit);\nend component;\nend package;\n"
    ))
    component = doc.packages[0].components[0]
    assert [g.name for g in component.generics] == ["W", "D"]
    assert [(p.name, p.mode) for p in component.ports] == [("clk", "in"), ("rst", "in")]
