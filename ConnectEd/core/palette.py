from dataclasses import dataclass

from PyQt6.QtGui import QColor


@dataclass
class ThemePalette:
    """The presets that every theme must give a color."""
    Background           : QColor
    Origin               : QColor
    Sheet                : QColor
    Border               : QColor
    Grid                 : QColor
    FreeNodeUnconnected  : QColor
    FreeNodeConnected    : QColor
    FreeNodeJunction     : QColor
    FreeNodeNoConnect    : QColor
    FixedNodeUnconnected : QColor
    FixedNodeConnected   : QColor
    FixedNodeJunction    : QColor
    FixedNodeNoConnect   : QColor
    SegmentUnresolved    : QColor
    SegmentScalar        : QColor
    SegmentVector        : QColor
    SegmentPreview1      : QColor
    SegmentPreview2      : QColor
    TapUnresolved        : QColor
    TapScalar            : QColor
    TapVector            : QColor
    NetLabel             : QColor
    PortPinWire          : QColor
    PortPinBus           : QColor
    PortArrowLine        : QColor
    PortArrowFill        : QColor
    PortName             : QColor
    PortComment          : QColor
    GateLine             : QColor
    GateFill             : QColor
    GatePinWire          : QColor
    GatePinBus           : QColor
    GatePinArrowLine     : QColor
    GatePinArrowFill     : QColor
    BlockLine            : QColor
    BlockFill            : QColor
    BlockReference       : QColor
    BlockName            : QColor
    BlockPinWire         : QColor
    BlockPinBus          : QColor
    BlockPinArrowLine    : QColor
    BlockPinArrowFill    : QColor
    BlockPinName         : QColor
    BlockPinComment      : QColor
    SymbolBodyLine       : QColor
    SymbolBodyFill       : QColor
    SymbolPinWire        : QColor
    SymbolPinBus         : QColor
    SymbolPinArrowLine   : QColor
    SymbolPinArrowFill   : QColor
    SymbolPinName        : QColor
    SymbolPinComment     : QColor
    Label                : QColor
    Line                 : QColor
    RectangleLine        : QColor
    RectangleFill        : QColor
    EllipseLine          : QColor
    EllipseFill          : QColor
    PolyVtx              : QColor
    PolylineLine         : QColor
    PolylineFill         : QColor
    Text                 : QColor
    SelectedLine         : QColor
    SelectedFill         : QColor
    SelectedText         : QColor
    Grip                 : QColor
    Rubber               : QColor
    PropertyDeleted      : QColor
    PropertyChanged      : QColor
    PropertyAdded        : QColor
