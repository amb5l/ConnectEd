from __future__ import annotations

from typing      import Self, Any
from dataclasses import fields

from PyQt6.QtCore    import QPointF
from PyQt6.QtWidgets import QGraphicsItem
from PyQt6.QtGui     import QColor

from ......app import logger

from ......core.check import checked
from ......core.types import NoChange, NO_CHANGE, AlignH, AlignV, \
                             HandleId, RectHandleId, DataKind
from ......core.undo  import maybeUndoMacro

from ....properties import PropertyState, \
                           PropertyAdd, PropertyDelete, PropertyChange, \
                           PropertyAndLabelsEdit

from ....items.label import LabelState, LabelChange, LabelAdd, LabelDelete
from ....items.node  import fixedNodes

from ..cmd  import cmdExec
from ..host import asDiagramScene

from ..cmd.edit.properties import (
    CmdAddProperty, CmdEditProperty, CmdDelProperty,
    CmdAddLabel, CmdEditLabel, CmdDelLabel
)

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from ....properties  import PropertiesMixin, Property
    from ....items.label import LabelItem
    from ....items.node  import FixedNodeItem


def _labelKwargs(
    source : LabelState | LabelChange
) -> dict[str, Any]:
    return {
        state_field.name : getattr(source, state_field.name)
        for state_field in fields(source)
        if state_field.name != "item"
    }


def _wiredNodesMovedBy(
    owner : PropertiesMixin,
    cmd   : CmdEditProperty
) -> list[FixedNodeItem]:
    """The owner's wired connection nodes that the edit would move or remove.

    Which nodes move depends on the property and the item (a position moves
    them all, a rotation all but one at the origin, a name none, a gate's
    Inputs some and may remove others), so the edit is tried and taken back
    to find out. An item with no wires is not tried.
    """
    if not isinstance(owner, QGraphicsItem) or cmd.isObsolete():
        return []
    wired = [node for node in fixedNodes(owner) if node.segments()]
    if not wired:
        return []
    before : dict[FixedNodeItem, QPointF] = {
        node : node.scenePos() for node in wired
    }
    cmd.redo()
    moved = [
        node for node in wired
        if node.scene() is None or node.scenePos() != before[node]
    ]
    cmd.undo()
    return moved


class DiagramSceneApiPropertiesMixin:
    @checked
    def addProperty(
        self     : Self,
        owner    : PropertiesMixin,
        name     : str,
        kind     : DataKind,
        value    : Any,
        undoable : bool = False
    ) -> Property | None:
        host = asDiagramScene(self)
        cmd = CmdAddProperty(owner, PropertyState(
            name  = name,
            value = value,
            kind  = kind
        ))
        if not hasattr(cmd, "_property"):
            return None
        cmdExec(host, cmd, undoable)
        return cmd.property()

    @checked
    def editProperty(
        self     : Self,
        owner    : PropertiesMixin,
        property : Property,
        name     : str      | NoChange = NO_CHANGE,
        kind     : DataKind | NoChange = NO_CHANGE,
        value    : Any      | NoChange = NO_CHANGE,
        undoable : bool = False
    ) -> None:
        host = asDiagramScene(self)
        if owner.propertyName(property) is None:
            logger().error("Property does not belong to owner")
            return
        cmd = CmdEditProperty(owner, property, PropertyChange(
            name  = name,
            value = value,
            kind  = kind
        ))
        # A wire on a pin that the edit moves (X, Y, Rotation, a mirror) or
        # removes (a gate's Inputs) is left where it is, detached, as Move and
        # Rotate leave it. A pin that moves onto a wire connects to it.
        nodes = fixedNodes(owner) if isinstance(owner, QGraphicsItem) else []
        if not nodes or cmd.isObsolete():
            cmdExec(host, cmd, undoable)
            return
        before = {node : node.scenePos() for node in nodes}
        moving = _wiredNodesMovedBy(owner, cmd)
        with maybeUndoMacro(host.undo_stack, "editProperty", undoable):
            for node in moving:
                host.detachFixedNode(node, undoable)
            cmdExec(host, cmd, undoable)
            host.connectFixedNodes([
                node for node in fixedNodes(owner)
                if node.scene() is host and node.scenePos() != before.get(node)
            ], undoable)

    @checked
    def delProperty(
        self     : Self,
        owner    : PropertiesMixin,
        property : Property,
        undoable : bool = False
    ) -> None:
        host = asDiagramScene(self)
        if owner.propertyName(property) is None:
            logger().error("Property does not belong to owner")
            return
        cmd = CmdDelProperty(owner, property)
        cmdExec(host, cmd, undoable)

    @checked
    def addLabel(
        self       : Self,
        owner      : PropertiesMixin,
        property   : Property,
        visible    : bool            = True,
        cleat      : HandleId | None = None,
        x          : float           = 0.0,
        y          : float           = 0.0,
        rotation   : float           = 0.0,
        mirror_h   : bool            = False,
        mirror_v   : bool            = False,
        autoflip   : bool            = True,
        origin     : RectHandleId    = RectHandleId.TOP_LEFT,
        align_h    : AlignH          = AlignH.LEFT,
        align_v    : AlignV          = AlignV.TOP,
        width      : float           = -1.0,
        height     : float           = -1.0,
        pad_left   : float           = 0.0,
        pad_right  : float           = 0.0,
        pad_top    : float           = 0.0,
        pad_bottom : float           = 0.0,
        color      : QColor   | None = None,
        font       : str      | None = None,
        size       : float    | None = None,
        bold       : bool     | None = None,
        italic     : bool     | None = None,
        underline  : bool     | None = None,
        undoable   : bool            = False
    ) -> None:
        host = asDiagramScene(self)
        if owner.propertyName(property) is None:
            logger().error("Property does not belong to owner")
            return
        cmd = CmdAddLabel(owner, property, LabelState(
            visible    = visible,
            cleat      = cleat,
            x          = x,
            y          = y,
            rotation   = rotation,
            mirror_h   = mirror_h,
            mirror_v   = mirror_v,
            autoflip   = autoflip,
            origin     = origin,
            align_h    = align_h,
            align_v    = align_v,
            width      = width,
            height     = height,
            pad_left   = pad_left,
            pad_right  = pad_right,
            pad_top    = pad_top,
            pad_bottom = pad_bottom,
            color      = color,
            font       = font,
            size       = size,
            bold       = bold,
            italic     = italic,
            underline  = underline
        ))
        cmdExec(host, cmd, undoable)

    @checked
    def editLabel(
        self       : Self,
        item       : LabelItem,
        visible    : bool            | NoChange = NO_CHANGE,
        cleat      : HandleId | None | NoChange = NO_CHANGE,
        x          : float           | NoChange = NO_CHANGE,
        y          : float           | NoChange = NO_CHANGE,
        rotation   : float           | NoChange = NO_CHANGE,
        mirror_h   : bool            | NoChange = NO_CHANGE,
        mirror_v   : bool            | NoChange = NO_CHANGE,
        autoflip   : bool            | NoChange = NO_CHANGE,
        origin     : RectHandleId    | NoChange = NO_CHANGE,
        align_h    : AlignH          | NoChange = NO_CHANGE,
        align_v    : AlignV          | NoChange = NO_CHANGE,
        width      : float           | NoChange = NO_CHANGE,
        height     : float           | NoChange = NO_CHANGE,
        pad_left   : float           | NoChange = NO_CHANGE,
        pad_right  : float           | NoChange = NO_CHANGE,
        pad_top    : float           | NoChange = NO_CHANGE,
        pad_bottom : float           | NoChange = NO_CHANGE,
        color      : QColor   | None | NoChange = NO_CHANGE,
        font       : str      | None | NoChange = NO_CHANGE,
        size       : float    | None | NoChange = NO_CHANGE,
        bold       : bool     | None | NoChange = NO_CHANGE,
        italic     : bool     | None | NoChange = NO_CHANGE,
        underline  : bool     | None | NoChange = NO_CHANGE,
        undoable   : bool                       = False
    ) -> None:
        host = asDiagramScene(self)
        owner = item.property().owner()
        if not any(
            label is item
            for label in owner.labelItems(item.property())
        ):
            logger().error("Label is not on owner")
            return
        cmd = CmdEditLabel(item, LabelChange(
            item       = item,
            visible    = visible,
            cleat      = cleat,
            x          = x,
            y          = y,
            rotation   = rotation,
            mirror_h   = mirror_h,
            mirror_v   = mirror_v,
            autoflip   = autoflip,
            origin     = origin,
            align_h    = align_h,
            align_v    = align_v,
            width      = width,
            height     = height,
            pad_left   = pad_left,
            pad_right  = pad_right,
            pad_top    = pad_top,
            pad_bottom = pad_bottom,
            color      = color,
            font       = font,
            size       = size,
            bold       = bold,
            italic     = italic,
            underline  = underline
        ))
        cmdExec(host, cmd, undoable)

    @checked
    def delLabel(
        self     : Self,
        owner    : PropertiesMixin,
        item     : LabelItem,
        undoable : bool = False
    ) -> None:
        host = asDiagramScene(self)
        cmd = CmdDelLabel(owner, item)
        cmdExec(host, cmd, undoable)

    @checked
    def editProperties(
        self     : Self,
        edits    : list[PropertyAndLabelsEdit],
        undoable : bool = False
    ) -> None:
        host = asDiagramScene(self)
        if len(edits) == 0:
            return
        with maybeUndoMacro(host.undo_stack, "editProperties", undoable):
            for group in edits:
                edit = group.edit
                if isinstance(edit, PropertyAdd):
                    property = self.addProperty(
                        group.owner,
                        edit.state.name,
                        edit.state.kind,
                        edit.state.value,
                        undoable
                    )
                    if property is not None:
                        for label_state in edit.labels:
                            self.addLabel(
                                group.owner,
                                property,
                                **_labelKwargs(label_state),
                                undoable = undoable
                            )
                elif isinstance(edit, PropertyDelete):
                    if group.property is None:
                        logger().error("Property delete has no property")
                    else:
                        self.delProperty(group.owner, group.property, undoable)
                elif isinstance(edit, PropertyChange):
                    if group.property is None:
                        logger().error("Property change has no property")
                    else:
                        self.editProperty(
                            group.owner,
                            group.property,
                            name     = edit.name,
                            kind     = edit.kind,
                            value    = edit.value,
                            undoable = undoable
                        )
                for label in group.labels:
                    if isinstance(label, LabelAdd):
                        self.addLabel(
                            label.owner,
                            label.property,
                            **_labelKwargs(label.state),
                            undoable = undoable
                        )
                    elif isinstance(label, LabelDelete):
                        self.delLabel(group.owner, label.item, undoable)
                    elif isinstance(label, LabelChange):
                        self.editLabel(
                            label.item,
                            **_labelKwargs(label),
                            undoable = undoable
                        )
