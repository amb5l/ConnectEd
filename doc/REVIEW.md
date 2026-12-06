# ConnectEd repository review

Review date: 2026-12-01. Branch `dev` at `c4d110d1`. Brought up to date on 2026-12-06 at `f31e2a3e`.

**Method:** I read the code by hand, ran ruff, mypy, `tools/coding_style.py` and pytest, and spot-checked the high-severity findings against the source. Line numbers in the findings are as of the review commit. Each section has a status note that says what has changed since; where a finding and its status note disagree, the status note is right. "Probable" means I traced the issue but did not reproduce it.

## Summary

ConnectEd is a PyQt6 schematic editor for HDL designers. It has about 45k lines of handwritten Python plus about 30k lines of ANTLR-generated VHDL parser.

> **Status (2026-12-06).** The three problems below are as found on 2026-12-01. Where they stand now:
> - **The test suite runs.** 339 tests pass, ruff and the style checker are clean, and a CI workflow runs all three (§1).
> - **The broken features are fixed.** Of the 30 bugs in §3, 27 are fixed. #29 is partly fixed: New, Duplicate and Delete symbol are not implemented. #2 and #16 are open: both are the Properties dialog's Grid/List switch and tab order, which is feature work more than a fix.
> - **Data safety (§4) and the AI tool layer (§5.1) are done.** The in-app chat is gone (§5.2).
> - **The README still promises more than the code delivers** (§6). Nothing there has changed.
>
> What is left, roughly in order of value:
> 1. Reword the README, or build the HDL features it promises (§6).
> 2. ~~Cap the log file (§2).~~ Done.
> 3. The open items in §3: #2, #16 and the rest of #29. Placing a symbol instance from the UI also appears to be missing.
> 4. ~~Packaging (§8).~~ Done.
> 5. ~~The small faults and the dead code in §7.~~ Done. `tools/cruft.py` lists 25 more unused names to go through.
> 6. The mypy backlog (§1).

**Strengths:**
- The diagram core is well layered. Scene API calls take `undoable=` and go through `QUndoCommand`s. A networkx `Netlist` tracks connectivity. Interactions preview changes on a private undo stack, roll back, and then replay as real commands.
- Typing discipline is strong: `@checked`/typeguard, `@override`, Protocols, and a custom style checker that passes cleanly.

**Problems:**
- **The test suite does not run.** 8 of 67 test modules fail to import. 3 tests fail. The run then aborts the Python process with a native crash.
- **Several user-facing features are broken.** These include Properties…, Select All, Rotate from the context menu, wire placement ending on a terminal, the library preview, and Anthropic tool use. A suite that passed would have caught most of them.
- **The README promises more than the code delivers.** There is no Verilog support at all. Nothing exports HDL. The VHDL parser is not wired into the application.

Suggested order of work:
1. Get the tests green and run them in CI.
2. Fix the confirmed bugs in §3.
3. Fix data safety (§4).
4. Fix the AI tool layer (§5.1). This is Phase 0 of [AI_MCP.md](AI_MCP.md). Fix the provider and chat bugs (§5.2) only enough to keep the chat usable until it is retired.
5. Delete the dead code.

Steps 1 to 4 are done. Step 5 is not: see §7.

---

## 1. Tooling status

> **Status (2026-12-01): addressed.** The default suite now passes: 162 tests in about 40 s. The slow text-geometry matrix is marked `slow` and also passes, in about 11 min. Ruff is clean. `.github/workflows/tests.yml` runs the style checker, ruff and pytest on Windows with Python 3.11 and 3.14. That workflow has not run yet, and 3.11 is untested locally. mypy is unchanged. The changes, against the findings below:
> - **Stale modules:** ported to the current APIs. Two pieces are gone: the dead `gen_rectangle_place.py` generator, and a check that assumed default label layout in a deleted example file.
> - **Test failures and the crash:** the failing tests and the `__new__` crash are fixed. Five more widget tests that had never run were also brought up to date.
> - **GUI test crash:** a failing scripted test now gives a traceback instead of aborting the process. `main()` holds the exception and re-raises it after shutdown. The GUI test also exposed two real `Menu.getSubMenus`/`getActions` bugs, now fixed.
> - **Arguments:** parsed in `main()` (`core/args.py`), so `pytest -x` works.
> - **Settings isolation:** the `CONNECTED_SETTINGS_DIR` variable redirects settings, and the scripted tests run in subprocesses.
> - **Session app:** a single `ConnectEdApp` is created per test session.
>
> See [tests/README.md](../tests/README.md).

> **Status (2026-12-06).** The default suite is now 339 tests, all passing, with 3 `slow` tests deselected. The checks today:
>
> | Check | Result |
> |---|---|
> | `tools/coding_style.py` | Clean |
> | `ruff check` | Clean |
> | `mypy ConnectEd` | 180 errors in 69 files. Not in CI. |
> | `pytest` | 339 passed, 3 deselected |
> | CI | `.github/workflows/tests.yml`: style checker, ruff and pytest on Python 3.11 and 3.14 |
>
> The one recommendation not taken up is the last: mypy is still strict and still has a backlog nobody reads. Either fix it down to zero and add it to CI, or relax the config until it is clean and tighten it module by module.

The table and the pytest findings below are as found on 2026-12-01.

| Check | Result |
|---|---|
| `tools/coding_style.py` | Clean (0 in every category) |
| `ruff check` | 2 findings (B027, B010) |
| `mypy ConnectEd` | **179 errors in 74 files**, despite `disallow_untyped_defs = true`. For example, `library_doc.py:402` assigns a `SymbolView` to a `LibraryBrowser` variable. mypy also reports two unused overrides in `pyproject.toml`. |
| `pytest` | **Does not complete** (details below) |
| CI | None (no `.github/`, no other CI config) |

### pytest

**Import errors (8 modules).** These tests import modules that no longer exist:
- `ConnectEd.core.db` (3 modules)
- `ConnectEd.widgets.graphics.scenes.drawing` (3 modules)
- `TextBlockRenderer` from `items.text` (1 module)
- `toolError` from `ai.refs` (1 module)

**Failures:**
- `ai/test_session_prompt.py::test_connected_session_seeds_system_prompt`
- `ai/test_tools.py::test_get_items_returns_requested_properties`
- `ai/test_unbound_chat.py::test_unbound_session_has_no_provider`

**Native crash.** The process exits with `0xC0000409` (fail-fast) at two points:
- When it reaches `tests/unit/core/` after the AI tests have run. Each core test passes on its own, so the crash depends on test order. The likely cause is a Qt object that outlives its test.
- Immediately, in `tests/integration/test_scripted_gui.py`.

**`pytest -x` cannot be used.** [core/args.py](../ConnectEd/core/args.py) calls `parser.parse_known_args()` on `sys.argv` when it is imported. Pytest's own `-x` matches the app's `-x/--exec SCRIPT` option, argparse exits, and pytest fails with an INTERNALERROR. Parse arguments in `main()`, not at import.

**Tests overwrite real settings.** The integration tests run `main()`, which saves to the developer's real `QSettings(ORG_NAME, APP_NAME)`. Running them overwrites the developer's MRU list and window geometry.

**Recommendation:**
- Delete or port the 8 stale modules.
- Isolate QSettings in tests with `QSettings.setPath` or a test organisation name.
- Use one `QApplication` per session, with explicit teardown.
- Add a CI job that runs ruff, the style checker and `pytest tests/unit`.
- Lower mypy strictness or fix the backlog. A strict config with 179 errors gets ignored.

---

## 2. Repository hygiene

> **Status (2026-12-06): partly done.**
> - **Log file: done.** The log is now in the per-user data directory (on Windows `%LOCALAPPDATA%\ConnectEd\ConnectEd.log`), capped at 1 MB with three older files kept. It records INFO and above, or DEBUG with `--dev`. `main()` starts it, so importing the app writes no file. The old 162 MB file in the repo root is no longer written to and can be deleted.
> - **Scratch files: done.** `tests/scratch_xor_move.py` is no longer tracked. The ignored `scratch_*.log` files are still there.
> - **`hdl/export/`: open.** Still empty and untracked.
> - **Python versions: done.** CI runs 3.11 and 3.14, and the `pyproject` classifiers list 3.11 to 3.14.
> - **`TODO.md`: open.** It is still a handful of lines, some marked DONE. The source has 37 TODO/FIXME comments.

- **`ConnectEd.log` is 160 MB** in the repo root. [core/log.py:52](../ConnectEd/core/log.py#L52) creates an append-mode `FileHandler` at DEBUG level when the module is imported. The path is relative to the current directory and the file is never rotated or capped. Use a `RotatingFileHandler` in a per-user location (`QStandardPaths.AppDataLocation`), and default to INFO. This also matters for security: see §5, item 4.
- Scratch files are committed or left in `tests/`:
  - `tests/scratch_xor_move.py` is committed.
  - `scratch_*.log` files sit in `tests/` (ignored by git).
- `hdl/export/` exists on disk but is empty and untracked.
- The README says Python 3.11+, and `pyproject` classifiers list 3.11 and 3.12. The project `.venv` is **Python 3.14**, so nothing tests the stated minimum.
- `TODO.md` is three lines. The real backlog is the `NotImplementedError` stubs and the 38 TODO/FIXME comments in the source.

---

## 3. Confirmed functional bugs

I confirmed each of these in the source or by running it.

### Editing and interaction

| # | Location | Problem |
|---|---|---|
| 1 | [dialogs/properties/editor.py:54-74](../ConnectEd/widgets/dialogs/properties/editor.py#L54) | `_buildControlLayout()` reads `self._grid_widget` and `self._bush_widget` before they are assigned. Every **Properties…** action raises `AttributeError`. **Fixed:** the combo is filled after the widgets exist. |
| 2 | [dialogs/properties/editor.py:141](../ConnectEd/widgets/dialogs/properties/editor.py#L141) | `_main_widget` is reassigned before `replaceWidget(self._main_widget, widget)`, so the call replaces the widget with itself. Grid/List switching does nothing. The six button handlers are empty stubs. |
| 3 | [views/diagram/interaction/place.py:359-372](../ConnectEd/widgets/graphics/views/diagram/interaction/place.py#L359) | Wire placement: `completed` is `False` on every path. When a wire reaches a terminal, the preview is cleaned up but the interaction stays live. The next click draws a wire from stale points. **Fixed:** both finishing paths return `True`. |
| 4 | [views/diagram/menu.py:89-92](../ConnectEd/widgets/graphics/views/diagram/menu.py#L89) | `host.editRotateCW(items, rpos)` is called positionally. The `@withScene` wrapper's signature is `(self, scene=None, *args)`, so `items` is bound to `scene`. Context-menu Rotate CW/CCW is broken. It also passes `items`, not `top_items`. `editRepeat` has the same `withScene` problem. **Fixed:** the menu passes `top_items` by keyword, and `editRepeat` no longer takes a scene. |
| 5 | [scenes/diagram/api/edit.py:213-217](../ConnectEd/widgets/graphics/scenes/diagram/api/edit.py#L213) | `items.remove(item)` runs while iterating over `items`, so the element after each removed one is skipped. **Fixed** in the §4 work: the list is filtered instead. |
| 6 | [scenes/diagram/api/edit.py:52](../ConnectEd/widgets/graphics/scenes/diagram/api/edit.py#L52) | `editSelectAll` raises `NotImplementedError` but is wired to **Edit → Select All**. The same applies to `editSelectArea`, and to tap rotate in the context menu. **Fixed:** `editSelectAll` selects every top-level item, emitting `selectionChanged` once, and does nothing while an interaction is in progress. Select Area already worked through the view's marquee states; only the scene's unused `editSelectArea` stub raised, and it is removed. The Tap tool now rotates like the Port and Gate tools (`RotateItemMixin`), and a placed tap's Rotate menu goes through `view.editRotateCW`, so it can be undone. Tested through the menus over MCP (`test_mcp_app.py`). |
| 7 | [scenes/diagram/api/edit.py:116-128](../ConnectEd/widgets/graphics/scenes/diagram/api/edit.py#L116) | `editCut` deletes with a plain `CmdDelete`. Cut segments and wired gates leave netlist nodes and edges that are no longer in the scene. `editDelete` handles this correctly. **Fixed:** `editCut` copies and then calls `editDelete`. `editDelete` was only correct for segments: deleting a wired port or gate left its wire attached to a pin node that had left the scene. It now detaches such wires first (`detachFixedNode`), so each ends on a free node where the pin was. Deleting a block pin on its own used to delete the wires attached to it, which was inconsistent with this. **Now the same:** its wires stay, ending on a free node where the pin was. |
| 8 | [scenes/diagram/netlist.py:579](../ConnectEd/widgets/graphics/scenes/diagram/netlist.py#L579) | Bus ranges are parsed with `suffix.split(':')` and evaluated with no variables. A label such as `data[WIDTH-1:0]` raises an error partway through `_resolveSubnet`, inside an undo command, and leaves the netlist half-updated. **Fixed:** ranges are compared by `_rangesAgree`. Ranges that evaluate are compared by width and direction as before. A range that uses a parameter, or is malformed, cannot be evaluated here, so it agrees only with a range written the same way (spaces ignored); otherwise the net's range is left unresolved. Nothing raises. |
| 9 | [library/preview.py](../ConnectEd/widgets/library/preview.py) | The pane creates a plain `QGraphicsScene`, but the view requires a `LibraryPreviewScene`, so every library list selection raises `RuntimeError("Bad scene")`. Once that is fixed, `setSymbol` would `clear()`, which deletes the previously previewed item, and would move the library's own symbol definition out of its real scene. **Fixed:** the pane uses a `LibraryPreviewScene`, which is now a `SymbolScene` (symbol items draw with a diagram scene's resources) and shows a copy of the selected definition. The library's own definition is never put in a scene. The preview is fitted to the symbol with its pins and labels, and refitted when the pane is resized. Rows 19 and 20 had to be fixed for the copy to work. |
| 10 | Paste of wires (probable) | `"Segment"` deserialises through the generic `fromXml`, which creates a segment with no nodes. `EditPasteInteraction` then adds it with `addItems`, so it never enters the netlist. The handling in `scene.editPaste` ([api/edit.py:146-186](../ConnectEd/widgets/graphics/scenes/diagram/api/edit.py#L146)) builds `xref` and then discards it. **Fixed, and it was worse than stated:** `SegmentItem` takes no `fresh` argument, so the generic `fromXml` raised `TypeError` and a paste with any wire on the clipboard pasted nothing. Duplicate failed the same way in `clone()`. Wires now paste and duplicate as `SegmentPastePreviewItem` lines, and `scene.addPasted` turns each into a real segment with `addSegment`, after the other items, as one undo step. Also fixed: `copy_pos or pos` ignored a copy origin of exactly (0, 0), because `QPointF(0, 0)` is falsy. The unused `scene.editPaste` is still there for the dead-code pass. |

### Text items

| # | Location | Problem |
|---|---|---|
| 11 | [items/base_text.py:307](../ConnectEd/widgets/graphics/items/base_text.py#L307) | `setBlock` detaches the old renderer with `setParentItem(None)` without removing it. It stays in the scene as an orphaned top-level item. **Fixed:** `setBlock` removes the old renderer from the scene after unparenting it. In practice the orphan only lasted while something still referred to the old renderer: once unparented it belongs to Python, and is deleted with its last reference. So it was seen only when a reference was held or collection was delayed. |
| 12 | [items/base_text.py:496-514, 690-701](../ConnectEd/widgets/graphics/items/base_text.py#L496) | Resize and **Auto Width/Height** take the size from `_brect`, which includes padding, but `_width`/`_height` exclude it. With padding set, the box jumps when it switches from auto to fixed size. Auto Width/Height also skip the undo path. `net_label.py:217-228` has the same issue. **Fixed:** `contentWidth()`/`contentHeight()` give the drawn size less padding, which is what `Width` and `Height` hold. Resize and Auto Width/Height use them, so the box no longer grows by the padding. Auto Width/Height are one undo step each (an edit of the `Width` or `Height` property), and the three copies of the menu entries (text, label, net label) are one, `autoSizeActions`. |

### Spreadsheet

| # | Location | Problem |
|---|---|---|
| 13 | `window/spreadsheet.py` | The code that builds the models is commented out, so `_tab_models[...]` raises `KeyError`. Nothing constructs `SpreadsheetSubWindow`, so all 788 lines are dead. Delete the file, or rebuild it on `widgets/table/`, which already has the zoom and sort logic. **Fixed by deleting the file.** The Place menu's check for a spreadsheet window, the only reference to it, is gone too. A table editor should be built on `widgets/table/`. |

### Found while fixing the above

| # | Location | Problem |
|---|---|---|
| 14 | [items/grip.py:205-210](../ConnectEd/widgets/graphics/items/grip.py#L205) | `ResizeGripItem.ctxMenuItems` starts with `raise NotImplementedError("Need Label support")`, and the code after it never runs. Right-clicking any resize grip raises inside `contextMenuEvent`, which aborts the application. Rectangles, ellipses and blocks have resize grips at their corners and edge midpoints, so this is easy to hit. **Fixed:** the `raise` is gone. Two more faults were behind it. `MoveGripItem`'s Slide/Move lambdas took the item as a defaulted parameter (`lambda i=item:`), which `QAction.triggered` filled with its `checked` flag, so Slide/Move on any move or resize grip also aborted. Block-pin grips offered Resize, Slide and Move through the generic grip move, which cannot move an edge-located pin. They now offer Slide and Move through `editMovePins`, the same interaction dragging uses. Every grip action on every item type was checked by running it. |
| 15 | [domains/hdl/fsm/diagram_doc.py](../ConnectEd/domains/hdl/fsm/diagram_doc.py) | `HdlFsmDiagramDoc` is registered as a document type but implements none of `Doc`'s 17 abstract methods. `Session.new` raises `TypeError: Can't instantiate abstract class`, so **File → New → HDL State Diagram** fails, probably aborting the application because it happens inside a slot. Implement the methods or unregister the type until it exists. **Addressed:** state diagrams are a planned feature ([FSM.md](FSM.md)). Until then the type stays listed but is marked unsupported (`DocType.unsupported`): New and Open show "State Diagrams are not currently supported.", and `Session.new` raises `NotImplementedError` with that message. |
| 16 | [dialogs/properties/editor.py:192-223](../ConnectEd/widgets/dialogs/properties/editor.py#L192) | `PropertiesEditorTabWidget` sorts tabs with `_TAB_ORDER.index(name)`, but `_TAB_ORDER` holds plural names ("Rectangles") and `description()` returns singular ones ("Rectangle"), so it raises `ValueError`. It is only reached when the dialog gets several item types at once, which the app never does today: `DiagramViewStateEditItemProperties` accepts exactly one item. |
| 17 | [items/mixin/transform.py:98-101](../ConnectEd/widgets/graphics/items/mixin/transform.py#L98) | `ItemTransformMixin.onPositionChanged` notifies the `X` and `Y` properties, but `LineItem` has `X1`/`Y1`/`X2`/`Y2`, so any change to a line's position raises `KeyError: 'X'` inside `itemChange`. Adding a line to a scene, dragging its endpoints and moving it all hit this, and it aborts the process (confirmed: exit 0xC0000409). **Fixed:** `LineItem` overrides `onPositionChanged` to notify `X1`/`Y1`/`X2`/`Y2`. |
| 18 | [items/base_text.py](../ConnectEd/widgets/graphics/items/base_text.py) | Resizing a text item or label from a resize grip by (+20, +20) leaves it with a 0×0 bounding box, and undo restores a fixed 20×20 box rather than the original auto size. Seen through the grip menu's Resize, which uses the same interaction as dragging a grip. Probably related to #12; not yet checked by hand. **Fixed, and it was two things.** The empty box is not a fault: the first resize grip is the top-left one, and dragging it by (+20, +20) shrinks the text, whose height stops at 0. The undo was the fault: `BaseTextItem` named `TextResizeGripItem`, which saves the size, as its `_RESIZE_GRIP_CLS`, but nothing read that attribute, so text items got plain resize grips and undo only moved the grip back. That left a fixed size where there was an automatic one, and a size that had stopped at 0 came back wrong. Text items now use the grip, which saves and restores the item's position, `Width` and `Height` exactly. |
| 19 | [items/symbol_pin.py](../ConnectEd/widgets/graphics/items/symbol_pin.py) | `SymbolPinItem` inherited the free-position properties (X, Y, Rotation, MirrorH, MirrorV) from `PortPinPathItem`, but it is placed by edge and offset: reading X or Y raises, and it has no `mirrorH`. So copying or saving any symbol definition that has pins raised, including opening one for editing. **Fixed:** symbol pins have the same position properties as block pins (Edge, Offset). |
| 20 | [items/symbol.py](../ConnectEd/widgets/graphics/items/symbol.py) | `clone()` of a symbol did not copy its outline, which is not a property, so the copy had an empty rectangle. The symbol editor opens on such a copy. **Fixed:** `SymbolBaseItem._cloneAfter` copies the rectangle. |
| 21 | [items/symbol.py](../ConnectEd/widgets/graphics/items/symbol.py), [items/mixin/clone.py](../ConnectEd/widgets/graphics/items/mixin/clone.py) | A symbol's outline size is not written to XML (`toXml` writes no width or height), and `clone()` copies only pins and property labels, so any lines, rectangles, ellipses, polylines or text drawn inside a symbol are missing from the copy the editor and the library preview show. Symbol libraries cannot be relied on until both are done. **Fixed, with a third fault found on the way.** A definition has `Width` and `Height` properties, so its outline is written to XML and read back before its pins (an instance has neither: it takes its outline from its definition). `clone()` copies the graphics inside a symbol (`SymbolBaseItem.decorations()`), and so does `toXml`, which wrote none of them although `fromXml` read them. The third fault: saving from the symbol editor copies the edited symbol back with `SymbolDefinitionItem.syncFromDefinition`, which copied the outline and pins only, and unparented every other child without removing it from the scene. It now replaces the outline, pins and graphics, and leaves the properties and labels alone. Rows 27 and 28 are what still stands between this and a usable symbol library. |
| 22 | [scenes/diagram/cmd/__init__.py:329-352](../ConnectEd/widgets/graphics/scenes/diagram/cmd/__init__.py#L329) | Rotate CW/CCW on a selection that includes a wire segment raises `TypeError("Bad item")` inside the undo command: `CmdRotateCW` requires every item to be an `ItemTransformMixin`, and a segment is not. Reachable with a marquee selection, and now with Select All followed by `]`. As a first step, Rotate on several items now turns them as a group from the keys and the Edit menu too, about their centre; the context menu still pivots about the point it was opened at. Both pivots are snapped to the grid if snap is on; see `_rotateTargets` in `views/diagram/api/edit.py`. **Fixed:** `_editRotate` in `scenes/diagram/api/edit.py` turns a group the way Move moves one: the selected wires are deleted and redrawn where the turn takes them, unselected wires are detached from the items that turn, and it is all one undo step. A selection with a wire in it always turns as a group. The MCP `rotate_items` tool refuses wires unless `about` is given. One wired item turned in place is row 23. |
| 23 | [scenes/diagram/cmd/__init__.py:271](../ConnectEd/widgets/graphics/scenes/diagram/cmd/__init__.py#L271) | Rotating one wired item in place (no pivot) does nothing about its wires: they are neither detached nor redrawn. After turning a wired gate, `get_wires` reports every wire at its old end points although the gate's pins have moved, and no error is raised. Group rotation handles this (row 22); the in-place path should detach the wires the same way, or re-route them. **Fixed:** `_editRotate` detaches the wires from each pin that the turn moves, in the same undo step, so they are left where they were drawn, ending on free nodes, as Move leaves them. An item turns about its own origin, so a pin at the origin does not move and keeps its wire: a port's pin, and a gate's output pin. |
| 24 | [ai/tools/items.py](../ConnectEd/ai/tools/items.py), [dialogs/properties/](../ConnectEd/widgets/dialogs/properties/) | Changing a wired item's X, Y, Rotation, MirrorH or MirrorV as a property (MCP `set_properties`, and so presumably the Properties dialog) moves its pins without doing anything about its wires, as row 23 did. After setting X, Rotation or MirrorV on a wired gate, `get_netlist` still reports every net connected to the gate although the wires end where the pins used to be. The property setters should detach the wires from pins that move, as Rotate now does, or the edit should go through the scene's move and rotate calls. **Fixed:** `scene.editProperty`, which both `set_properties` and the Properties dialog's `editProperties` go through, detaches the wires from each pin that the edit moves, in the same undo step, so they are left where they were drawn, as Move and Rotate leave them. Which pins move depends on the property and the item, so for an item that has wires the edit is tried and taken back to find out. A pin that does not move keeps its wire. |
| 25 | [items/gate.py:271](../ConnectEd/widgets/graphics/items/gate.py#L271) | A logic gate's `Inputs` property only takes effect when the gate is built: `setInputs` creates the input pins only if there are none yet. Setting `Inputs` afterwards (from `HH` to `HHH`, say) changes nothing, neither the number of pins nor their inversion, and reports no error; the property reads back as `HH`. Either rebuild the pins (detaching wires from any that go) or make the property read-only after construction. **Fixed:** `setInputs` rebuilds the input pins and the gate's outline, so a gate whose `Inputs` is changed matches one placed with that many inputs. An input pin is the same object whenever the gate has it (pins the gate no longer has leave the scene and are kept), so undo brings back the pin, its ref and its wire. Wires on pins that move or go are detached first by the row 24 step and stay where they were drawn. A value that is not 2 to 99 letters `H` or `L` is refused: `set_properties` returns an error, and the setter logs one and changes nothing. Not changed: the Properties dialog does not check the value before applying it, and `Output` (and a buffer's `Input`) still treat anything other than `L` as `H`. |
| 26 | [items/polyline.py:204](../ConnectEd/widgets/graphics/items/polyline.py#L204) | `PolylineItem` names `PolylineResizeGripItem`, which saves the vertices, as its `_RESIZE_GRIP_CLS`, but nothing reads that attribute (`ItemRectHandlesMixin.handleGripType` always returns `ResizeGripItem`), as was the case for text (row 18). So undo of a polyline resize from a grip only moves the grip back, which may not restore the vertices exactly. Either read `_RESIZE_GRIP_CLS` in `handleGripType`, as `BaseTextItem` now does, or delete the class. **Fixed, after confirming it:** dragging a grip past the opposite side (the top-left grip by (+200, +200), say) and undoing left the polyline at a different size. `ItemRectHandlesMixin.handleGripType` now returns the item's `_RESIZE_GRIP_CLS` where it names one, so polylines get `PolylineResizeGripItem`, and text items no longer need their own override (row 18). That grip now saves and restores the item's position and vertices exactly, where it used to move the grip back first. |
| 27 | [scenes/symbol.py](../ConnectEd/widgets/graphics/scenes/symbol.py), [domains/hdl/schematic/library_doc.py:346](../ConnectEd/domains/hdl/schematic/library_doc.py#L346) | A line, rectangle, ellipse, polyline or text drawn in the symbol editor is added to the editor's scene as a top-level item beside the symbol, not as a child of it. Saving copies back only the symbol and its children, so the drawing is lost (confirmed: after `addItems` on a `SymbolScene` the item has no parent and the symbol has no decorations). Graphics reach a symbol today only by being in its XML. Making drawn items children of the symbol is a design decision: Delete, Move and selection in the scene all work on top-level items and skip children, and a child's position is relative to the symbol. The alternative is to keep them top-level in the editor and gather them into the symbol on save. **Fixed, by gathering on save.** `SymbolScene.forEditing` opens the editor on a copy with its graphics lifted out beside it, where they can be selected, moved and deleted like anything else drawn there. `SymbolScene.editedSymbol` returns a copy with the graphics beside the symbol gathered back inside it, placed relative to it, and `SymbolsMixin.commitSymbol` takes that copy back. The three places that opened or committed a symbol (two in `library_doc.py`, one in `diagram_doc.py`) use these. |
| 28 | [items/symbol.py](../ConnectEd/widgets/graphics/items/symbol.py) | Saving from the symbol editor does not copy back the symbol's properties or its labels: after renaming the edited copy and moving its Name label, the library's definition has the old name and the label where it was (confirmed). Before row 21's fix the labels were worse off: they were unparented and dropped. Copying a changed Name back also has to rename the symbol in its library (`renSymbol`). **Fixed:** `syncFromDefinition` also takes the edited copy's properties and their labels. The name is taken by `commitSymbol`, which renames the symbol in its library; if another symbol already has the name, it logs a warning, keeps the old name and takes everything else. `renSymbol` could not have worked: it raised whenever the symbol's current name was in the table, which it always is, and never set the name on the symbol. It now refuses only a name that is taken, keeps the symbol's place in the order, and sets the name. |
| 29 | [domains/hdl/schematic/library_doc.py:74](../ConnectEd/domains/hdl/schematic/library_doc.py#L74) | `isClean` tests `subject.name() not in self._modified`, but `_modified` holds symbols, not names, so the test is always true and a committed but unsaved symbol looks clean. Also not done in the symbol editor's save path: a rename refused by `commitSymbol` is only logged, with the editor still showing the new name, and instances already placed in diagrams are not refreshed from a changed definition here. The library's New, Duplicate and Delete symbol handlers raise `NotImplementedError`. **Partly fixed.** Confirmed and fixed: `isClean` looks for the symbol. A rename refused on commit is shown in the status bar (`commitSymbolAndTell`), and the editor's copy goes back to the name the symbol still has. Three more faults found on the way and fixed: a saved library loaded as an empty library called Untitled, because `fromXml` threw away the symbols and the name it read; renaming a symbol in the library's navigator set the name without moving the symbol in the table, and now refuses a name that is taken; and since `renSymbol` now works (row 28), it also renames the symbol's instances in a diagram, which find their symbol by name when the diagram is loaded. Also corrected in row 27's fix: the graphics were gathered in the order the scene listed them, which is not the order they were added and varied from run to run, so an unchanged symbol could be saved with its graphics reordered. `SymbolScene` now records when each item was first added and gathers in that order. Still not done: New, Duplicate and Delete symbol (feature work), and refreshing placed instances, which is row 30. |
| 30 | [domains/hdl/schematic/diagram_doc.py](../ConnectEd/domains/hdl/schematic/diagram_doc.py), [items/symbol.py](../ConnectEd/widgets/graphics/items/symbol.py) | Committing an edited symbol in a diagram does not refresh the instances already placed there. An instance is synchronised with its definition only when it is pasted or the diagram is loaded, so placed instances show the old outline, pins and graphics until the diagram is reopened. Refreshing them is not a small change: `SymbolInstanceItem.syncFromDefinition` replaces every pin with a new copy, so wires on the old pins have to be detached, or carried over to the new pin of the same name, first. The same question applies to what loading does to the wires of an instance whose definition has changed. **Fixed, after confirming it, with wires carried over by pin name.** `SymbolsMixin.commitSymbol` ends with `refreshInstances`, which synchronises each placed instance of the symbol. `SymbolInstanceItem.syncFromDefinition` no longer replaces the pins: a pin the definition still has by name is updated in place (`copyPropertiesAndLabels`, then its edge location), so it is the same item, its wires stay on it and follow it if it moved, and undo history that refers to it still holds. A pin the definition no longer has is removed, after its wires are detached so that they end on a free node where it was. A renamed pin counts as one pin gone and another added. Not done: the refresh is not an undo step (nor is the commit), a wire that follows a moved pin is not re-routed and may end up diagonal, and loading a diagram still reconnects wires by position, so a wire whose pin moved in a definition changed outside the diagram dangles at the old place. |

---

## 4. Undo/redo and data safety

> **Status (2026-12-01): addressed.** Each fix has a test that fails on the old code.
> - **Unsaved changes on quit:** confirmed, and worse than stated. No close path offered to save: not quitting, not File → Close, and not the Navigator's Close. Closing a modified document now asks Save / Discard / Cancel, and Cancel stops the close or the quit. This is step 5 of the old `CLOSE.md` plan. The scripted GUI test covers each choice.
> - **Closed documents and undo:** a document closed during a session kept its undo stack, which could crash the app on exit. `Session.close` now clears it.
> - **Saving:** `saveXml` uses `QSaveFile` and checks for write errors. A failed save leaves the old file intact. `HdlSchematicDiagramDoc.save` no longer marks the document clean before writing.
> - **Loading:** `loadXml` rejects malformed or truncated files instead of loading part of them. The Navigator now warns when a save or an open fails.
> - **Undo macros:** `core/undo.py` adds `undoMacro`. The macro is always closed, and if the body raises, what it already applied is rolled back. Every macro site uses it, including the AI connection tool. `addSegment` is now one undo step; before, a single wire took three.
> - **Commands:** `cmdExec` and the move previews skip obsolete commands. The rubber-band commands initialise their Qt base before marking themselves obsolete.
> - **Netlist:** removing a segment that doesn't split its subnet now re-resolves the subnet's name.
> - **Settings:** loading merges stored values into the defaults, and saving stores only changed values. Values stored by older versions stay until the user resets. Values are no longer written to the log, which also covers the API-key leak in §5.2 #6.
>
> Also fixed along the way: §3 #5 (`editDelete` modified a list while iterating over it).

**Unsaved changes on quit (probable).** [Window.closeEvent](../ConnectEd/widgets/window/__init__.py#L152) never calls `mayCloseSubWindow` or `closeAllSubWindows`. Quitting the app probably drops unsaved edits without showing `UnsavedChangesDialog`. This is the highest-priority data-loss risk.

**Saving (`core/xml.py:89-130`):**
- `saveXml` never checks `xw.hasError()`.
- It deletes the target file before renaming the temp file, which is not atomic. Use `QSaveFile`.
- `loadXml` never checks `xr.hasError()`, so a truncated file may load partly without any warning.

**Undo macros:**
- `beginMacro`/`endMacro` are never wrapped in `try/finally` (in `api/conn.py:228`, `api/edit.py:224`, `api/properties.py:247` and `interaction/move.py`). One exception leaves the undo stack stuck inside an open macro.
- In `api/conn.py:210-228`, `getNode` adds a free node and may split a segment before `beginMacro` is called. One wire click therefore creates several undo entries, and undoing only some of them leaves orphans.

**Commands:**
- `cmdExec(undoable=False)` calls `redo()` even on a command that marked itself obsolete (`cmd/__init__.py:298`). `CmdRemoveSegment`, `CmdSplitSegment` and `CmdUnsplitSegment` then fail with `AttributeError`.
- In `cmd/rubber.py:487, 526, 574`, `setObsolete()` is called before `QUndoCommand.__init__`, which raises `RuntimeError` in PyQt. This only happens on the error path.

**Netlist:** when a removed segment does not split its subnet, the subnet is not re-resolved (`netlist.py:241`). A net label that only touched that segment keeps naming the net.

**Settings:**
- On upgrade, `Settings._load` replaces each saved subgroup wholesale. A default added to an existing group in a later version is lost, and `get()` then raises `KeyError`.
- Whole theme trees are saved to QSettings, so saved copies hide changes to the shipped theme YAML.

---

## 5. AI integration (`ConnectEd/ai/`)

[AI_MCP.md](AI_MCP.md) proposes exposing the diagram tools through an MCP server and later retiring the in-app chat and its provider layer. That splits these findings in two:
- **§5.1, the tool layer**, survives the move and becomes more exposed, because any local MCP client can call it. Fix these first.
- **§5.2, the provider and chat layer**, has been removed.

The tool design is sound and carries over unchanged:
- The tools can only edit the diagram. There is no file, shell or eval access.
- Typed JSON-Schema arguments are registered through `@aitool`.
- `AiDriver.call` is the single place every tool call goes through.
- Calls are serialised on the GUI thread. (The edit lock that did this went with the chat.)
- References are opaque (`RefRegistry`).

### 5.1 Tool layer: keep and fix (AI_MCP.md Phase 0)

> **Status (2026-12-06): done.** All four items are fixed. The findings are kept below for the record.
> 1. **Exceptions:** `AiDriver.call` ([ai/driver.py](../ConnectEd/ai/driver.py)) catches anything a tool raises and returns a tool error, so the model can recover. A tool name that does not exist returns a tool error instead of raising. `parseToolArgs` rejects unknown, missing and wrongly typed arguments.
> 2. **Atomic writes:** each write tool call runs in an undo macro, so it is one undo step, and it is rolled back if it fails.
> 3. **Confirmation:** the setting is now `mcp/confirm_destructive` (migrated from `ai/confirm_destructive`), and `confirmDestructive` in [ai/tools/utils.py](../ConnectEd/ai/tools/utils.py) reads it.
> 4. **Edit lock:** gone.

1. **An exception in a tool can abort the app.** No `sys.excepthook` is installed, and PyQt6 aborts on an exception that escapes a slot. Today the chat slot `_onWorkerTurnFinished` reaches `driver.call` without a `try`. The MCP bridge slot would have the same exposure. Two ways a model can trigger this:
   - `callTool` raises `ValueError` for a tool name the model made up ([tools/utils.py:158](../ConnectEd/ai/tools/utils.py#L158)).
   - `block_pin.py:183,189` call `.strip()` on arguments without checking their type, so a number raises `AttributeError`.

   `parseToolArgs` also skips some wrong argument types instead of rejecting them. An abort loses unsaved work. **Fix:** catch everything in `AiDriver.call` and return `{"ok": false, ...}`, and make argument validation strict.

   **Status: the abort is fixed app-wide.** [core/excepthook.py](../ConnectEd/core/excepthook.py) installs a `sys.excepthook` from `main()`. An exception in any slot or virtual method is logged, shown once in a non-modal message box, and any diagram interaction in progress is cancelled. With `--dev` nothing is shown, and a script that leaves such an error behind fails at exit. Still open: `AiDriver.call` should catch tool errors and return `{"ok": false, ...}` so the model can recover, and argument validation should be strict.
2. **Write tools are not atomic.** `block_pin` leaves pins it already placed when it fails partway, and nothing undoes them. No tool call is grouped into one undo step either. **Fix:** wrap each write call in an undo macro inside `try/finally`, and roll it back on failure. This also gives the user one Ctrl+Z per agent action, which matters more once edits come from an external client.
3. **The `ai/confirm_destructive` setting does nothing.** It is defined in `settings.yaml` and `settings.py` and never read. No current tool is destructive, but none can ask for confirmation either. AI_MCP.md Phase 4 implements it through MCP elicitation, with a Qt dialog as the fallback.
4. **`AiEditLock` is typed to `AiChatSession`.** **Status: gone.** The lock was removed with the chat; calls are serialised on the GUI thread.

### 5.2 Provider and chat layer: retired

> **Done.** The in-app chat, its providers and its profiles were removed (AI_MCP.md Phase 5), and items 5 to 8 of this section went with them: Anthropic tool use, the edit-lock leak, the silent end of a run at `max_tool_rounds`, and the worker thread reading `Settings`. The secret-logging fault (item 6) was fixed earlier in `Settings._save`. On first start, the new version deletes the stored profiles, including any API keys.

---

## 6. HDL support versus the README

> **Status (2026-12-06): open.** The README still makes all three claims, and the code still has none of the three. One detail has changed: the parser's own error listener is now replaced (`vhdl_model.py:421`), so syntax errors are collected. The lexer's is not, so the lexer finding stands. `vhdl_model.py` is also imported by `vhdl_visitor.py`, but still by nothing in the application. The encoding and `getEntity` findings are unchanged (`vhdl_model.py:436` and `:354`).

The [README](../README.md) says diagrams may be exported to HDL, blocks may be created by parsing existing VHDL or Verilog, and both languages are supported. What the code has:

- **Verilog:** no parser and no exporter.
- **Export:** none for either language. `hdl/export/` is an empty, untracked folder.
- **VHDL parsing:** `vhdl_model.py` is imported only by `tests/unit/test_vhdl.py`, so it is not wired into the app. Nothing imports `hdl/hdl_model.py`. The parser also has these gaps:
  - Lexer error listeners are not replaced, so lexer errors print to the console and parsing carries on.
  - `FromFile` opens files without `encoding=`, which means cp1252 on Windows.
  - `getEntity` compares names case-sensitively, but VHDL is case-insensitive, so an architecture can fail to link to its entity.

Either reword the README to state the current scope, or treat these as the next milestone.

---

## 7. Architecture and maintainability

> **Status (2026-12-06): open.** None of this section has been worked on, apart from the spreadsheet window. I rechecked the findings that name a line; each subsection says what I found. The structural findings (the mixin switchboard, the duplication) I did not recheck one by one.

### Graphics items

Items are built from about 18 mixins. `ItemMixin.initItem` calls each mixin's init from a central list of `isinstance` checks, in a fixed order.

- **Hard-wired base calls:**
  - `ItemChangeMixin.itemChange`, `ItemPaintMixin.paint` and `ItemSelectMixin.paint` call `qtItemClass(self).X` directly. Any override later in the MRO is silently skipped.
  - `PortPinMixin.__init__` bypasses `super()`.
- **Fragile patterns:**
  - Renderers replace `paint` by writing into the instance `__dict__`. sip may cache the lookup per instance, so this is fragile.
  - `LabelItem` turns the `settingsName`/`resourcesName` classmethods into instance methods.
- **Duplication:** three near-identical selection-paint paths.

**Recommendation:** add new mixins only after replacing the switchboard with cooperative `super().__init__`.

> **Status (2026-12-06): unchanged.** The direct `qtItemClass(self).X` calls are still there (`mixin/change.py:46`, `mixin/paint.py:21`, `mixin/select.py:73`, `port_pin.py:98`), and so are the writes to `__dict__["paint"]` (`base_text.py:960`, `:962`, `:1092`).

### Qt lifetime and signals

- `mdi_area.onSubWindowsChanged` creates a new `Action` for every subwindow on every change and never deletes the old ones. They pile up, and their lambdas keep references to subwindows that may already be destroyed.
- `grip.py:66`, `mixin/settings.py:15` and `segment.py:262` connect plain `QGraphicsItem`s to the global `settings().changed` and never disconnect. Every grip adds one connection.
- `properties.value(slot=...)` adds `{var}` subscriptions and never removes stale ones.

> **Status (2026-12-06): first item fixed.** `onSubWindowsChanged` now deletes the actions it replaces, once the Window menu has the new ones. The three `settings().changed` connections are still there, with no disconnect (`segment.py` is now line 263). The `{var}` subscriptions were not rechecked.

### View state machine

- The interaction context menu's **Cancel** cancels the interaction but never returns the view to `stateIdle` ([interaction/__init__.py:101](../ConnectEd/widgets/graphics/views/diagram/interaction/__init__.py#L101)).
- The computed status text is thrown away: `status.replace(...)` is not assigned back ([state/base.py:207-216](../ConnectEd/widgets/graphics/views/diagram/state/base.py#L207)).
- States capture `view.scene()` when they are built, so swapping the scene would leave them pointing at the old scene.
- `MoveInteraction.__init__` changes the live netlist before it calls `super().__init__`.

> **Status (2026-12-06): first two fixed.** The other two are unchanged.
> - **Cancel:** the interaction menu's Cancel now sends the view back to idle, which cancels the interaction. Before, it only cancelled, and left the view in a state whose interaction was finished.
> - **Status text:** the fault was worse than described: the `{Diagram}` replacement was thrown away, and then the raw template was shown, so the `{Item}` replacement was lost too and the status bar showed the placeholders. `statusText` in [state/base.py](../ConnectEd/widgets/graphics/views/diagram/state/base.py) now does both, and names the item as the user knows it ("And Gate", not `AndGateItem`).

### Oversized modules and duplication

| Module | Lines | Suggested split |
|---|---|---|
| `items/base_text.py` | 1169 | Separate the renderers, menus and state dataclasses. `originMenu` is nine copy-pasted blocks. |
| `interaction/move.py` | 815 | Move the jog-lane layout in `_updateJogs` into its own module. |
| `scenes/diagram/netlist.py` | 736 | `_resolveSubnet` alone is about 150 lines. |
| `scenes/diagram/resources.py` | 627 | |

Line counts are as of 2026-12-06. Nothing has been split. `base_text.py` did lose one duplication: the Auto Width/Height menu entries, which were in three places, are now `autoSizeActions` (§3 #12).

Duplication:
- `AddRemoveItemsMixin` (interactions) and `CmdAddRemoveMixin` (commands) are near copies.
- The `fromXmlItem` segment handling appears twice.
- Six "…1" place states repeat the same mouse handlers. That code belongs in `StartMixin`.

### Dead code

- `CmdSplitNet`: no `undo`, and unused.
- The `id()`/`mergeWith` overrides in `CmdBase` do nothing useful.
- `scene.editPaste`.
- `SpreadsheetSubWindow`. **Deleted** (§3 #13).
- `hdl_model.py`.
- CLI flags `--exec` and `--version` are defined but never acted on. As a side effect, `-x` breaks pytest (§1).

`tools/cruft.py` already exists. Running it in CI would keep this list short.

> **Status (2026-12-06): done.** All six are dealt with:
> - `CmdSplitNet`, the `CmdBase` overrides and `scene.editPaste` are deleted. `scene.editPaste` was confirmed dead: Paste goes through the view's paste interaction, and the scene's method built a table and then did nothing with it. With it went one of the two copies of the `fromXmlItem` segment handling.
> - `--exec` is removed. `--version` now prints the version and exits.
> - `hdl_model.py` is kept on purpose: nothing uses it today, but it may have a use later.
>
> `tools/cruft.py` still reports 25 names that nothing uses. Most are whole classes: dialogs, combo boxes, protocols, the design document. It is not in CI, and cannot be until that list is worked through, since some are unfinished features and not cruft.

---

## 8. Packaging

> **Status (2026-12-06): done.** A wheel was built, installed into a clean environment and started from outside the repository: the window opened with its icon and fonts.
> - **Wheel: done.** `package-data` now takes in the icons, the fonts with their licence, the primitives library and `ai/prompt.md` (which the MCP server reads; an earlier note here wrongly said it had gone with the chat). Only developer notes and the ANTLR grammars are left out. Packages are found under `ConnectEd` only, so tests and tools are not packaged. `tests/unit/test_packaging.py` fails if a data file is added and not packaged.
> - **Entry point: done.** `connected` starts the app.
> - **Dependency lists: done.** `pyproject.toml` is the source of truth. `requirements.txt` holds the versions the app is developed against, and a test checks that it lists the same packages, each at or above its floor. `requirements-dev.txt` no longer repeats the development tools: it installs the `dev` extra. The clean install picked up newer releases (PyQt6 6.12.1, networkx 3.7) and the app started with them; the suite was not run against them.
> - **AI SDKs: done.** `openai` and `anthropic` are gone from both lists. `mcp` is an optional extra (`pip install ConnectEd[mcp]`).

- **The wheel is incomplete.** `[tool.setuptools.package-data]` lists only `settings.yaml` and `themes/*.yaml`, and there is no `MANIFEST.in`. An installed copy has no `ai/prompt.md`, `resources/icons`, `resources/fonts` or `lib/primitives`.
- **There is no entry point.** `pyproject.toml` has no `[project.scripts]`, so the app has to be started with `python ConnectEd/main.py`.
- **The two dependency lists disagree.** `pyproject.toml` uses `>=` floors, while `requirements.txt` pins exact versions, including `openai==3.19.2` and `anthropic==1.8.0`. Choose one source of truth and test the declared range.
- **The AI SDKs are mandatory.** `openai` and `anthropic` are hard dependencies for an optional feature. Under [AI_MCP.md](AI_MCP.md) they are removed in Phase 5. Until then, move them to an `[ai]` extra. The new `mcp` SDK dependency should be optional from the start, so the app still starts without it.

---

## 9. Test coverage gaps

> **Status (2026-12-06).** Against the list below:
> - **Closed:**
>   - The AI tool layer, including malformed arguments and unknown tool names (`tests/unit/ai/`), and the real app driven through the MCP server (`tests/integration/test_mcp_app.py`).
>   - Save and load, including truncated and invalid files (`test_doc_files.py`).
>   - Bus ranges (`test_netlist_bus_ranges.py`).
>   - The context-menu actions that were broken: Select All, Rotate, Properties.
>   - The symbol library document and the symbol editor (`test_symbol_library_doc.py`, `test_symbol_editing.py`).
> - **Partly closed:**
>   - Undo and redo. Each bug fixed in §3 and §4 has an undo test, but nothing goes through every `Cmd*` class in turn.
>   - The Properties dialog. Two tests check that it opens for a diagram and for an item. Nothing edits a value through it.
>   - The `domains/` documents. The design document has no tests, and the FSM document type is only tested as unsupported.
> - **Open:**
>   - `Settings` load and save across a schema change.
>   - The smoke test of every menu action. The GUI test checks that the menus have the right entries, and triggers a few of them. It does not trigger them all.

These exist even after the suite runs again:
- The AI tool layer as an external caller would use it: called from a worker thread through the GUI bridge, one undo step per call, rollback on failure. AI_MCP.md lists these tests. The Anthropic, xAI and Ollama providers are untested too, but they are due for removal. Don't add tests for them.
- A `saveXml`/`loadXml` round-trip, including truncated or invalid files.
- `Settings` load/save across a schema change (§4).
- Undo/redo of every `Cmd*`, including obsolete and error paths.
- Netlist resolution with parameterised bus ranges (§3.8).
- The context-menu actions and Properties dialog. Each fails at the first click today.
- The `domains/` documents (library, design, FSM).
- Malformed AI tool arguments and unknown tool names, at the `AiDriver.call` level, so the tests outlive the chat session.

A cheap, high-value first step is a smoke test that triggers every menu and action on a small fixture diagram and asserts that nothing raises. It would have caught bugs 1, 4, 6, 9 and 13 in §3.
