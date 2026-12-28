"""The diagram editing tools, run against a real DiagramScene."""

import json
import logging
import sys
import pytest

from typing          import Any
from collections.abc import Callable, Iterator

from PyQt6.QtCore import QByteArray, QXmlStreamWriter

from ConnectEd.app import ConnectEdApp

from ConnectEd.ai.refs       import RefRegistry
from ConnectEd.ai.tools      import callTool
from ConnectEd.core.session  import Session
from ConnectEd.core.settings import Settings

from ConnectEd.widgets.graphics.items.block_pin import BlockPinItem
from ConnectEd.widgets.graphics.items.port      import PortItem
from ConnectEd.widgets.graphics.scenes.diagram  import DiagramScene

VIEW = "view:1"

Call = Callable[..., dict[str, Any]]


@pytest.fixture
def scene(_connect_ed_app_instance : ConnectEdApp, monkeypatch) -> Iterator[DiagramScene]:
    app = _connect_ed_app_instance
    app.setSettings(Settings())
    app.setLogger(logging.getLogger("test"))
    app.setSession(Session())
    scene = DiagramScene(fresh=False)
    monkeypatch.setattr(
        "ConnectEd.ai.tools.private._sceneFromViewRef",
        lambda registry, view : (scene, None),
    )
    yield scene
    # Freeing a scene whose undo stack holds commands aborts the process.
    scene.undo_stack.clear()


@pytest.fixture
def qt_errors() -> Iterator[list[BaseException]]:
    """Exceptions raised inside Qt callbacks, which PyQt would otherwise hide."""
    caught   : list[BaseException] = []
    previous = sys.excepthook
    sys.excepthook = lambda type_, value, tb : caught.append(value)
    try:
        yield caught
    finally:
        sys.excepthook = previous


@pytest.fixture
def call(scene : DiagramScene) -> Call:
    registry = RefRegistry()

    def call(tool_ : str, **arguments : Any) -> dict[str, Any]:
        arguments.setdefault("view", VIEW)
        return json.loads(callTool(tool_, None, registry, arguments))  # type: ignore[arg-type]
    return call


def _ok(result : dict[str, Any]) -> dict[str, Any]:
    assert result["ok"] is True, result
    return result


def _nand(call : Call) -> dict[str, dict[str, Any]]:
    """Ports a, b and y wired through a NAND gate."""
    a    = _ok(call("add_port", name="a", direction="in",  x=100, y=100))
    b    = _ok(call("add_port", name="b", direction="in",  x=100, y=140))
    y    = _ok(call("add_port", name="y", direction="out", x=500, y=120))
    gate = _ok(call("add_gate", function="and", inputs=2, inverted=True, x=300, y=120))
    pins = sorted(
        gate["pins"],
        key = lambda pin : (pin["connection_point"]["x"], pin["connection_point"]["y"]),
    )
    for source, target in ((a, pins[0]), (b, pins[1]), (pins[2], y)):
        start, end = source["connection_point"], target["connection_point"]
        middle     = (start["x"] + end["x"]) / 2 // 10 * 10
        points : list[dict[str, Any]] = [{"item" : source["ref"]}]
        if start["y"] != end["y"]:
            points += [{"x" : middle, "y" : start["y"]}, {"x" : middle, "y" : end["y"]}]
        points.append({"item" : target["ref"]})
        _ok(call("add_wire", points=points))
    return {"a" : a, "b" : b, "y" : y, "gate" : gate}


def test_wiring_by_pin_refs_makes_three_nets(call : Call) -> None:
    _nand(call)
    nets = _ok(call("get_netlist"))["nets"]
    assert {net["name"] for net in nets} >= {"a", "b", "y"}
    for net in nets:
        if net["name"] in ("a", "b", "y"):
            assert len(net["connections"]) == 2, net


def test_net_label_names_the_wire_it_sits_on(call : Call) -> None:
    _ok(call("add_wire", points=[{"x" : 100, "y" : 300}, {"x" : 300, "y" : 300}]))
    label = _ok(call("add_net_label", name="clk", x=200, y=300))
    nets  = _ok(call("get_netlist"))["nets"]
    assert [net["name"] for net in nets if label["ref"] in net["labels"]] == ["clk"]


def test_every_shape_tool_adds_one_undoable_item(call : Call, scene : DiagramScene) -> None:
    shapes = [
        ("add_line",      {"x1" : 0, "y1" : 0, "x2" : 50, "y2" : 0}),
        ("add_rectangle", {"left" : 0, "top" : 20, "width" : 40, "height" : 20}),
        ("add_ellipse",   {"left" : 0, "top" : 60, "width" : 40, "height" : 20}),
        ("add_polyline",  {"points" : [{"x" : 0, "y" : 100}, {"x" : 30, "y" : 100}, {"x" : 30, "y" : 130}]}),
        ("add_tap",       {"x" : 200, "y" : 200, "suffix" : "[3]"}),
    ]
    for count, (tool, arguments) in enumerate(shapes, start=1):
        result = _ok(call(tool, **arguments))
        assert result["ref"].startswith("item:")
        assert scene.undo_stack.count() == count, tool
    refs = [row["ref"] for row in _ok(call("get_items"))["items"]]
    assert len(refs) == len(shapes)


def test_polyline_is_drawn_where_asked(call : Call) -> None:
    points = [{"x" : 600, "y" : 150}, {"x" : 650, "y" : 150}, {"x" : 650, "y" : 200}]
    line   = _ok(call("add_polyline", points=points))
    bounds = line["bounds"]
    assert bounds["left"] <= 600 <= bounds["left"] + 5
    assert bounds["top"]  <= 150 <= bounds["top"] + 5


def test_set_properties_changes_and_validates(call : Call) -> None:
    port = _ok(call("add_port", name="a", direction="in", x=100, y=100))
    _ok(call("set_properties", items=[port["ref"]], properties={"Name" : "enable"}))
    details = _ok(call("get_item_details", items=[port["ref"]]))["items"][0]
    assert details["properties"]["Name"] == "enable"
    bad = call("set_properties", items=[port["ref"]], properties={"Dir" : "sideways"})
    assert bad["ok"] is False


def test_custom_property_is_added_then_deleted(call : Call) -> None:
    port = _ok(call("add_port", name="a", direction="in", x=100, y=100))
    _ok(call("set_properties", items=[port["ref"]], properties={"Vendor" : "acme"}))
    details = _ok(call("get_item_details", items=[port["ref"]]))["items"][0]
    assert details["properties"]["Vendor"] == "acme"
    _ok(call("delete_properties", item=port["ref"], names=["Vendor"]))
    details = _ok(call("get_item_details", items=[port["ref"]]))["items"][0]
    assert "Vendor" not in details["properties"]


def test_move_then_undo_restores_the_position(call : Call) -> None:
    port   = _ok(call("add_port", name="a", direction="in", x=100, y=100))
    before = _ok(call("get_item_details", items=[port["ref"]]))["items"][0]["bounds"]
    _ok(call("move_items", items=[port["ref"]], dx=40, dy=20))
    moved  = _ok(call("get_item_details", items=[port["ref"]]))["items"][0]["bounds"]
    assert (moved["left"], moved["top"]) == (before["left"] + 40, before["top"] + 20)
    _ok(call("undo"))
    after  = _ok(call("get_item_details", items=[port["ref"]]))["items"][0]["bounds"]
    assert after == before


def _netConnections(call : Call) -> dict[str, int]:
    return {
        net["name"] : len(net["connections"])
        for net in _ok(call("get_netlist"))["nets"]
    }


def test_rotating_a_wired_circuit_about_a_point_keeps_it_wired(
    call      : Call,
    qt_errors : list[BaseException],
) -> None:
    items  = _nand(call)
    before = _netConnections(call)
    assert {name : before[name] for name in "aby"} == {"a" : 2, "b" : 2, "y" : 2}
    wires = [wire["ref"] for wire in _ok(call("get_wires"))["wires"]]
    assert wires, "the circuit is wired"
    everything = [row["ref"] for row in _ok(call("get_items"))["items"]] + wires

    # in place: a wire has nowhere to turn
    refused = call("rotate_items", items=everything, direction="cw")
    assert refused["ok"] is False and "about" in refused["error"]
    assert _netConnections(call) == before

    about = {"x" : 300, "y" : 120}
    place = _ok(call("get_item_details", items=[items["a"]["ref"]]))["items"][0]["bounds"]
    _ok(call("rotate_items", items=everything, direction="cw", about=about))
    assert _netConnections(call) == before, "the same nets, still connected"
    moved = _ok(call("get_item_details", items=[items["a"]["ref"]]))["items"][0]["bounds"]
    assert moved != place

    _ok(call("undo"))
    assert _netConnections(call) == before
    after = _ok(call("get_item_details", items=[items["a"]["ref"]]))["items"][0]["bounds"]
    assert after == place, "one undo step"
    assert qt_errors == []


def _wireEnds(call : Call) -> list[Any]:
    return sorted(
        [{k : v for k, v in wire.items() if k != "ref"} for wire in _ok(call("get_wires"))["wires"]], key=str
    )


def test_rotating_a_wired_gate_in_place_detaches_the_pins_that_move(
    call      : Call,
    qt_errors : list[BaseException],
) -> None:
    """Review §3 #23: the wires stayed attached to pins that had moved."""
    items  = _nand(call)
    before = _netConnections(call)
    wires  = _wireEnds(call)

    _ok(call("rotate_items", items=[items["gate"]["ref"]], direction="cw"))
    assert _wireEnds(call) == wires, "the wires stay where they were drawn"
    after = _netConnections(call)
    # the input pins moved off their wires; the output pin is at the gate's
    # origin, so it and its wire stayed put
    assert {name : after[name] for name in "aby"} == {"a" : 1, "b" : 1, "y" : 2}

    _ok(call("undo"))
    assert _netConnections(call) == before, "one undo step reconnects the gate"
    assert _wireEnds(call) == wires
    assert qt_errors == []


def test_rotating_a_wired_port_in_place_keeps_it_wired(
    call      : Call,
    qt_errors : list[BaseException],
) -> None:
    """A port turns about its own connection point, which does not move."""
    items  = _nand(call)
    before = _netConnections(call)
    wires  = _wireEnds(call)
    _ok(call("rotate_items", items=[items["a"]["ref"]], direction="cw"))
    assert _netConnections(call) == before
    assert _wireEnds(call) == wires
    assert qt_errors == []


@pytest.mark.parametrize(("properties", "connections"), [
    # every pin moves
    ({"X" : 640},                    {"a" : 1, "b" : 1, "y" : 1}),
    ({"Y" : 160},                    {"a" : 1, "b" : 1, "y" : 1}),
    # the output pin is at the gate's origin and stays put
    ({"Rotation" : 90},              {"a" : 1, "b" : 1, "y" : 2}),
    # the inputs change places, so each lands on the other's wire
    ({"MirrorV" : True},             {"a" : 2, "b" : 2, "y" : 2}),
    ({"X" : 640, "Rotation" : 90},   {"a" : 1, "b" : 1, "y" : 1}),
    # no pin moves
    ({"Reference" : "U7"},           {"a" : 2, "b" : 2, "y" : 2}),
])
def test_moving_a_wired_gate_by_property_detaches_the_pins_that_move(
    call        : Call,
    qt_errors   : list[BaseException],
    properties  : dict[str, Any],
    connections : dict[str, int],
) -> None:
    """Review §3 #24: the wires stayed attached to pins that had moved."""
    items  = _nand(call)
    before = _netConnections(call)
    wires  = _wireEnds(call)

    _ok(call("set_properties", items=[items["gate"]["ref"]], properties=properties))
    assert _wireEnds(call) == wires, "the wires stay where they were drawn"
    after = _netConnections(call)
    assert {name : after[name] for name in "aby"} == connections

    _ok(call("undo"))
    assert _netConnections(call) == before, "one undo step reconnects the gate"
    assert _wireEnds(call) == wires
    _ok(call("redo"))
    after = _netConnections(call)
    assert {name : after[name] for name in "aby"} == connections
    assert qt_errors == []


def _gate(call : Call, ref : str) -> dict[str, Any]:
    """A gate's Inputs, its bounds, and where each of its pins connects."""
    details = _ok(call("get_item_details", items=[ref]))["items"][0]
    return {
        "inputs" : details["properties"]["Inputs"],
        "bounds" : details["bounds"],
        "pins"   : {
            pin["name"] : (pin["ref"], pin["connection_point"])
            for pin in details["pins"]
        },
    }


def _pinPoints(gate : dict[str, Any]) -> dict[str, Any]:
    return {name : pin[1] for name, pin in gate["pins"].items()}


@pytest.mark.parametrize("function", ["and", "or", "xor"])
@pytest.mark.parametrize("levels", ["LH", "HHL", "HLHH", "HHHHH"])
def test_setting_a_gates_inputs_rebuilds_its_pins(
    call      : Call,
    qt_errors : list[BaseException],
    function  : str,
    levels    : str,
) -> None:
    """Review §3 #25: Inputs was ignored once the gate had been built."""
    gate   = _ok(call("add_gate", function=function, inputs=2, x=300, y=120))["ref"]
    before = _gate(call, gate)
    assert before["inputs"] == "HH"

    _ok(call("set_properties", items=[gate], properties={"Inputs" : levels}))
    after = _gate(call, gate)
    assert after["inputs"] == levels
    assert sorted(after["pins"]) == sorted(
        ["o"] + [f"i{n + 1}" for n in range(len(levels))]
    )
    # the same as a gate placed with that many inputs
    placed = _ok(call(
        "add_gate", function=function, inputs=len(levels), x=300, y=120
    ))["ref"]
    assert after["bounds"] == _gate(call, placed)["bounds"]
    assert _pinPoints(after) == _pinPoints(_gate(call, placed))
    _ok(call("undo"))  # the placed gate

    _ok(call("undo"))
    assert _gate(call, gate) == before, "the same pins, by ref, in the same places"
    _ok(call("redo"))
    assert _gate(call, gate) == after
    assert qt_errors == []


def test_adding_an_input_to_a_wired_gate_detaches_the_pins_that_move(
    call      : Call,
    qt_errors : list[BaseException],
) -> None:
    items  = _nand(call)
    before = _netConnections(call)
    wires  = _wireEnds(call)

    _ok(call("set_properties", items=[items["gate"]["ref"]], properties={"Inputs" : "HHH"}))
    assert _wireEnds(call) == wires, "the wires stay where they were drawn"
    after = _netConnections(call)
    # i1 stays where it was; i2 moves to the middle, off its wire, and the new
    # i3 takes its place there
    assert {name : after[name] for name in "aby"} == {"a" : 2, "b" : 2, "y" : 2}

    _ok(call("undo"))
    assert _netConnections(call) == before
    assert _wireEnds(call) == wires
    assert qt_errors == []


def test_removing_a_wired_input_leaves_its_wire(
    call      : Call,
    qt_errors : list[BaseException],
) -> None:
    gate = _ok(call("add_gate", function="and", inputs=5, x=300, y=120))
    pin  = next(pin for pin in gate["pins"] if pin["name"] == "i5")
    port = _ok(call(
        "add_port", name="c", direction="in",
        x=100, y=pin["connection_point"]["y"],
    ))
    _ok(call("add_wire", points=[{"item" : port["ref"]}, {"item" : pin["ref"]}]))
    assert _netConnections(call)["c"] == 2
    before = _gate(call, gate["ref"])
    wires  = _wireEnds(call)

    _ok(call("set_properties", items=[gate["ref"]], properties={"Inputs" : "HH"}))
    assert sorted(_gate(call, gate["ref"])["pins"]) == ["i1", "i2", "o"]
    assert _wireEnds(call) == wires, "the wire stays where it was drawn"
    assert _netConnections(call)["c"] == 1

    _ok(call("undo"))
    assert _gate(call, gate["ref"]) == before, "the pin comes back, with its ref"
    assert _netConnections(call)["c"] == 2, "and its wire"
    assert _wireEnds(call) == wires
    assert qt_errors == []


@pytest.mark.parametrize("levels", ["", "H", "HX", "hh", "H" * 100])
def test_bad_gate_inputs_are_refused(call : Call, levels : str) -> None:
    gate    = _ok(call("add_gate", function="and", inputs=2, x=300, y=120))["ref"]
    before  = _gate(call, gate)
    refused = call("set_properties", items=[gate], properties={"Inputs" : levels})
    assert refused["ok"] is False and "Inputs must be" in refused["error"]
    assert _gate(call, gate) == before


def test_deleting_a_wired_block_pin_leaves_its_wire_dangling(
    call      : Call,
    qt_errors : list[BaseException],
) -> None:
    """The wire stays, ending in free space where the pin was."""
    block = _ok(call(
        "add_block", reference="U1", name="core",
        left=300, top=100, width=100, height=80,
    ))["ref"]
    pin   = _ok(call(
        "add_block_pin", item=block, name="d", direction="in", edge="left", offset=20,
    ))["ref"]
    other = _ok(call(
        "add_block_pin", item=block, name="q", direction="out", edge="right", offset=20,
    ))["ref"]
    port  = _ok(call("add_port", name="a", direction="in", x=100, y=120))
    _ok(call("add_wire", points=[{"item" : port["ref"]}, {"item" : pin}]))
    assert _netConnections(call)["a"] == 2
    wires = _wireEnds(call)
    assert len(wires) == 1

    def pins() -> list[str]:
        details = _ok(call("get_item_details", items=[block]))["items"][0]
        return sorted(row["ref"] for row in details["pins"])

    assert pins() == sorted([pin, other])
    _ok(call("delete_items", items=[pin]))
    assert pins() == [other], "only that pin goes"
    assert _wireEnds(call) == wires, "its wire stays where it was drawn"
    assert _netConnections(call)["a"] == 1, "connected to the port alone"

    _ok(call("undo"))
    assert pins() == sorted([pin, other]), "one undo step"
    assert _wireEnds(call) == wires
    assert _netConnections(call)["a"] == 2, "and the pin is wired again"
    _ok(call("redo"))
    assert _wireEnds(call) == wires
    assert _netConnections(call)["a"] == 1
    assert qt_errors == []


def test_delete_makes_the_ref_stale_until_undone(call : Call) -> None:
    port = _ok(call("add_port", name="a", direction="in", x=100, y=100))
    _ok(call("delete_items", items=[port["ref"]]))
    assert call("delete_items", items=[port["ref"]])["ok"] is False
    assert _ok(call("get_items"))["items"] == []
    _ok(call("undo"))
    assert [row["ref"] for row in _ok(call("get_items"))["items"]] == [port["ref"]]


def test_duplicate_and_copy_paste_make_new_items(call : Call) -> None:
    port   = _ok(call("add_port", name="a", direction="in", x=100, y=100))
    copies = _ok(call("duplicate_items", items=[port["ref"]], dx=0, dy=60))["items"]
    assert len(copies) == 1 and copies[0] != port["ref"]
    _ok(call("copy_items", items=[port["ref"]]))
    pasted = _ok(call("paste_items", dx=0, dy=120))["items"]
    assert len(pasted) == 1 and pasted[0] not in (port["ref"], copies[0])
    assert len(_ok(call("get_items"))["items"]) == 3


def test_duplicates_stack_like_the_originals(call : Call, scene : DiagramScene) -> None:
    """In whatever order they are given (review December #77)."""
    ports = [
        _ok(call("add_port", name=name, direction="in", x=100, y=100))["ref"]
        for name in "abc"
    ]
    given  = [ports[1], ports[2], ports[0]]
    copies = _ok(call("duplicate_items", items=given, dx=0, dy=300))["items"]
    names  = [
        row["properties"]["Name"]
        for row in _ok(call("get_item_details", items=copies))["items"]
    ]
    assert names == ["b", "c", "a"], \
        "the reply is in the order given"
    drawn = [
        item.name() for item in reversed(scene.items(scene.sceneRect()))
        if isinstance(item, PortItem) and item.pos().y() == 400
    ]
    assert drawn == ["a", "b", "c"]


def test_selection_round_trip(call : Call) -> None:
    a = _ok(call("add_port", name="a", direction="in", x=100, y=100))
    b = _ok(call("add_port", name="b", direction="in", x=100, y=140))
    _ok(call("select_items", items=[b["ref"]]))
    assert _ok(call("get_selection"))["items"] == [{"ref" : b["ref"], "kind" : "Port"}]
    _ok(call("select_items", items=[]))
    assert _ok(call("get_selection"))["items"] == []
    assert a["ref"] != b["ref"]


def test_refs_stay_the_same_between_calls(call : Call) -> None:
    port  = _ok(call("add_port", name="a", direction="in", x=100, y=100))
    first = [row["ref"] for row in _ok(call("get_items"))["items"]]
    again = [row["ref"] for row in _ok(call("get_items"))["items"]]
    assert first == again == [port["ref"]]


def test_item_from_another_kind_of_ref_is_refused(call : Call) -> None:
    assert call("move_items", items=["item:99"], dx=1, dy=1)["ok"] is False
    assert call("add_wire", points=[{"x" : 0, "y" : 0}])["ok"] is False


def test_net_label_name_follows_delete_and_undo(call : Call) -> None:
    _ok(call("add_wire", points=[{"x" : 100, "y" : 300}, {"x" : 300, "y" : 300}]))
    label = _ok(call("add_net_label", name="clk", x=200, y=300))

    def names() -> list[str | None]:
        return [net["name"] for net in _ok(call("get_netlist"))["nets"]]

    assert names() == ["clk"]
    _ok(call("delete_items", items=[label["ref"]]))
    assert names() == [None]
    _ok(call("undo"))
    assert names() == ["clk"]
    _ok(call("undo"))
    assert names() == [None]


def _file(scene : DiagramScene) -> str:
    data   = QByteArray()
    writer = QXmlStreamWriter(data)
    scene.toXml(writer)
    return bytes(data.data()).decode("utf-8")


@pytest.mark.parametrize("on", ("port", "pin"))
def test_deleting_an_items_label_can_be_undone(
    call : Call, scene : DiagramScene, on : str
) -> None:
    """Undo left the label without its item, and the diagram could not be saved
    (review December #76)."""
    if on == "port":
        _ok(call("add_port", name="a", direction="in", x=100, y=100))
        cls = PortItem
    else:
        block = _ok(call("add_block", reference="U1", name="child", left=300, top=300, width=120, height=80))
        _ok(call("add_block_pins", item=block["ref"], pins=[
            {"name" : "d", "direction" : "in", "edge" : "left", "offset" : 20},
        ]))
        cls = BlockPinItem
    owner = next(item for item in scene.items() if isinstance(item, cls))
    label = owner.labelItems()[0]
    place = label.scenePos()
    before = _file(scene)
    scene.clearSelection()
    label.setSelected(True)
    ref   = _ok(call("get_selection"))["items"][0]["ref"]
    steps = scene.undo_stack.index()

    _ok(call("delete_items", items=[ref]))
    assert label.scene() is None and owner.labelItems() == []
    assert _file(scene) != before
    assert scene.undo_stack.index() == steps + 1, "one undo step"

    _ok(call("undo"))
    assert label.owner() is owner and label.scenePos() == place
    assert _file(scene) == before
    scene.redo()
    assert owner.labelItems() == []


def test_a_label_goes_with_its_item(call : Call, scene : DiagramScene) -> None:
    _ok(call("add_port", name="a", direction="in", x=100, y=100))
    port   = next(item for item in scene.items() if isinstance(item, PortItem))
    label  = port.labelItems()[0]
    before = _file(scene)
    scene.editDelete([label, port], undoable=True)
    assert port.scene() is None and label.owner() is port
    scene.undo()
    assert _file(scene) == before


def test_block_pins_are_one_undo_step_and_checked(call : Call, scene : DiagramScene) -> None:
    block = _ok(call("add_block", reference="U1", name="child", left=300, top=300, width=120, height=80))
    steps = scene.undo_stack.count()
    pins  = [
        {"name" : "d", "direction" : "in",  "edge" : "left",  "offset" : 20},
        {"name" : "q", "direction" : "out", "edge" : "right", "offset" : 20},
    ]
    assert len(_ok(call("add_block_pins", item=block["ref"], pins=pins))["pins"]) == 2
    assert scene.undo_stack.count() == steps + 1
    # A value of the wrong type inside a pin is an error, not a crash.
    for bad in ({"edge" : 3}, {"direction" : None}, {"offset" : True}, {"name" : 7}):
        result = call("add_block_pins", item=block["ref"], pins=[{**pins[0], **bad}])
        assert result["ok"] is False, bad
    assert scene.undo_stack.count() == steps + 1


def test_tap_takes_one_signal_out_of_a_bus(call : Call, qt_errors : list[BaseException]) -> None:
    tap   = _ok(call("add_tap", x=400, y=300, suffix="[3]"))
    major = tap["connection_point"]
    minor = tap["minor_connection_point"]
    # The bus arrives at the tap's bus side, and is named by a label.
    _ok(call("add_wire", points=[{"x" : major["x"] - 100, "y" : major["y"]}, {"item" : tap["ref"]}]))
    _ok(call("add_net_label", name="data[7:0]", x=major["x"] - 50, y=major["y"]))
    # The tapped signal leaves from the other side.
    _ok(call("add_wire", points=[minor, {"x" : minor["x"] + 100, "y" : minor["y"]}]))
    assert qt_errors == []
    # The tapped wire belongs to the bus's net. (Wiring a tap used to raise
    # "Bad tap minor node" inside the netlist.)
    nets = _ok(call("get_netlist"))["nets"]
    assert [(net["name"], net["suffix"]) for net in nets] == [("data", "7:0")]
    assert [connection["kind"] for connection in nets[0]["connections"]] == ["Tap", "Tap"]
    assert [connection["bits"] for connection in nets[0]["connections"]] == ["3", "7:0"]


def test_netlist_names_a_bus_pin_as_it_was_set(call : Call) -> None:
    block = _ok(call("add_block", reference="U1", name="adder", left=300, top=300, width=120, height=80))
    pin   = _ok(call("add_block_pin", item=block["ref"], name="y[3:0]", direction="out", edge="right", offset=20))
    port  = _ok(call("add_port", name="y[3:0]", direction="out", x=600, y=320))
    _ok(call("add_wire", points=[{"item" : pin["ref"]}, {"item" : port["ref"]}]))
    nets = _ok(call("get_netlist"))["nets"]
    assert [(net["name"], net["suffix"]) for net in nets] == [("y", "3:0")]
    by_item = {connection["item"] : connection for connection in nets[0]["connections"]}
    assert by_item[port["ref"]]["name"] == "y[3:0]"
    assert "reference" not in by_item[port["ref"]]
    assert by_item[pin["ref"]]["name"]      == "y[3:0]"
    assert by_item[pin["ref"]]["reference"] == "U1"
    assert by_item[pin["ref"]]["parent"]    == block["ref"]


def test_a_pin_is_edited_with_set_properties(call : Call, scene : DiagramScene) -> None:
    block = _ok(call("add_block", reference="U1", name="child", left=300, top=300, width=120, height=80))
    pin   = _ok(call("add_block_pin", item=block["ref"], name="d", direction="in", edge="left", offset=20))
    assert call("edit_block_pin", item=block["ref"])["error"].startswith("Unknown tool")
    _ok(call("set_properties", items=[pin["ref"]], properties={
        "Name" : "q[7:0]", "Dir" : "out", "Edge" : "right", "Offset" : 40,
    }))
    details = _ok(call("get_item_details", items=[block["ref"]]))["items"][0]
    assert [row["name"] for row in details["pins"]] == ["q[7:0]"]  # edited, not added
    props = _ok(call("get_item_details", items=[pin["ref"]]))["items"][0]["properties"]
    assert (props["Dir"], props["Offset"]) == ("out", 40)
    assert props["Edge"].lower() == "right"


def test_control_characters_in_properties(call : Call) -> None:
    """A form feed is a line break in block text, else a space (review December #68)."""
    def details(ref : str) -> dict[str, Any]:
        return _ok(call("get_item_details", items=[ref]))["items"][0]["properties"]

    def set_(ref : str, **properties : Any) -> dict[str, Any]:
        _ok(call("set_properties", items=[ref], properties=properties))
        return details(ref)

    text = _ok(call("add_text", text="one\x0ctwo", x=100, y=100))["ref"]
    assert details(text)["Text"] == "one two"
    assert set_(text, Text="a\x0cb")["Text"] == "a b"
    assert set_(text, Text="a\x0cb", Block=True)["Text"] == "a\nb"
    assert set_(text, Text="c\x0cd")["Text"] == "c\nd", "it is block text now"
    assert set_(text, Text="a\x0cb", Block=False)["Text"] == "a b"
    assert set_(text, Note="x\x0by\x01")["Note"] == "x y"

    port = _ok(call(
        "add_port", name="clk\x0ben", direction="in", x=100, y=200,
        properties={"Comment" : "p\x0cq"},
    ))["ref"]
    assert details(port)["Name"] == "clk en" and details(port)["Comment"] == "p q"
