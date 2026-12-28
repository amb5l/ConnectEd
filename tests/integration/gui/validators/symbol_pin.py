"""Placing, moving and deleting a pin of a symbol, as a user does (review December #53)."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore    import Qt, QPointF, QRectF
from PyQt6.QtWidgets import QApplication
from PyQt6.QtTest    import QTest

from ConnectEd.scripting import Window

from ConnectEd.core.types import Edge, EdgeLoc

from ConnectEd.scripting.qt.modal import activeModal, withModal

from ConnectEd.domains.hdl.schematic.library_doc import HdlSchematicLibraryDoc

from ConnectEd.widgets.dialogs.items.port_pin    import PortPinItemDialog
from ConnectEd.widgets.graphics.items.symbol     import SymbolDefinitionItem
from ConnectEd.widgets.graphics.items.symbol_pin import SymbolPinItem
from ConnectEd.widgets.graphics.views.symbol     import SymbolView

from .windows import _new, _settle


def validateSymbolPin(window : Window) -> None:
    """Run in the scripted GUI test's working directory (a temporary one)."""
    area = window.mdiArea()
    doc  = _new(window, HdlSchematicLibraryDoc)
    assert isinstance(doc, HdlSchematicLibraryDoc)
    symbol = SymbolDefinitionItem()
    symbol.setName("reg")
    symbol.setRect(QRectF(0.0, 0.0, 80.0, 60.0))
    doc._object.addSymbols([symbol])
    assert doc.showWindow(symbol)
    [editor] = area.docSubjectSubWindows(doc, symbol)
    view = editor.widget()
    assert isinstance(view, SymbolView)
    _settle()

    def fillIn() -> None:
        dialog = activeModal()
        assert isinstance(dialog, PortPinItemDialog)
        dialog._name_edit.setText("clk")
        dialog.accept()

    withModal(
        lambda: QTest.keyClick(
            view, Qt.Key.Key_P, Qt.KeyboardModifier.ControlModifier
        ),
        fillIn
    )
    assert view.state is view.statePlaceSymbolPin, "Ctrl+P did not start it"
    viewport = view.viewport()
    assert viewport is not None
    QTest.mouseClick(
        viewport, Qt.MouseButton.LeftButton,
        pos=view.mapFromScene(QPointF(-20.0, 20.0))
    )
    QApplication.processEvents()
    assert view.state is view.stateIdle

    assert doc.save("symbol_pin")
    [pin] = [i for i in symbol.childItems() if isinstance(i, SymbolPinItem)]
    assert pin.name() == "clk" and pin.loc() == EdgeLoc(Edge.LEFT, 20.0)
    assert "<SymbolPin " in Path(doc.path()).read_text(encoding="utf-8")

    # drag it to the other side, then delete it
    [shown] = [i for i in view.scene().items() if isinstance(i, SymbolPinItem)]
    start = view.mapFromScene((shown.scenePos() + shown.node().scenePos()) / 2)
    end   = view.mapFromScene(QPointF(100.0, 40.0))
    QTest.mousePress(viewport, Qt.MouseButton.LeftButton, pos=start)
    for step in range(1, 5):
        QTest.mouseMove(viewport, start + (end - start) * step / 4)
    QTest.mouseRelease(viewport, Qt.MouseButton.LeftButton, pos=end)
    QApplication.processEvents()
    assert shown.loc() == EdgeLoc(Edge.RIGHT, 40.0)
    QTest.keyClick(view, Qt.Key.Key_Delete)
    QApplication.processEvents()
    assert shown.scene() is None
    assert doc.save()
    assert "<SymbolPin " not in Path(doc.path()).read_text(encoding="utf-8")

    assert window.navigator().docClose(doc)
    _settle()
