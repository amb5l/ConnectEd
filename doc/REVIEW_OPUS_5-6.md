# ConnectEd review, December 2026

Reviewed 2026-12-22: branch `dev` at `aa9b143d`, plus the uncommitted `FSM.md`, `EXPRESSIONS.md` and `PARAMETERS.md`. This follows on from [REVIEW.md](REVIEW.md). Bug numbers continue from its §3, so #1 to #30 are there and #31 onwards are here.

## 1. Summary

> **Status (2026-12-28).** #31 to #36, #38 to #53, #55 to #85 are fixed, and #37 in part. #74 to #85 were found later (§3.6). #80 to #85 were found by the test of every menu action. Ruff rule `TC004` is on. The rest of this document is as found on 2026-12-22, except that fixed rows in §3 say so.

ConnectEd is in much better shape than at the 1 December review. The tests run and pass, file writing is atomic, the MCP server is well built, and the app can be packaged. The bugs that review listed are largely fixed.

**It is not yet safe for real work, though.** This review found 43 further bugs. The worst of them lose work or silently change the circuit:

- **Symbol edits made in a diagram cannot be saved.** Commit raises `NameError` and the edits are lost. (#31)
- **Saving during a move writes a file without the moved wires**, and marks the document clean. (#32)
- **An empty diagram saves "successfully" to a file that cannot be opened.** (#33)
- **Undoing a wire drawn over another wire can disconnect a port.** (#38)
- **A port placed on a wire looks connected but is not**, until the file is saved and reopened. (#39)

Most of them share three causes:

1. **Tests call the inner functions, not the UI.** `commitSymbol` is tested and correct; the menu path to it fails before reaching it.
2. **The netlist is updated by some operations and not others.** Loading rebuilds it from positions, so reopening a file can give a different circuit from the one on screen.
3. **Nothing owns an interaction in progress.** Save, close, undo and delete all act on a half-finished preview.

**The FSM plan is good, but should wait.** It builds on the netlist, the Properties dialog and the document code, which is where these bugs are. `EXPRESSIONS.md` also has rules that simulate differently in VHDL and Verilog (§5).

## 2. Recommended next steps

In order. Steps 1 to 3 come before any FSM work on the canvas.

1. **Stop losing work.** Fix #31 to #37. Most are small: a missing import, an early `return`, a window attribute, an off-by-one index.
2. **Make the netlist trustworthy.** Fix #38 to #46. Add one invariant test: after any edit, the live netlist must equal the netlist after save and reload. That test would have found most of this group.
3. **Close the test gap that let these through.**
   - **Done** (`tests/integration/test_every_action.py`): Trigger every menu action, context-menu entry and navigator entry on a small diagram, a symbol editor and a library, and assert that nothing raises. REVIEW.md §9 already recommends this.
   - **Done:** Turn on ruff rule `TC004`. It flags the imports behind #31 and #53 today, plus a dormant copy of the same fault in `updateViewMenu`.
   - Turn CI back on. `5b57fa61` left the workflow manual-only.
4. **Repair the everyday editing commands** in §3.3, starting with the Properties dialog (#47).
5. **Correct `EXPRESSIONS.md` (§5.1), and settle the open FSM semantics (§5.2).** This is document work and can happen at any time.
6. **Start FSM Phase 1a**, the Qt-free `hdl/expr`, `hdl/fsm` and `hdl/unit` packages. It touches none of the code above, so it can run alongside steps 1 to 4. Check its output in NVC and Questa from the first day; both are installed on this machine.
7. **FSM Phase 0 and 1b** (parameters, signals, canvas items), once steps 1 to 3 are done.
8. **Done:** Reword the README now. It still claims Verilog support, HDL export and HDL parsing, and the app has none of them.

If you want a visible HDL feature sooner, creating a block from a VHDL entity is the closest, because the parser exists. (#72, which silently dropped ports, is fixed.)

## 3. New bugs

I reproduced these by script, using a real window on Qt's offscreen platform. Bugs marked † were reproduced by one of the three review agents I used, and I did not re-run them myself. Paths are under `ConnectEd/`.

### 3.1 Losing work

| # | Where | Problem | Fix |
|---|---|---|---|
| 31 | [diagram_doc.py:338](../ConnectEd/domains/hdl/schematic/diagram_doc.py#L338), `:301` | **Symbols edited from a diagram cannot be saved.** Commit raises `NameError` (`SymbolScene` is imported only for type checking); the editor closes and the edits are gone. Discard is treated as Cancel, so the editor stays open. Ctrl+S saves the file without the edits and says nothing. | Import it at run time. Handle Discard as `library_doc.py` does. Commit open symbol editors on save, and mark the diagram modified after a commit. **Fixed:** The editor commits, Discard closes it without the edits, saving the diagram commits open symbol editors, and a commit marks the diagram modified. |
| 32 | [interaction/move.py](../ConnectEd/widgets/graphics/views/diagram/interaction/move.py), [views/diagram/\_\_init\_\_.py:187](../ConnectEd/widgets/graphics/views/diagram/__init__.py#L187) | **Saving or closing the window during a Slide loses wires.** The preview takes the real wires out of the scene. Saving then wrote 0 of 2 wires and marked the document clean. Closing the window leaves them out for good. | Cancel live interactions on every view of the scene before saving or closing. **Fixed:** saving, closing or committing first cancels whatever is in progress (`DiagramScene.endInteractions`), so a move is dropped, not finished. AI tools that edit a diagram do the same. |
| 33 | [scenes/diagram/xml.py:86](../ConnectEd/widgets/graphics/scenes/diagram/xml.py#L86) | **An empty diagram saves as `<ConnectEd/>`**, which will not reopen. Its name and sheet settings are lost. Deleting everything and saving takes the same path. | Return early only when given a list of items (a copy), not for a whole scene. **Fixed:** Only copying an empty list of items writes nothing. |
| 34 | [items/polyline.py:532](../ConnectEd/widgets/graphics/items/polyline.py#L532) | **Polyline arcs move to another segment on each save and reload**: `[90, –, –]` becomes `[–, 90, –]`, then `[–, –, 90]`. A closed polyline's closing arc is not saved, and cloning one drops all its arcs.† | Use `_segments[i]`, save the closing arc, and clone from local positions. **Fixed:** Loading and cloning had a second fault: `Closed` was applied before there were vertices to close, which shifted the arcs of a closed polyline. The closing arc is saved as a `ClosingSegment` element. Arcs that had already moved in a saved file stay where they are. |
| 35 | [mdi_area.py:170](../ConnectEd/widgets/window/mdi_area.py#L170), [views/diagram/\_\_init\_\_.py:196](../ConnectEd/widgets/graphics/views/diagram/__init__.py#L196) | **A closed editor window cannot be reopened** from the navigator: `RuntimeError: wrapped C/C++ object … has been deleted`. The dead window is never removed from `_mru`. For the same reason, a symbol open in two windows closes without asking about changes. Closing one of two views also disconnects the scene's own selection handling, which breaks the other view.† | Remove the window in `closeEvent`. Disconnect only the view's own slots. **Fixed:** a window is forgotten as soon as it closes, and closing a view no longer disconnects anything from the scene. |
| 36 | [library/sub_window.py](../ConnectEd/widgets/library/sub_window.py), [library_doc.py:425](../ConnectEd/domains/hdl/schematic/library_doc.py#L425) | **An open library cannot be closed**, and it blocks File > Exit.† The closed window is only hidden, so it counts as a veto. Separately, committing a symbol, editing it again and choosing Discard marks the library clean, so the committed edit can be lost without a prompt. | Set `WA_DeleteOnClose` in `DocSubWindow`. Track "committed but not saved" separately from "editor modified". **Fixed:** in `DocSubWindow` for every document window, and an editor's own changes are no longer mixed with committed ones. |
| 37 | [graphics/xml.py:144](../ConnectEd/widgets/graphics/xml.py#L144) | **Some custom property names make the saved file unreadable.** Names such as `a&b`, `2nd` or `a:b` save "successfully", and the file then will not load. `MY_PARAM` comes back as `MY PARAM`. The MCP `set_properties` tool accepts any name. | Write custom properties as child elements with a name attribute. Until then, refuse invalid names. **Partly fixed:** the dialogs and `set_properties` refuse such names and say why, names with underscores included. Child elements are still to do; they would allow any name. |

### 3.2 The circuit is not what is on screen

| # | Where | Problem | Fix |
|---|---|---|---|
| 38 | [cmd/conn.py:393](../ConnectEd/widgets/graphics/scenes/diagram/cmd/conn.py#L393) | **Undoing a wire drawn over an existing wire damages the existing one.** With `clk` wired from (0,0) to (200,0), add a wire from (50,0) to (100,0) and undo: `clk` is disconnected. In random testing, 18 of 1338 undos went wrong.† | Restore the original node order of the second segment. **Fixed.** A test of random edits checks that undo and redo restore the netlist. |
| 39 | [interaction/place.py:86](../ConnectEd/widgets/graphics/views/diagram/interaction/place.py#L86), [api/add.py:39](../ConnectEd/widgets/graphics/scenes/diagram/api/add.py#L39) | **Placing or pasting a port or tap on a wire does not connect it.** After save and reload it is connected. Gates and blocks use the same code. | Call `connectFixedNodes` in the same undo step. **Fixed**, and also for moving, rotating and resizing an item, and for property edits that move its pins. A wire that the `move_items` tool stretches across another wire's end is also connected there. |
| 40 | [items/port_pin.py:171](../ConnectEd/widgets/graphics/items/port_pin.py#L171), `items/part.py:49` | **Renaming a port, pin or block reference leaves the old net name** in the netlist, the MCP results and the saved file, until reload. | Re-resolve the affected nets in the setters, as net labels do. **Fixed**, and also for a port's direction, which ranks its name. |
| 41 | [cmd/conn.py:124](../ConnectEd/widgets/graphics/scenes/diagram/cmd/conn.py#L124) | **Deleting a pin with several wires splits the net.** Three wires become three nets; reload joins them again. | Detach all of a pin's wires onto one shared node. **Fixed.** Two wires left in a straight line become one. |
| 42† | [api/conn.py:175](../ConnectEd/widgets/graphics/scenes/diagram/api/conn.py#L175) | Two pins placed on each other never connect. | Pass the nodes instead of positions, and make loading handle zero-length links. **Fixed.** Pins that part are disconnected, except that Slide draws a wire between them if they part the way they point and it would not touch another net. |
| 43† | [api/edit.py:252](../ConnectEd/widgets/graphics/scenes/diagram/api/edit.py#L252) | Deleting a selected junction dot leaves a node in the netlist that is in no scene. | Leave free nodes out of the delete. **Fixed.** A dot goes when its wires do. |
| 44† | [netlist.py:492](../ConnectEd/widgets/graphics/scenes/diagram/netlist.py#L492) | Blank names merge unrelated nets. Two blocks with no Reference (the default), each with a pin `clk`, share one net `_clk`. | Ignore blank names. **Fixed.** |
| 45† | [netlist.py:495](../ConnectEd/widgets/graphics/scenes/diagram/netlist.py#L495) | A net with two names gets either one, varying from run to run, with no warning. | Sort the candidates and report the conflict. **Fixed**, with the order of precedence in [NET_NAMES.md](NET_NAMES.md). |
| 46† | [items/tap.py:35](../ConnectEd/widgets/graphics/items/tap.py#L35), `netlist.py:211` | Taps lose their suffix label on load. Bits `[3]` and `[4]` of `data` both resolve to plain `data`. | Read `Label` and the tap nodes back, and use the suffix in the net name. **Fixed.** |

### 3.3 Everyday commands that fail

| # | Where | Problem |
|---|---|---|
| 47 | [dialogs/properties/delegate.py:51](../ConnectEd/widgets/dialogs/properties/delegate.py#L51) | **The Properties dialog can change only text values.** X, Rotation, Line Width, colours and Origin all raise a type error, leave the value unchanged, and still add an undo step. `PropertiesDelegate` exists but is never installed. The mirror check boxes also do nothing.† **Fixed:** each kind of value has its own editor in the table, which is tested for every property of every kind of item. A value that the item does not use, such as a gate's Line Width, is read-only. The List view and the + and - buttons still do nothing (REVIEW.md #2). |
| 48 | [api/edit.py:42](../ConnectEd/widgets/graphics/views/diagram/api/edit.py#L42) | Undo and Delete work during an interaction and corrupt it. Undo in the middle of a Slide, then click: wires are replaced by wrong ones, and undoing everything leaves a stray wire. **Fixed:** during an interaction, Undo, Redo, Cut and Delete only cancel it. Testing every interaction this way also found, and fixed, a resize of a rectangle or ellipse past its minimum size that neither Esc nor Undo restored, and polyline guides that all diagrams shared. |
| 49 | [views/diagram/menu.py:100](../ConnectEd/widgets/graphics/views/diagram/menu.py#L100) | Cut, Copy, Delete and Duplicate on the context menu act on the selection, not the item clicked. Right-clicking r2 and choosing Delete deleted the selected r1. **Fixed:** right-clicking an item that is not selected selects it, and only it. Right-clicking part of a selection keeps the selection. |
| 50 | [views/diagram/menu.py:85](../ConnectEd/widgets/graphics/views/diagram/menu.py#L85) | Slide and Move on the context menu put items off the grid with snap on: (330, 130) went to (427, 233). **Fixed.** |
| 51 | [menu_bar/slots.py:102](../ConnectEd/widgets/window/menu_bar/slots.py#L102), `actions.py:68` | View > Grid Display and Grid Snap always raise. Ctrl+G is bound to both Grid Display and Place Gate, so it does neither. **Fixed:** The ticks follow the active view. Grid Display is now `G`; Place Gate keeps Ctrl+G. |
| 52† | [api/edit.py:84](../ConnectEd/widgets/graphics/views/diagram/api/edit.py#L84) | Duplicate (menu and Ctrl+D) does nothing and leaves the view swallowing clicks until Esc. Ctrl+drag raises if the selection includes a label. **Fixed:** Duplicate holds a copy at the mouse until you click, as Ctrl+drag does. Labels go with their item. It is greyed out when nothing selected can be duplicated. |
| 53† | [menu_bar/\_\_init\_\_.py:185](../ConnectEd/widgets/window/menu_bar/__init__.py#L185), `state/place.py:339`, [symbol_pin.py:81](../ConnectEd/widgets/graphics/items/symbol_pin.py#L81) | **No pin can be added to a symbol.** The symbol editor shows the diagram's Place menu, the Pin action raises if triggered directly, and right-clicking an existing pin raises `NameError`. **Fixed:** the symbol editor has its own Place menu, right-clicking a pin works, and a pin is placed on the symbol's outline as a block pin is. A pin can also be dragged round the outline and deleted there. |
| 54 | (missing) | **No symbol can be placed from the UI or over MCP.** Instances come only from loading or pasting. REVIEW.md says this "appears to be missing"; it is. |
| 55† | [interaction/move.py:588](../ConnectEd/widgets/graphics/views/diagram/interaction/move.py#L588) | Dragging a label on a rotated item previews in the wrong direction. This affects every input port, since they are placed at 180°. On a mirrored item it also lands wrongly. **Fixed:** The label follows the pointer and lands there. So does one moved by its centre handle, which went wrong in the same way. |
| 56† | `items/mixin/handle.py` | Rotated rectangles cannot be resized correctly from their handles. Ellipses use the same code. **Fixed:** The handle follows the pointer and the opposite side stays put, also for blocks and when mirrored. Lines and polylines had the same fault in their own code, and a line's rotation was not saved: also fixed. |
| 57† | [views/diagram/\_\_init\_\_.py:91](../ConnectEd/widgets/graphics/views/diagram/__init__.py#L91) | Zoom and pan are reset each time a window is shown again, including after switching windows. Worth confirming on a real desktop. **Fixed:** Confirmed. A view is fitted to the sheet only when its window opens. The status bar shows the zoom of the active window. |
| 58† | `graphics/query.py:106` | Edit > Query raises when an item is selected. **Fixed.** Every kind of value is shown as text, as in the Properties dialog, and the window is read-only. A second error, raised when a diagram was closed after using Query, is fixed too. |
| 59† | `menu_bar/slots.py` | With a library window active, Select All, Properties, Query, Rotate and Theme are enabled but raise. Save is disabled. **Fixed:** Save, Save As, Close and Theme work with a library window active. Commands that need a diagram are greyed out, including Undo, Cut, Copy and Delete, which kept the last diagram's state. Changing the theme repaints every open window. |
| 60† | `views/diagram/private.py`, `interaction/place.py:210` | Smaller faults: Esc leaves the marquee and the pan cursor behind. Esc after a polyline's first click leaves an invisible polyline that is saved. Shift+marquee drops the existing selection. The Alt+click chooser raises. Zoom Area with no area zooms to 1%. **Fixed.** Esc, or starting another command, clears the marquee and the pan cursor. A marquee with Shift adds to the selection and with Ctrl toggles; Ctrl dropped the selection too. Dismissing the Alt+click chooser leaves the selection as it was. Zoom Area with no area does nothing. |

These navigator entries raise `NotImplementedError`: New Symbol, New Block, Duplicate and Delete on a library; Duplicate, Refresh, Replace and Delete on a diagram's symbol; and Copy and Paste with the navigator focused. The New and Delete buttons in the library window are not connected.†

### 3.4 Files, settings and start-up

| # | Where | Problem |
|---|---|---|
| 61 | [core/settings.py:331](../ConnectEd/core/settings.py#L331) | One bad stored setting stops the app starting every time, with no window or message. `mcp/port=auto` and `display/font_size=10.5` both do it. Only `--reset` recovers. **Fixed:** The bad value is logged and the default used. |
| 62 | [core/xml.py:64](../ConnectEd/core/xml.py#L64) | Unknown elements are dropped with only a log line, and the next save deletes them from the file. This matters as soon as FSM items exist: an older ConnectEd would strip them. Add the `Version` attribute that `FSM.md` proposes. **Fixed:** Files have a format version, on `<ConnectEd>`. When a file is from a newer version, or has parts that were not read, opening it says so, and saving over it asks first, with Save As as the default. The MCP tools do the same. What was inside an unknown element is no longer read as items of the diagram. Versions from before this fix still drop what they do not know. |
| 63 | [core/session.py](../ConnectEd/core/session.py) `saveAs` | Save As onto a file that is open as another document is allowed. The two documents then overwrite each other. **Fixed:** it is refused, and the message names the open document. |
| 64 | [core/utils.py:66](../ConnectEd/core/utils.py#L66) | File names are lower-cased on Windows: saving `MyDesign.sch.hdl.ce` creates `mydesign.sch.hdl.ce`. Use `normcase` for comparing paths only. **Fixed:** Case is ignored only when comparing paths (`samePath`). A file is opened under its name on disk, because saving renames it to the case it is saved with. |
| 65 | [diagram_doc.py:85, 111](../ConnectEd/domains/hdl/schematic/diagram_doc.py#L85) | Modified markers are wrong. A diagram loaded from a file never shows its asterisk, and an unopened symbol always shows one (an inverted test). **Fixed:** Both markers are right. |
| 66† | `diagram_doc.py:161`, `library_doc.py:85, 174` | Renaming in the navigator does not mark the document modified, so the new name can be lost. A saved library still shows as "Untitled". **Fixed:** a rename is an unsaved change. A library has one name, where the navigator showed one and the file held another. Renaming a symbol while its editor is open is no longer undone by the next commit. |
| 67† | `core/args.py`, `main.py` | A file name on the command line is ignored, as are mistyped options. `--mcp-port 99999` stops start-up with a traceback. **Fixed:** The files are opened at start-up. An unknown option or a bad port gives a message and stops. A bad `mcp/port` setting is reported in the Messages dock. |
| 68 | `core/xml.py` | Text containing a control character, such as a form feed, makes every save fail with "Unknown error" and does not say which item is at fault. The old file is kept. **Fixed:** Such characters are taken out when text is entered, by hand or over MCP, and again when the file is written. A form feed or vertical tab becomes a space, or a line break in block text. |
| 69 | `ai/tools/place.py` | The placing tools accept infinite and NaN coordinates (JSON `1e999` parses as infinity). Reject them in `_checkArg`. **Fixed:** Also integers too large for a float. |

### 3.5 Performance, saved files and the VHDL parser

| # | Where | Problem |
|---|---|---|
| 70† | [items/segment.py:154](../ConnectEd/widgets/graphics/items/segment.py#L154), `netlist.py:308` | **Labelled wires scale very badly.** With 200 labelled wires, Select All took 1 s and deselecting took 110 s. With 400, loading took 28 s. Every label lookup scans the whole scene. The `jarv` example (35 wires) is fine. Times are approximate, as the machine was busy. **Fixed:** the netlist keeps a list of the net labels, and rules out those away from the wire first. Timed again, deselecting 200 went from 81 s to 0.3 s, and loading 400 from 8.6 s to 5.4 s. Deleting many items at once, or undoing that, was slow for another reason: the grips of everything selected were hidden and shown again as each item went (`grips.py`). Now only the grips of items that join or leave the selection change: deleting 240 labelled wires went from 17 s to 0.6 s. |
| 71† | `scenes/diagram/xml.py` | Saving an unchanged file reorders its items, defaults and netlist, so version-control diffs are noisy. Undoing a delete can also change the stacking order. **Fixed:** the scene records the order in which items were added. Files are written in that order, with the netlist numbered from it, and undo puts an item or a block pin back at its old depth. The first save of an older file renumbers its netlist once. |
| 72 | [vhdl_visitor.py:228, 284](../ConnectEd/hdl/vhdl/vhdl_visitor.py#L228) | **The VHDL parser keeps only the first name in a list.** `clk, rst : in std_logic` gives `clk` and drops `rst`, with no error. Generics have the same fault. **Fixed:** each name is a port or generic, in the same group. |
| 73 | [vhdl_visitor.py:275](../ConnectEd/hdl/vhdl/vhdl_visitor.py#L275) | A port with no mode (`a : bit`, legal VHDL) makes the whole entity vanish, with only a printed warning. **Fixed:** it is an input, as the language says. `signal a : in bit` and VHDL-2019 mode views (`a : view master of bus_t`, read as mode `view`) lost the entity too, and are read now. |

### 3.6 Found since the review

| # | Where | Problem |
|---|---|---|
| 74 | [api/util.py:24](../ConnectEd/widgets/graphics/scenes/diagram/api/util.py#L24), `items/base_text.py` `_paint_selected` | `DiagramScene.bitmap()` raises `TypeError: Bad arguments` for each selected text or label. They are painted by a method that insists on a widget, and there is none when drawing to an image. Nothing in the app calls `bitmap()` yet, but an image export would. **Fixed:** they no longer need a widget. Selected items are still drawn in their selected colours. |
| 75 | `scenes/diagram/netlist.py` | A net can keep a stale name after a move or its undo. Put a port `z` and a tap on each other, with a net label `c` near them but not on them, then move all three and undo: the net is `c` until something else changes it, or the file is reopened. The items move one at a time, so the link between the pins is stretched under the label for a moment, and nothing names the net again when it shrinks. **Fixed:** the nets of wires that change shape are named again once the whole edit, undo or redo is done. So a wire that stretches onto a label, or off one, also gets the right name at once. Before, that took a reload. |
| 76 | [api/edit.py:254](../ConnectEd/widgets/graphics/scenes/diagram/api/edit.py#L254) | `editDelete` given an item's label, then undone, leaves the label on the sheet without its item, and saving then raises `ValueError`. Pressing Delete leaves labels out, so only a caller that passes the label itself, such as the `delete_items` AI tool, could cause this. The tool does cause it, with the ref of a selected label. **Fixed:** the label is deleted as the Properties dialog does it, and undo puts it back on its item. |
| 77 | `scenes/diagram/private.py` `_topItems` | Copy and Duplicate take the selected items in Qt's arbitrary order, so copies of overlapping items can be stacked differently from the originals. **Fixed:** they are taken in the order that the scene records (#71). The `duplicate_items` AI tool does the same. |
| 78 | [api/edit.py](../ConnectEd/widgets/graphics/scenes/diagram/api/edit.py) `editDelete`, `editCut` | In the symbol editor, Select All and then Delete or Cut removes the symbol's outline and its pins, so there is nothing left to put pins on. **Fixed:** both leave the outline alone, with its pins unless they are selected themselves. Copy leaves the outline out too, as it would paste as a placed symbol. |
| 79 | `views/diagram/private.py` `_siblingEdgePins` | Dragging several selected pins puts the first of them under the pointer, and Qt lists selected items in no order, so the pins can jump and a different one than was grabbed follows the pointer. **Fixed:** the pin that was grabbed comes first. |
| 80 | [items/symbol.py](../ConnectEd/widgets/graphics/items/symbol.py) | Right-clicking a placed symbol, or the outline in the symbol editor, raises `NotImplementedError`, so there is no menu: neither class has `ctxMenuItems`. **Fixed:** Both have a menu now, with **Properties...**, and **Add Pin...** for the outline. A symbol has no colors or lines of its own to change, so there is no **Appearance...**. |
| 81 | [items/port.py](../ConnectEd/widgets/graphics/items/port.py) `ctxMenuItems` | **Edit...** in a port's menu raises. The action passes its `checked` flag to `editPort`, which wants a port. **Fixed:** It edits the port whose menu it is. |
| 82 | [items/text.py](../ConnectEd/widgets/graphics/items/text.py) `TextState` | Every change to a text item from its menu raises: **Edit...** when accepted, **Origin**, **Alignment** and **Mirror**. The saved state is built without its `text` and `block`, and **Origin** also passes a name where a `RectHandleId` is wanted. **Fixed:** All of them work, and undo. **Edit...** also edits the item whose menu it is, not whatever is selected, and keeps a change between a line and a block of text, which it dropped. |
| 83 | [dialogs/private.py](../ConnectEd/widgets/dialogs/private.py) | **Appearance...** raises `Line themes differ` when items of different kinds are selected, as after Select All. **Fixed:** A setting that differs between the items is shown without a value, and stays as it is on each unless a new one is chosen. |
| 84 | [api/edit.py](../ConnectEd/widgets/graphics/scenes/diagram/api/edit.py) | **Rotate CW** and **CCW** raise `Bad item` in the symbol editor when the outline is selected, as after Select All. **Fixed:** Rotate leaves the outline alone, and turns whatever else is selected. |
| 85 | [widgets/menu.py](../ConnectEd/widgets/menu.py) `addEntries` | A submenu is deleted before the menu opens, as nothing keeps it. So a library's menu in the navigator has no **New**. **Fixed:** The submenu belongs to its menu. **New > Symbol** and **New > Block** now show, but are still not implemented. |

## 4. Project health

| Check | Result on 2026-12-22 |
|---|---|
| `pytest` | 357 passed in 56 s, 3 slow tests deselected (not run) |
| `ruff`, `coding_style.py` | Clean |
| `mypy` | 179 errors in 68 files. Not in CI. |
| `cruft.py` | 25 unused names (`PropertiesDelegate` has been in use since #47 was fixed). Check the list before deleting from it. |
| CI | **Manual only** since 5 December (`5b57fa61`) |

**What is good:**
- Undo of property edits is reliable: 1378 edit-and-undo checks found only rounding noise.†
- Failed and truncated files are handled properly.
- The MCP server is careful about threads, tokens, argument checks and user confirmation.

**Housekeeping:**
- The old 162 MB `ConnectEd.log` is still in the repo root and can be deleted.
- `TODO.md` has not kept up; this list and REVIEW.md are the real backlog.

### Corrections to REVIEW.md

| REVIEW.md says | Now |
|---|---|
| CI runs the checks (status notes, §1, §2) | The workflow is disabled except by hand. |
| #1 Properties fixed | It opens, but edits only text (#47). That also limits #24. |
| #10 Duplicate fixed | Only Ctrl+drag works, and only without labels (#52). |
| #21, #26 polylines fixed | Arcs still move or disappear (#34). |
| #27, #28, #30 symbol commit fixed | True in a library. In a diagram, the UI fails before reaching the fix (#31). |
| #29 library name fixed | The file is right; the navigator still shows "Untitled" (#66). |
| §4 unsaved changes handled on quit | Not for libraries (#36) or symbols edited in a diagram (#31). |
| §5 "There is no file … access" | The MCP document tools open and save files at any absolute path. Overwriting a different file asks first. |

## 5. The uncommitted design documents

These are thorough and worth committing. Machine fences, assignment-only actions, one shared plan for both languages, and the Qt-free core are all sound choices.

### 5.1 `EXPRESSIONS.md`: rules that break the promise

The document promises that a portable expression means the same in both languages. I ran its printing rules in NVC 1.24 and Questa 2025.2. These do not hold:

| Expression | VHDL | Verilog | Needed |
|---|---|---|---|
| `count + STEP == 0`, with `count` = 255 (8 bits) and parameter `STEP` = 1 | true (wraps at 8 bits) | **false** (the 32-bit parameter widens the sum) | Size a parameter to the other operand when it is used in arithmetic. |
| `s < 5`, with `s` signed and equal to -16 | true | **false** if printed as `8'd5`, which makes the comparison unsigned | Say that literals next to signed values print as `8'sd5`. The table shows only unsigned ones. |
| `s[7:4] < 0`, with `s` signed | true | **false** (a Verilog slice is always unsigned) | Wrap signed slices in `$signed()`. Concatenations of signed values need the same.‡ |
| `resize(s, 4)`, with `s` = `10000101` | `1101` (keeps the sign bit) | `0101` if truncated | Define narrowing of signed values, or refuse it. |
| `resize(v, 16)` on a plain vector | **does not compile** in `numeric_std` | works | Print it through `unsigned`. |
| parameter `0xFFFFFFFF` | **does not compile** (`integer` is 32-bit signed) | works | State the integer range and check against it. |

‡ From the language rules; I did not simulate it.

Also:
- **Parentheses.** The checker must reject `a & b == c` but accept `(a & b) == c`, so the parser has to record where parentheses were. The grammar does not say so.
- **Good candidates for the first tests.** Every row above should become an equivalence test in Phase 1a. `FSM.md` schedules part of that test for Phase 1c, which is too late.

### 5.2 `FSM.md`: gaps to settle first

1. **Counters default to a combinational loop.** An unmarked signal is combinational (§3.5), so an action such as `cnt = cnt + 1` feeds back on itself. Make it an error for a combinational target to read itself.
2. **Registered outputs disagree at reset.** With the proposed timing (Q16), a registered output shows its reset value until the first clock edge, even if the initial state's action says otherwise. Add a check that the two match.
3. **Registers without a reset value are only "info" (M005).** In a process with an asynchronous reset, such a register usually gains an unintended enable driven by reset. Make it a warning, or put those registers in a separate process.
4. **State actions silently override entry actions.** The state block is applied last, so an entry assignment to the same registered target never shows. A008 should be a warning in that case.

**Text that is out of date or contradicts itself:**
- §3.4 still says action expressions are "verbatim text in the diagram's language", which D3 replaced.
- `ParameterItem` is used throughout, although §3.5 says the Parameters dialog and table replace it.
- §2 describes the spreadsheet window, which has been deleted.
- §2, §4.9 and §5 rely on CI running. It is not.

The document is now 106 KB, with nine drafts of history in it. Before coding starts, split it: a short specification, a decision log, and the tool survey as an appendix. Keep the planned `FSM_SEMANTICS.md` as the part that tests refer to.

### 5.3 `PARAMETERS.md`: too short to build from

It needs answers to these before Phase 0:
- **Type.** `FSM.md` needs a type for each parameter; the proposed table has no such column.
- **Definitions and overrides.** A diagram *defines* parameters with defaults; a placed block or symbol *overrides* them. The document treats them as one thing.
- **Scope and order.** May one parameter's value use another? If so, cycles must be detected.
- **Storage and undo.** What the file format looks like, and whether a dialog edit is one undo step.

## 6. How this was done

I read the core, MCP, HDL and document code and the design documents, and ran every check in §4. Three review agents each took part of the rest: scenes and netlist; views and items; documents, dialogs and windows. I re-ran their most serious findings before including them.

Not covered: the slow text-geometry tests, Python 3.11, Linux and macOS, and pasting symbols between documents. The new bugs were reproduced offscreen, not by hand on a desktop. No application code was changed.
