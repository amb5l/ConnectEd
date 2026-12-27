"""An edit, save or close in the middle of an interaction cancels it, and the
diagram is as it was before (review December #32, #48, #60 part)."""

import ConnectEd.widgets.window  # noqa: F401  (must precede the view modules)

import json
import re
import pytest

from types           import SimpleNamespace
from collections     import Counter
from collections.abc import Callable, Iterator
from pathlib         import Path

from PyQt6.QtCore    import QBuffer, QIODevice, QMimeData, QPointF, \
                             QXmlStreamWriter
from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui     import QCloseEvent

from typeguard import suppress_type_checks

from ConnectEd.app          import ConnectEdApp
from ConnectEd.ai.refs      import RefRegistry
from ConnectEd.ai.tools     import callTool
from ConnectEd.core.doc     import DocBinding
from ConnectEd.core.session import releaseUndoStacks
from ConnectEd.core.types   import Edge, EdgeLoc

from ConnectEd.domains.hdl.schematic import diagram_doc

from ConnectEd.domains.hdl.schematic.diagram_doc import HdlSchematicDiagramDoc

from ConnectEd.widgets.graphics.items.block     import BlockItem
from ConnectEd.widgets.graphics.items.block_pin import BlockPinItem
from ConnectEd.widgets.graphics.items.ellipse   import EllipseItem
from ConnectEd.widgets.graphics.items.gate      import AndGateItem
from ConnectEd.widgets.graphics.items.net_label import NetLabelItem
from ConnectEd.widgets.graphics.items.polyline  import PolylineItem
from ConnectEd.widgets.graphics.items.port      import PortItem
from ConnectEd.widgets.graphics.items.rectangle import RectangleItem
from ConnectEd.widgets.graphics.items.segment   import SegmentItem
from ConnectEd.widgets.graphics.items.symbol    import SymbolDefinitionItem
from ConnectEd.widgets.graphics.items.text      import TextItem
from ConnectEd.widgets.graphics.scenes.diagram  import DiagramScene
from ConnectEd.widgets.graphics.scenes.symbol   import SymbolScene
from ConnectEd.widgets.graphics.views.diagram   import DiagramSubWindow, DiagramView
from ConnectEd.widgets.graphics.views.symbol    import SymbolView

from ConnectEd.widgets.graphics.views.diagram.interaction import DiagramInteraction

from ConnectEd.widgets.graphics.views.diagram.interaction import edit, move, place

from ConnectEd.widgets.graphics.views.diagram.state import base

START = QPointF(500, 500)
END   = QPointF(620, 650)  # far enough to turn the resized items inside out


def _lines(text : str) -> list[str]:
    """A saved diagram's lines, in any order. Nodes and subnets are numbered as
    they come, so say where they are instead."""
    nodes = {
        n : f"({x},{y})"
        for n, x, y in re.findall(r'Node ID="(\d+)" X="(.*?)" Y="(.*?)"', text)
    }
    subnets = {
        n : " ".join(sorted(nodes[node] for node in names.split(",")))
        for n, names in re.findall(r'<Subnet ID="(\d+)" Nodes="(.*?)"', text)
    }
    text = re.sub(r'Node ID="\d+"', "Node", text)
    text = re.sub(r'<Subnet ID="(\d+)" Nodes=".*?"', lambda m : f"<Subnet {subnets[m[1]]}", text)
    text = re.sub(
        r'Subnets="(.*?)"',
        lambda m : str(sorted(subnets[n] for n in m[1].split(","))), text
    )
    return sorted(text.splitlines())


class _Diagram:
    """A saved diagram open in two views: a block whose pin is wired round a
    corner to a port, a rectangle and a polyline."""

    def __init__(self, path : str) -> None:
        self.doc   = HdlSchematicDiagramDoc("top")
        self.scene = self.doc._object
        self.block = BlockItem(QPointF(200, 0), QPointF(300, 100))
        self.scene.addItems([self.block], undoable=True)
        self.pin = self.scene.addBlockPin(self.block, BlockPinItem(), undoable=True)
        self.pin.setLoc(EdgeLoc(Edge.LEFT, 50.0))
        self.port = PortItem()
        self.port.setName("a")
        self.port.setPos(0, 200)
        self.scene.addItems([self.port], undoable=True)
        corner = QPointF(100, 50)
        self.scene.addSegment(self.pin.node(), corner, undoable=True)
        self.scene.addSegment(corner, QPointF(100, 200), undoable=True)
        self.scene.addSegment(QPointF(100, 200), self.port.node(), undoable=True)
        self.rectangle = RectangleItem(QPointF(400, 0), QPointF(460, 60))
        self.polyline  = PolylineItem(
            QPointF(400, 200), [QPointF(500, 200), QPointF(500, 300)]
        )
        self.ellipse = EllipseItem(QPointF(400, 400), QPointF(460, 460))
        self.scene.addItems(
            [self.rectangle, self.polyline, self.ellipse], undoable=True
        )
        self.scene.clearSelection()
        assert self.doc.save(path)
        self.scene.guide(2)  # made when first used, then kept
        self.view  = DiagramView(self.scene)
        self.other = DiagramView(self.scene)

    def xml(self) -> list[str]:
        """The diagram as it would be saved."""
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        xw = QXmlStreamWriter(buffer)
        xw.setAutoFormatting(True)
        self.doc.toXml(xw)
        return _lines(buffer.data().data().decode("utf-8"))

    def items(self) -> int:
        """Counts what is not saved, such as nodes and previews."""
        return len(self.scene.items())


def _changes(before : list[str], after : list[str]) -> list[str]:
    a, b = Counter(before), Counter(after)
    return [f"- {line}" for line in a - b] + [f"+ {line}" for line in b - a]


@pytest.fixture
def diagram(
    connect_ed_app : ConnectEdApp,
    qt_exceptions  : list[BaseException],
    monkeypatch    : pytest.MonkeyPatch,
    tmp_path       : Path,
) -> Iterator[_Diagram]:
    status = SimpleNamespace(setText=lambda _text: None)
    window = SimpleNamespace(
        statusBar = lambda: SimpleNamespace(status=status, xy=status, zoom=status),
        mdiArea   = lambda: SimpleNamespace(
            docSubjectSubWindows = lambda *_: [],
            onSubWindowsChanged  = lambda: None,
        ),
    )
    for module in (base, diagram_doc):
        monkeypatch.setattr(module, "window", lambda: window)
    clipboard = SimpleNamespace(data=QMimeData())
    clipboard.mimeData    = lambda: clipboard.data
    clipboard.setMimeData = lambda data: setattr(clipboard, "data", data)
    monkeypatch.setattr(QApplication, "clipboard", staticmethod(lambda: clipboard))
    diagram = _Diagram(str(tmp_path / "top.sch.hdl.ce"))
    yield diagram
    diagram.scene.endInteractions()
    diagram.view.setScene(None)
    diagram.other.setScene(None)
    releaseUndoStacks(diagram.doc)
    assert qt_exceptions == []


def _paste(d : _Diagram) -> DiagramInteraction:
    d.port.setSelected(True)
    d.scene.editCopy(QPointF(0, 200))
    d.scene.clearSelection()
    return edit.EditPasteInteraction(d.view, START)


def _segment(d : _Diagram) -> SegmentItem:
    """The wire that has a wire at each end."""
    return next(
        item for item in d.scene.items()
        if isinstance(item, SegmentItem) and item.sceneLine().dx() == 0
    )


START_INTERACTION : dict[str, Callable[[_Diagram], DiagramInteraction]] = {
    "slide block"  : lambda d: move.MoveInteraction(d.view, [d.block], START, True),
    "move block"   : lambda d: move.MoveInteraction(d.view, [d.block], START, False),
    "slide wire"   : lambda d: move.MoveInteraction(d.view, [_segment(d)], START, True),
    "move wire"    : lambda d: move.MoveInteraction(d.view, [_segment(d)], START, False),
    "slide port"   : lambda d: move.MoveInteraction(d.view, [d.port], START, True),
    "slide pin"    : lambda d: move.MoveBlockPinsInteraction(d.view, d.block, [d.pin], True),
    "move pin"     : lambda d: move.MoveBlockPinsInteraction(d.view, d.block, [d.pin], False),
    "resize"       : lambda d: move.MoveGripInteraction(
        d.view, next(iter(d.rectangle._handles.values()))._grip, START
    ),
    "resize ellipse" : lambda d: move.MoveGripInteraction(
        d.view, next(iter(d.ellipse._handles.values()))._grip, START
    ),
    "resize block" : lambda d: move.MoveGripInteraction(
        d.view, next(iter(d.block._handles.values()))._grip, START
    ),
    "resize polyline" : lambda d: move.MoveGripInteraction(
        d.view, next(iter(d.polyline._handles.values()))._grip, START
    ),
    "bend polyline" : lambda d: edit.EditAdjustPolySegInteraction(
        d.view, d.polyline, d.polyline.segment(0), QPointF(450, 230)
    ),
    "paste"        : _paste,
    "duplicate"    : lambda d: edit.EditDuplicateInteraction(
        d.view, [d.block, _segment(d)], START
    ),
    "line"         : lambda d: place.DiagramPlaceLineInteraction(d.view, START),
    "rectangle"    : lambda d: place.DiagramPlaceRectangleInteraction(d.view, START),
    "ellipse"      : lambda d: place.DiagramPlaceEllipseInteraction(d.view, START),
    "polyline"     : lambda d: place.DiagramPlacePolylineInteraction(d.view, START),
    "text"         : lambda d: place.DiagramPlaceTextInteraction(d.view, START, TextItem()),
    "port"         : lambda d: place.DiagramPlacePortInteraction(d.view, START, PortItem()),
    "gate"         : lambda d: place.DiagramPlaceGateInteraction(d.view, START, AndGateItem()),
    "block"        : lambda d: place.DiagramPlaceBlockInteraction(d.view, START),
    "block pin"    : lambda d: place.DiagramPlaceBlockPinInteraction(
        d.view, d.block, BlockPinItem(), QPointF(300, 50)
    ),
    "wire"         : lambda d: place.DiagramPlaceConnInteraction(d.view, START),
    "tap"          : lambda d: place.DiagramPlaceTapInteraction(d.view, START),
    "net label"    : lambda d: place.DiagramPlaceNetLabelInteraction(
        d.view, START, NetLabelItem(name="n")
    ),
}


def _save(d : _Diagram) -> None:
    assert d.doc.save()


def _saveAs(d : _Diagram) -> None:
    assert d.doc.save(d.doc.path().replace("top", "copy"))


def _closeWindow(d : _Diagram) -> None:
    subwindow = DiagramSubWindow(None, DocBinding(d.doc, d.scene))
    subwindow.setWidget(d.view)
    event = QCloseEvent()
    subwindow.closeEvent(event)
    assert event.isAccepted()
    subwindow.setWidget(None)


ACTIONS : dict[str, Callable[[_Diagram], None]] = {
    "undo"                : lambda d: d.view.editUndo(),
    "redo"                : lambda d: d.view.editRedo(),
    "cut"                 : lambda d: d.view.editCut(),
    "delete"              : lambda d: d.view.editDelete(),
    "escape"              : lambda d: d.view.editCancel(),
    "undo in other view"  : lambda d: d.other.editUndo(),
    "save"                : _save,
    "save as"             : _saveAs,
    "close window"        : _closeWindow,
}


def _begin(d : _Diagram, kind : str) -> DiagramInteraction:
    """Start an interaction as the mouse would, and move it a little."""
    interaction = START_INTERACTION[kind](d)
    assert interaction.valid()
    d.view.state.interact(interaction, d.view.stateEditSlide)
    interaction.update(END)
    return interaction


@pytest.mark.parametrize("action", ACTIONS)
@pytest.mark.parametrize("kind", START_INTERACTION)
def test_the_diagram_is_as_it_was(diagram : _Diagram, kind : str, action : str) -> None:
    before = diagram.xml()
    items  = diagram.items()
    count  = diagram.scene.undo_stack.index()
    interaction = _begin(diagram, kind)

    ACTIONS[action](diagram)

    assert interaction.done()
    assert diagram.view.interaction is None
    assert diagram.view.state is diagram.view.stateIdle
    assert _changes(before, diagram.xml()) == []
    assert diagram.items() == items
    assert diagram.scene.undo_stack.index() == count, "nothing was undone or added"
    assert not diagram.doc.isModified()

    # a click where the mouse is now must not finish the interaction
    diagram.view.interaction = None
    assert not interaction.commit(END)
    assert _changes(before, diagram.xml()) == []
    assert diagram.items() == items


@pytest.mark.parametrize("kind", ["slide block", "slide wire", "move pin"])
def test_the_saved_file_has_the_wires(diagram : _Diagram, kind : str) -> None:
    """It had none of the wires that were moving (review December #32)."""
    path   = Path(diagram.doc.path())
    before = _lines(path.read_text(encoding="utf-8"))
    _begin(diagram, kind)
    assert diagram.doc.save()
    assert _changes(before, _lines(path.read_text(encoding="utf-8"))) == []


@pytest.mark.parametrize("kind", START_INTERACTION)
def test_undo_again_undoes_the_last_edit(diagram : _Diagram, kind : str) -> None:
    """The first Undo cancels; the next ones work, down to an empty diagram."""
    after = diagram.xml()
    _begin(diagram, kind)
    index = diagram.scene.undo_stack.index()
    diagram.view.editUndo()
    diagram.view.editUndo()
    assert diagram.scene.undo_stack.index() == index - 1
    while diagram.scene.undo_stack.canUndo():
        diagram.view.editUndo()
    left = [i for i in diagram.scene.items() if isinstance(i, SegmentItem | BlockItem | PortItem)]
    assert left == [], "no stray wire (review December #48)"
    while diagram.scene.undo_stack.canRedo():
        diagram.view.editRedo()
    assert _changes(after, diagram.xml()) == []


def test_a_polyline_keeps_the_segments_already_placed(diagram : _Diagram) -> None:
    before = diagram.xml()
    interaction = _begin(diagram, "polyline")
    interaction.commit(QPointF(600, 500))
    interaction.update(QPointF(600, 600))
    diagram.view.editUndo()
    polylines = [i for i in diagram.scene.items() if isinstance(i, PolylineItem)]
    assert sorted(p.vertexCount() for p in polylines) == [2, 3]
    diagram.view.editUndo()
    assert diagram.xml() == before


def test_undo_leaves_a_tool_that_is_waiting_for_a_click(diagram : _Diagram) -> None:
    diagram.view.state.go(diagram.view.statePlaceLine1)
    index = diagram.scene.undo_stack.index()
    diagram.view.editUndo()
    assert diagram.scene.undo_stack.index() == index - 1
    assert diagram.view.state is diagram.view.statePlaceLine1


@pytest.mark.parametrize("name", ["rectangle", "ellipse", "block", "polyline"])
def test_undo_of_a_resize_past_the_minimum_size(diagram : _Diagram, name : str) -> None:
    before = diagram.xml()
    _begin(diagram, f"resize {name}" if name != "rectangle" else "resize").commit(END)
    assert diagram.xml() != before
    diagram.view.state.go(diagram.view.stateIdle)
    diagram.view.editUndo()
    assert _changes(before, diagram.xml()) == []


def test_each_diagram_has_its_own_guides(diagram : _Diagram) -> None:
    """They all used those of the first diagram to need any."""
    other = DiagramScene(fresh=False)
    assert diagram.scene.guide(0).scene() is diagram.scene
    assert other.guide(0).scene() is other


def _tool(d : _Diagram, registry : RefRegistry, tool : str, **arguments : object) -> dict:
    with suppress_type_checks():
        result = callTool(  # type: ignore[arg-type]
            tool, None, registry, {"view" : registry.issue("view", d.other), **arguments}
        )
    return json.loads(result)


def test_an_ai_edit_ends_the_interaction_and_goes_ahead(diagram : _Diagram) -> None:
    before   = diagram.xml()
    registry = RefRegistry()
    interaction = _begin(diagram, "slide block")
    result = _tool(
        diagram, registry, "add_port", name="b", direction="in", x=0, y=600
    )
    assert result["ok"], result
    assert interaction.done()
    assert _tool(diagram, registry, "undo")["ok"]
    assert diagram.xml() == before, "only the port was undone"


def test_an_ai_undo_undoes_an_edit_and_not_the_preview(diagram : _Diagram) -> None:
    index = diagram.scene.undo_stack.index()
    _begin(diagram, "slide wire")
    assert _tool(diagram, RefRegistry(), "undo")["ok"]
    assert diagram.scene.undo_stack.index() == index - 1
    assert diagram.view.interaction is None


def test_an_ai_read_leaves_the_interaction_alone(diagram : _Diagram) -> None:
    interaction = _begin(diagram, "slide block")
    assert _tool(diagram, RefRegistry(), "get_items")["ok"]
    assert not interaction.done()


def test_saving_ends_interactions_in_symbol_editors(diagram : _Diagram) -> None:
    """Saving commits open symbol editors: not the item being placed there."""
    symbol = SymbolDefinitionItem()
    symbol.setName("and2")
    diagram.scene.addSymbols([symbol])
    scene = SymbolScene.forEditing(symbol)
    diagram.doc._scenes[symbol] = scene
    scene.addItems([RectangleItem(QPointF(10, 10), QPointF(30, 30))], undoable=True)
    view = SymbolView(scene)
    interaction = place.DiagramPlaceLineInteraction(view, START)
    view.state.interact(interaction, view.statePlaceLine2)
    assert diagram.doc.save()
    assert interaction.done()
    assert len(symbol.decorations()) == 1, "the rectangle, without the line"
    view.setScene(None)
