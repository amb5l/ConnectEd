# State diagrams in ConnectEd: initial plan

Draft 10, 27 December 2026. A state machine has a document of its own again (`.fsm.hdl.ce`). Drafts 4 to 9 explored drawing machines inside schematic diagrams, ending with a "machine fence"; that is withdrawn (D7), and the header and body of draft 3 are restored. What drafts 8 and 9 settled about expressions is kept: they may be written in **ConnectEd** syntax (portable, the default), VHDL syntax or Verilog syntax, as defined in [EXPRESSIONS.md](EXPRESSIONS.md). Draft 1 was prepared for Adam by Adrian against `dev` at `5a8899c0`; draft 2 was a review against `dev` at `ccf922fa`. The survey (§1) and sources (§9) are unchanged from draft 1.

---

## 0.1 Decisions (drafts 2 to 10)

These override anything later in the document that still reads otherwise.

- **D1. Header and body, both containers.** A state diagram is a **header** (parameters, ports and internal signals) and a **body** (the states and transitions). Both are instances of a new general item type, **`ContainerItem`**: a framed rectangle that owns other items, lays them out, moves and deletes them with itself and serialises them inside its own element. `FsmHeaderItem` and `FsmBodyItem` are its first two subclasses. The header's declarations are items in their own right (one per parameter, port or signal), so they are selected, edited, undone, copied and saved by the machinery that already exists. The header replaces draft 1's docked Interface table and its "machine frame header": there is one place to see and edit the interface, and it is on the sheet, so it prints and exports with the diagram. See §3.2 and §4.3.
- **D2. VHDL and Verilog are both first-class**, both generators in the MVP. Draft 1 put Verilog in Phase 2 or 3 and let VHDL assumptions leak into the model (action text inserted verbatim, VHDL type strings, `'0'` literals). Building both back ends from the start is what keeps the model neutral. See §4.5.
- **D3. One diagram generates either language; expressions have a syntax.** Everything structural is language-neutral (interface, state type, processes, reset, the `case` skeleton, priorities). Conditions and right-hand sides are expressions, written in one of three syntaxes chosen by a diagram property, **Expression Syntax**: **ConnectEd** (the portable syntax, and the default), **VHDL** or **Verilog**. All three are read into one common expression tree, and either back end prints that tree, so the output language is chosen when generating, not when drawing. A ConnectEd expression always generates both languages. A VHDL or Verilog expression is used as written in its own language and translated to the other where it is portable; one that is not portable is still accepted and only blocks generation of the other language. A second diagram property, **Require Portable Expressions**, makes such an expression an error. The syntaxes, types and rules are defined in [EXPRESSIONS.md](EXPRESSIONS.md); §4.5.1 says how state machines use them.
- **D4. Actions are assignment lists, not free statements.** Each action line is `target <op> expression`. The generator, not the user, chooses the operator and the process the assignment lands in. Verilog needs this (blocking in combinational blocks, non-blocking in clocked ones), registered outputs need it in either language, and it gives validation and latch-avoiding defaults a list of targets to work with. See §3.4 and §4.4.
- **D5. Hierarchy: not now, door left open.** No hierarchical states, no UI for them. Three cheap things are done now so that they can be added without a file format break: the body is a container object rather than "the sheet"; the model and XML are recursive (`Body → State → Body`); and "initial state of a body" is kept separate from "reset". See §3.6.
- **D6. Entry, re-entry and exit actions are in the MVP**, as three separate action blocks on a state beside its ordinary state actions. Each is defined by the clock edges at which it applies (§4.4). Draft 2 had deferred entry and exit to Phase 2 and had no re-entry.
- **D7. A state machine has its own document.** It is an "HDL State Diagram" (`.fsm.hdl.ce`), separate from the schematic. To a designer an FSM lives inside a block with ports, so the document describes such a block: the header is its interface, the body is what is inside. A schematic uses it as a block (§4.8), wired by its ports like any other. States and transitions cannot be placed in a schematic. *Considered and rejected (drafts 4 to 9):* states and transitions as schematic items beside blocks and wires. It hid the machine's connections (by name, with nothing drawn), needed rules for which states belong to which machine, and could not generate HDL from a mixed sheet without a schematic-to-HDL generator.

---

## 0. Summary

ConnectEd is a Python 3.11+ / PyQt6 schematic editor for HDL designers (about 45k lines of handwritten Python plus ANTLR-generated VHDL parser). It already has a document layer (`Doc`, `Session`, `DocType`), a graphics layer (`QGraphicsScene`/`QGraphicsView` with a property system, undo commands, XML serialisation, an interaction state machine) and, importantly, a **placeholder for this feature**: `ConnectEd/domains/hdl/fsm/diagram_doc.py` registers a document type "HDL State Diagram" (`.fsm.hdl.ce`, XML tag `HdlStateDiagram`) but implements none of `Doc`'s abstract methods, and `domains/hdl/fsm/diagram.py` is empty. Since `1387e0e5` the type is marked `DocType.unsupported`, so File → New and Open show "State Diagrams are not currently supported." instead of failing (`doc/REVIEW.md` item 15).

The proposal:

- Add a **state diagram editor** as a second diagram kind built from the existing scene/view/item/command machinery. The sheet carries a **header** (parameters, ports, signals) and a **body** holding `FsmState` and `FsmTransition` items (transitions drawn as arcs, reusing `PainterPath.arcSpanTo`), with names, conditions and actions as tethered `LabelItem`s driven by the property system.
- Keep a **Qt-free, language-neutral semantic model** extracted from the scene, used for validation and for **VHDL and Verilog generation** (two-process, case-based first; one/three-process and encodings later).
- MVP = single flat synchronous machine, Moore plus Mealy actions, one clock, one reset, header with parameters/ports/signals, validation, VHDL and Verilog export, save/load, undo/redo. Hierarchy, multiple machines, junctions, simulation overlay and HDL import come later.

---

## 1. Survey of existing tools

### 1.1 Aldec Active-HDL / Riviera-PRO State Diagram Editor (the reference)

What it offers (sources in §9):

- **Creation:** a wizard (language VHDL/Verilog, name, clock, enable, reset, inputs, outputs marked *registered*, number of states, layout, reset state). Then states, transitions, conditions, state actions, transition actions. Entry, state and exit actions exist for states (FSM → Action menu). Conditions and actions can be copied and pasted between transitions/states.
- **Objects:** states, transitions, **junctions**, **hierarchical states** (a state converted to a child diagram, shown blue; *Push Hierarchical State* / *Pop Hierarchy* to navigate), **global transitions** (a normal transition made global), internal signals/variables placed on the canvas (outside the machine frame = signal, inside = local variable), comments on any object (copied into generated HDL).
- **Machines:** a diagram can hold **several concurrent machines**, each a rectangular frame (rounded for hierarchical), all sharing the diagram's ports; each machine gets its own process. Synchronous or **asynchronous** machines; **multiple resets**; enable signal; clock edge; **state-register-to-port** option.
- **Priorities:** *Transition Auto Priority* preference, or an explicit priority in Transition Properties, to resolve several conditions leaving one state.
- **Editing:** double-click or right-click → Properties for state/transition/machine property dialogs; "Edit Using HDE" opens actions in the text editor.
- **Code generation (FSM → Code Generation Settings):** one, two (default) or three processes; `if` vs `case` for the state register; blocking vs non-blocking assignments (Verilog); clock style (VHDL); header and comments; "add missing semicolons"; "generate architecture only" (several architectures per entity); synthesis attributes per target tool; FSM coverage; testbench generation (three strategies); report file.
- **Debug:** during simulation the current state is highlighted yellow (previous dark yellow, next dark green in the tutorial video), *Trace over transition*, breakpoints set on a state from its context menu. Can trace either the diagram or the generated HDL.
- **File:** `.asf`; "export to previous ASF format" is listed as a feature.

### 1.2 Siemens HDL Designer Series (State Machine Editors)

Closest in concept to what ConnectEd is becoming (block diagrams plus state diagrams plus HDL generation). From the V2007.1 manual: Mealy and Moore notation, combined; **clock point, reset points (several, prioritised), recovery state, enable point, interrupt point** (implicit transition from all states, highest priority), states, **wait state** (delay in N clock cycles), hierarchical state with **entry/exit points**, **named links**, junctions; per-diagram pre/post **global actions**, concurrent statements, architecture/module declarations, state register statements, process declarations; **signal status table** (default/reset value, combinatorial vs registered vs clocked); HDL styles If / One-Hot / Case; **encodings**: Binary/Sequential, 1-Hot, 2-Hot, Gray, Johnson, Random, and "Output Encoded" (pure-Moore only); VHDL `type_encoding_style`/`enum_encoding`/`syn_encoding` attributes and Verilog pragmas; "generate interrupts as overrides". Also an **ASM chart** view (state, decision and action boxes).

### 1.3 Xilinx StateCAD (legacy)

Old ISE-era tool: draw the diagram, generate VHDL/Verilog, add to the ISE project. Shown in university lab tutorials. I did not study it in depth; it is superseded and not worth copying beyond "diagram in, HDL out".

### 1.4 Qfsm (Qt/C++, open source)

Also a Qt application, so UI ideas translate directly. Draws state diagrams, binary / ASCII / free-text transition conditions, **integrity check**, **interactive simulation**, exports VHDL / Verilog / AHDL / KISS, VHDL test code, SVG/PNG/EPS, state tables (HTML, LaTeX, text), SCXML, Ragel, SMC; imports Graphviz DOT.

### 1.5 Fizzim (Java GUI + Perl back end, GPL)

Everything is an **attribute** (inputs, outputs, equations) defined globally for the FSM, then given values per state or transition. The GUI is independent of the generator: new back-end features need no GUI work. Outputs are `statebit` (registered, encoded into the state vector), `regdp` (registered, separate flop) or `comb`; Mealy and Moore; HEROS (highly encoded, registered outputs as state bits) or one-hot; Gray coding; transition priority; multiple pages for big FSMs; curved arcs with draggable anchor points that survive moving states; double ring marks the reset state; visibility "only non-default".

### 1.6 Others (UI ideas only)

- **Sigasi** (State Machines Diagram): *read-only*, auto-generated from VHDL/Verilog; reset state as dashed arrow, **dead states** (no outgoing transitions) outlined red, **unused states** red, unresolved transitions as a dashed arrow to `?`, double-click navigates to code, companion **Transitions Table**. Useful for validation visuals and a future "import from HDL".
- **Stately Studio / XState editor:** double-click canvas to create a state; drag from a handle to create a transition and target; guards numbered in evaluation order with `if` / `else if`; self-transition command; initial, final, parent, parallel and history states; unreachable-state warning icon; details panel on the right; **bidirectional sync with source code** ("sources").
- **MathWorks Stateflow (+ HDL Coder):** state label text `name / entry: / during: / exit: / on event:`; exclusive (OR) vs parallel (AND) decomposition; history; HDL Coder **Mealy vs Moore chart type**, "clock-driven outputs" option for Moore charts, and a note that the last-named state lands in the `WHEN OTHERS` branch.
- **Vivado synthesis:** `FSM_ENCODING` = AUTO, ONE_HOT, SEQUENTIAL, JOHNSON, GRAY, NONE. Relevant to what attributes to emit, and note it re-encodes enumerated FSMs anyway.
- Synopsys/Verdi FSM views: not researched.

### 1.7 Comparison

Based only on the sources read; "not documented" / "not checked" means I did not find or verify it, not that the tool lacks it.

| Capability | Aldec | HDL Designer | Qfsm | Fizzim | Sigasi | Stately | Stateflow |
|---|---|---|---|---|---|---|---|
| Edit diagram | yes | yes | yes | yes | no (view only) | yes | yes |
| HDL generation | VHDL, Verilog | VHDL, Verilog | VHDL, Verilog, AHDL | Verilog, SV, VHDL | no | no (JS) | VHDL, Verilog (HDL Coder) |
| Mealy and Moore | yes | yes | not documented | yes | n/a | n/a | yes |
| Hierarchy | child diagram | child diagram | not documented | pages only | n/a | nested | nested |
| Concurrent machines | frames per diagram | yes | no | no | n/a | parallel states | parallel states |
| Priorities | auto/explicit | yes | n/a | yes | n/a | ordered guards | execution order |
| Encodings | via attributes/style | many algorithms | n/a | HEROS/one-hot/Gray | n/a | n/a | enum |
| Simulation animation | current/prev/next state | not checked | interactive sim | none documented | no | simulate in editor | yes |
| Source of truth | diagram | diagram | diagram | diagram | HDL | diagram or code | diagram |

Take-aways for ConnectEd: a **diagram-as-source with generated HDL** (Aldec/HDL Designer model) matches ConnectEd's schematic-to-HDL goal; Fizzim shows how to keep generator options out of the GUI; Sigasi and Stately give good **validation visuals**; Qfsm proves the stack (Qt).

---

## 2. What is in the repo today (facts this plan builds on)

All paths are under `ConnectEd/` on `dev`. I read these files rather than assuming.

**Documents and sessions**
- `core/doc.py`: `Doc(ABC, Generic[T])` with abstract methods for persistence (`isClean`, `name`, `setName`, `toXml`, `fromXml`, `load`), navigator (`navItemSpec`, `navLabel`, `navSetLabel`, `navDisplayLabel`, `navToolTip`, `navContextMenu`) and MDI (`showWindow`, `newWindow`, `windowTitle`, `mayCloseSubWindow`, `onSubWindowClosed`), plus `commit`/`isPrimarySubject` stubs. `DocBinding(doc, subject)` ties a subwindow to a "subject" (the diagram or a symbol).
- `core/session.py`: `Session.registerDocType(DocType(name, group, ext, cls))`; `DocType.fileExt` = `.{ext}.ce`. Documents are saved by `core/xml.py` `saveXml` (QXmlStreamWriter, `<ConnectEd>` root, QSaveFile atomic write) and loaded by `loadXml` keyed on the document's `_XML_TAG`.
- `domains/hdl/schematic/diagram_doc.py`: `HdlSchematicDiagramDoc(Doc[DiagramScene])`, the full reference implementation. It owns a `DiagramScene`, one `SymbolScene` per open symbol (`_scenes`), tracks dirty state per undo stack, and builds subwindows in `_createSubWindow`. `navItemSpec` shows the diagram with symbols as children.
- `domains/hdl/fsm/diagram_doc.py`: the stub described in §0, registered with `unsupported=` set; `Session.new` raises `NotImplementedError` and the navigator shows a message box (`core/session.py`, `widgets/window/navigator/api.py`). `main.py` imports it to register the type ("side effect imports").

**Graphics**
- `widgets/graphics/scenes/diagram/__init__.py`: `DiagramScene(DiagramSceneApiMixin, ...GripsMixin, ...GuidesMixin, ...XmlMixin, ...PrivateMixin, SymbolsMixin, PropertiesMixin, QGraphicsScene)`. Owns `undo_stack`, a `Netlist` (networkx-backed connectivity, `scenes/diagram/netlist.py`), sheet size/margin/border properties, `resources`. `SymbolScene(DiagramScene)` in `scenes/symbol.py` is the precedent for a specialised scene.
- Scene API in `scenes/diagram/api/*.py` (`add`, `edit`, `conn`, `properties`) and undoable commands in `scenes/diagram/cmd/*.py` (`CmdBase(QUndoCommand)`, `cmdExec(scene, cmd, undoable)`, `CmdAddRemoveMixin`). Every API call takes `undoable=`.
- Items in `widgets/graphics/items/`: `BlockItem` (`FunctionalItem` + `ItemEdgeLocParentMixin` + `BaseRectangleItem`), `PortPinMixin`-based pins, `PolylineItem` with per-segment **arc sweep** (`PolySegItem.sweep`, drawn with `PainterPath.arcSpanTo`; `PainterPath` also has `arcSagittaTo`, `currentMidPos`, `currentAngle`), `LabelItem` (tethered text bound to a property, positioned by a "Cleat"), `TextItem`, `NetLabelItem`, `GripItem`/`HandleItem` (resize/move chrome). Roles are marker classes in `items/role.py` (`DecorativeItem`, `FunctionalItem`, `ChromeItem`). `PrimaryItemMixin` bundles transform, handles, presentation, selection, change notification, clone, XML and menu mixins.
- Properties: `widgets/graphics/properties.py` (`PropertySpec`, `Property`, `PropertiesMixin`, `DataKind` in `core/types.py`) drives the Properties dialog (`widgets/dialogs/properties/*`), undo (`scenes/diagram/cmd/edit/properties.py`) and XML attribute (de)serialisation (`widgets/graphics/xml.py`, with a per-tag "Defaults" block).
- XML: items implement `toXml`/`fromXml` (`items/mixin/xml.py` `ItemXmlMixin`, tag = class name minus `Item`); `scenes/diagram/xml.py` `DiagramSceneXmlMixin` writes `<HdlSchematicDiagram …>`, `<Defaults>`, `<Symbols>`, items, `<Netlist>`; its `fromXml` hard-codes `DiagramScene(doc=None, fresh=False)`.
- View: `widgets/graphics/views/diagram/` `DiagramView` (zoom, pan, grid, marquee), `mouse.py`, `menu.py` (context menus), `interaction/` (`DiagramInteraction` with `commit`/`complete`/`cancel`, previews rolled back and replayed as real commands, per `doc/REVIEW.md`), and `state/` (the view's **interaction state machine**: `DiagramViewStateIdle`, `…PlaceLine1/2`, `…EditSlide` etc., using `StartMixin`/`ClickMixin`/`DragMixin` in `state/mixin.py`). `DiagramView.scene()` raises `TypeError` for anything that is not a `DiagramScene`.
- Window: `widgets/window/menu_bar/` (`Actions` in `actions.py`, `updatePlaceMenu` chooses the Place menu by active subwindow class: `DiagramSubWindow`, `SymbolSubWindow`, `SpreadsheetSubWindow`), `navigator/`, `mdi_area.py`, `spreadsheet.py` (editable table widgets with combo delegates), `widgets/table/` (`TableView`, `TableViewMixin`), `messages_view.py` (a 4-line dock stub).

**HDL**
- `hdl/vhdl/` has an ANTLR VHDL lexer/parser (`vhdl_lexer.g4`, `vhdl_parser.g4`, generated Python), `vhdl_visitor.py` and `vhdl_model.py` (entities, architectures, ports, generics). `hdl/hdl_model.py` has language-neutral `HdlBlock`/`HdlPort`/`HdlDirection`. Both models are `QStandardItem` trees (Qt-coupled).
- **There is no HDL generation anywhere**, and no Verilog support (`doc/REVIEW.md`: "Nothing exports HDL. The VHDL parser is not wired into the application", and README promises Verilog). `ConnectEd/hdl/export/` is an empty untracked directory. Schematic symbols carry `VHDL_Library`, `VHDL_Package`, `VHDL_Architecture`, `VHDL_Selected_Name` attributes (see `examples/jarv/jarv_core.sch.hdl.ce`).
- `core/expr.py`: `SafeExpressionEvaluator`, integer arithmetic/bitwise only; used for vector ranges. Not suitable for FSM conditions (no comparisons or booleans), but the same "no eval" ethos applies.

**Project conventions**
- camelCase, `@checked` (typeguard) on methods, `@override` from `typing_extensions`, vertical alignment enforced by `tools/coding_style.py` (CI runs it), ruff, `from __future__ import annotations`. Tests: `pytest`, `tests/unit/...`, `tests/integration/` (scripted GUI via `ConnectEd/scripting`), widget fixture `connect_ed_app`, settings isolated via `CONNECTED_SETTINGS_DIR`. CI is Windows only (`.github/workflows/tests.yml`).
- Naming trap: `widgets/graphics/views/diagram/state/` is the **view's interaction states**, not FSM states. Use the `Fsm` prefix for all new FSM classes and keep "state" out of new module names to avoid confusion.

---

## 3. UI (main section)

Goal: feel like the existing schematic editor (same canvas, grid, undo, selection, properties, navigator), with the efficient bits of Aldec/Stately/Fizzim, and make the HDL consequences visible (Moore vs Mealy, priorities, reset, undefined behaviour).

### 3.1 How it fits ConnectEd's window

- **Document type:** the existing "HDL State Diagram" entry in File → New and in the navigator group "HDL State Diagrams" (`DocType.group`). Extension `.fsm.hdl.ce`. Icon: add `resources/icons/fsm.svg` and a `FsmIcon(SvgIconSingleton)` like `SchematicIcon`.
- **Navigator tree:** MVP: a single `State Diagram` entry. Later, child bodies of hierarchical states appear beneath it, reusing `Doc.navItemSpec()` children exactly as the schematic does for symbols.
- **Subwindow:** `FsmSubWindow(DiagramSubWindow)` hosting an `FsmView(DiagramView)`. The Place, Edit and View menus, undo/redo, zoom, pan, grid display and snap all work unchanged. `MenuBar.updatePlaceMenu` gets a branch for `FsmSubWindow`.
- **Docks / panels:**
  - **Properties** (the existing Properties… dialog and, later, a docked inspector), contents per item type below.
  - No Interface dock: the interface lives in the **header** on the canvas (D1). Its editor dialog is a table built on `widgets/table` and combo delegates.
  - **Messages** dock (`window/messages_view.py`, currently a stub) for validation results; clicking a message selects and zooms to the item.
  - **Generated HDL** preview (read-only text view, based on `window/text_view.py`), refreshed on demand.

### 3.2 Canvas look

The sheet holds two rectangles, stacked by default and of equal width:

```
┌─ uart_rx_ctrl ─────────────────────────────── Verilog ─┐
│ Parameters                                              │
│   CLKS_PER_BIT : integer = 868                          │
│ Ports                                                   │
│   in   clk    : bit              clock, rising          │
│   in   rst_n  : bit              reset, low, async      │
│   in   start  : bit                                     │
│   out  busy   : bit              registered, default 0  │
│   out  count  : unsigned[7:0]    registered, default 0  │
│ Signals                                                 │
│   timer : unsigned[15:0]         registered             │
└─────────────────────────────────────────────────────────┘
┌─ main ──────────────────────────────────────────────────┐
│                                                         │
│    ●──► IDLE ─────► RUN ─────► ...                      │
│                                                         │
└─────────────────────────────────────────────────────────┘
```

- **Header** (`FsmHeaderItem`, a `ContainerItem`): a title strip (module/entity name on the left, expression syntax on the right) and three compartments, **Parameters**, **Ports**, **Signals**, each hidden when empty. Each row is a **declaration item** contained in the header. Clock, reset and enable are not separate chrome: they are **roles** on port rows (`clock, rising`; `reset, low, async`; `enable, high`), so the header shows the whole interface including how the machine is clocked and reset. The header lays its rows out itself (a list layout: the user chooses the order, not the position) and grows downward to fit; its width is user-set. Rows are added with Place → Parameter / Port / Signal or from the header's context menu, reordered by dragging, edited in place by double-click or through Properties…, and deleted, copied and pasted like any item. The header's own Properties… opens a table view of all rows for bulk editing (§3.5).
- **Body** (`FsmBodyItem`, a `ContainerItem`): a frame with a title strip naming the machine. States, transitions and the initial marker are contained in it, placed freely (a free layout). It is resizable; it will not shrink past its contents, and dragging a state against an edge grows it. Moving the body moves its contents.
- A new diagram is created with both in place, stacked. Neither can be deleted or duplicated in the MVP. Ordinary decorative items (text, lines, rectangles) can be placed anywhere on the sheet, inside a container or not.

Inside the body:

```
  reset ──►┌──────────┐   start / busy<=1                 ┌───────────┐
   (arc)   │  IDLE    │ ───────────────────────────────►  │   RUN     │
           │ ──────── │ ◄──── 2: done = '1' ───────────── │ ───────── │
           │ busy='0' │                                   │ busy='1'  │
           └──────────┘                                   │ cnt<=cnt+1│
               ▲   │ 1: err = '1'                         └─────┬─────┘
               │   ▼                                            │ else
           ┌──────────┐                                         ▼
           │  FAULT   │◄───────────────────────────────────────┘
           └──────────┘
```

- **State:** rounded rectangle (rectangle-like, so existing resize handles work), name at top, a divider, then the **state actions** block (Moore, "while in state"). The body's **initial state** is marked by a short arrow from a small filled dot (the UML initial marker, `FsmInitialItem`); for the top-level body this is the state the reset goes to. Entry/exit actions (Phase 2) shown with `entry:` / `exit:` prefixes (Stateflow-style), hidden if empty.
- **Transition:** circular arc between two border anchor points with an arrowhead; default sweep is small and curves automatically when there is a reverse transition (so A→B and B→A do not overlap). Self-loop drawn as a loop above the state. Label block at the arc midpoint: `priority: condition / actions`. Priority badge (a number) only if more than one transition leaves the state (as in HDL Designer), or always when explicit.
- **Reset/clock chrome:** none inside the body beyond the initial marker. Clock, reset and enable are shown as roles on the header's port rows (above). Aldec/HDL Designer style clock and reset "points" are not used.
- **Colours:** new theme keys in `core/themes/dark.yaml` and `light_mono.yaml` (header and body fill/line/title strip, state fill/line, initial marker, transition, error highlight, current/previous/next state for later simulation overlay). `core/themes/schema.py` needs the keys.
- **Validation decorations (live):** red outline for dead states, a warning glyph for unreachable states (Sigasi/Stately style), amber for transitions with ambiguous priority, a dashed outline when a state or transition has no name/condition. Hover shows the message.

### 3.3 Drawing states and transitions

Follow the existing Place pattern (`Actions.place*`, `DiagramViewStatePlace*`, `DiagramPlace*Interaction`).

| Action | Mouse | Keyboard |
|---|---|---|
| Place state | Place → State (or **S**), click to drop, stays armed until Esc/right-click (as other Place commands); double-click empty canvas in Idle also creates one (Stately) | **S**, then Esc |
| Place transition | Place → Transition (**T**), click source state, click target state (or empty canvas to create a new target state); **or** drag from a state's border handle (Stately style) | **T** |
| Self-transition | click the same state twice, or context menu on a state | context menu |
| Set initial state | context menu → "Set as initial state", or drag the initial marker's arrow onto a state. The first state placed in an empty body becomes initial | |
| Move state | drag; attached transitions follow; their anchor angles are preserved | arrow keys nudge by grid pitch |
| Resize state | the existing resize grips | |
| Reconnect transition | drag its end grip onto another state | |
| Bend transition | drag the mid grip (this is the existing `PolySegItem`-style sweep grip: drag sets the arc sweep) | |
| Duplicate/copy/paste | existing Ctrl+D, Ctrl+drag, Ctrl+C/V; pasting states copies their internal transitions; dangling transitions are dropped | |
| Delete | Delete removes selection; deleting a state removes its transitions (one undo step) | Delete |

Alt-drag semantics already exist (slide vs move); keep them: **Alt** = move without dragging attached transitions' anchors.

Snapping: states snap to the grid (`PITCH = 10` in `core/defs.py`); transition anchors are angle-based, not grid-based.

### 3.4 Editing text: names, conditions, actions

- **Inline:** double-click a state name, condition, or action block to edit in place, as `stateEditLabel` / `stateEditText` already do for `LabelItem`/`TextItem` (see `DiagramViewStateIdle.mouseLeftDoubleClick`). The state name is a single-line label; actions and conditions use the block text renderer (`TextBlockRenderer`).
- **Dialog:** Enter or "Properties…" opens an item dialog (new classes beside `widgets/dialogs/items/gate.py` and `port_pin.py`): multi-line editor with a monospaced font and language-aware syntax highlighting (reuse the VHDL lexer for tokens). Later: "Edit in external editor".
- **Copy/paste of conditions and actions** between transitions, a feature Aldec's tutorial calls out, comes for free with text copy/paste in the dialog; plus a context menu "Copy condition" / "Paste condition" later.
- **Expression syntax (D3):** conditions and right-hand sides are written in the diagram's expression syntax: ConnectEd (default), VHDL or Verilog ([EXPRESSIONS.md](EXPRESSIONS.md)). It is a property of the diagram, held by the header. A condition is one expression: `start` or `count == 0` in ConnectEd syntax, `start = '1'` in VHDL, `start` or `start == 1'b1` in Verilog. The syntax is per diagram, never per label, so that a sheet reads in one notation, and it is not guessed from the text: `&` is concatenation in VHDL and bitwise AND in the other two. (A parameter's value has its own syntax, set in the header.) Edit → Convert Expression Syntax rewrites every portable expression into another syntax (one undo step) and lists the ones it could not convert. Identifier completion from the names in scope (later).
- **Action syntax (D4):** an action block is a list of assignments, one per line: `target <op> expression`, optional trailing `;`. Any of `<=`, `=`, `:=` is accepted as the operator and none of them means anything: the generator emits the operator that is correct for the target's kind and the process it lands in. The target is a declared output or signal, optionally indexed or sliced. The expression is written in the diagram's expression syntax. So `busy <= '1'` (VHDL syntax) and `busy = 1` (ConnectEd or Verilog syntax) are both fine, and neither can produce a blocking assignment in a clocked block. Anything that is not an assignment (an `if`, a loop, a procedure call) is rejected in the MVP; conditional behaviour belongs on transitions. A "raw statements" escape hatch can be added later if it is missed (Q13).
- **Action blocks (D6):** a state has four: **state** (while in the state; Moore), **entry**, **re-entry** and **exit**. A transition has one (Mealy). All five use the same assignment syntax. On the canvas the state shows its state actions unprefixed and the others under `entry:`, `reentry:` and `exit:` prefixes (Stateflow-style); empty blocks are hidden. What each block means, edge by edge, is in §4.4; a "?" hint in the dialog shows the same table.

### 3.5 Property panels

State dialog (tabs):
1. **General:** Name, Comment (emitted into HDL), Initial (read-only; set from the context menu or initial marker), Wait cycles N (later).
2. **Actions:** State, Entry, Re-entry, Exit (four editors).
3. **Encoding:** Auto / manual value, "treat as default (`others`) state" (Stateflow note).
4. **Appearance:** reuses the existing Appearance dialog (`widgets/dialogs/appearance.py`): line/fill colour, style.

Transition dialog:
- From / To (drop-downs), **Condition**, **Actions**, **Priority** (Auto or integer), **Else/default** flag, **Global** flag (later: "from any state", Aldec/HDL Designer), Comment, Appearance (curve sweep numeric).

Body (machine) properties dialog (opened from the body's title strip):
- **Name** (used for process/block labels and, with several machines, to prefix the state signal).
- **State register:** state signal name, optional output port exposing the state.
- **Encoding** (Phase 2).
- Clock, reset and enable are not here; they are port roles in the header. With one machine per diagram there is nothing to choose. If concurrent machines arrive, a body gains an optional override ("clock: other than the header's").

Header dialog (opened from the header's title strip): module/entity name, **expression syntax** and **require portable expressions** (D3), header comment, **code generation settings** including the target language or languages (§4.5), and the VHDL-only output settings (library/use clauses, architecture name, "architecture only"). Below these, three tables, one per compartment. Each table row is a view of one declaration item's properties, so a cell edit is the same undoable property command as editing the row on the canvas:

| Table | Columns |
|---|---|
| Parameters | Name, Type, Value, Expression syntax, Comment |
| Ports | Name, Direction, Type, Role, Kind, Default, Reset value, Comment |
| Signals | Name, Type, Kind, Default, Reset value, Comment |

- **Parameters** follow [PARAMETERS.md](PARAMETERS.md), which gives each value its own expression syntax. The header is where a state diagram shows them, so it needs no separate table item. The Type column is needed here and is still missing from PARAMETERS.md.
- **Direction:** in / out / inout, the existing `HdlDirection` enum (`hdl/hdl_model.py`).
- **Type (neutral, D2):** one of `bit`, `vector[msb:lsb]`, `unsigned[msb:lsb]`, `signed[msb:lsb]`, `integer` (parameters, and VHDL signals), or **custom** text passed through verbatim, which ties the diagram to one output language (§4.5.1). Bounds are constant expressions over parameters, always in ConnectEd syntax (`core/expr.py` evaluates these today; EXPRESSIONS.md replaces it). The mapping is in §4.5. The neutral kinds cover most FSM interfaces and keep the diagram portable.
- **Role (ports):** none / clock (rising, falling) / reset (level high or low, sync or async) / enable (level). At most one clock; one reset in the MVP.
- **Kind (outputs and signals):** combinational or registered (the HDL Designer "Signals Status" idea); see §4.4.
- **Default / Reset value:** an expression in the diagram's expression syntax. A plain integer is valid in all three, and the back end renders it for the type (`0` becomes `'0'`, `(others => '0')`, `1'b0` or `8'd0`).
- Names are validated against the identifier rules and reserved words of **both** languages, and must be unique ignoring case (VHDL is case-insensitive, Verilog is not), so that a diagram is never trapped in one language by its names.

### 3.6 Hierarchy and multiple machines

**Now:** one header, one body, flat. No hierarchy UI of any kind.

**What is done now to leave the door open (D5).** Each of these is nearly free today and expensive to retrofit:

1. **The body is a container object.** States belong to an `FsmBodyItem`, not to "the scene" or "the sheet". Every place that asks "which states are in this machine?" asks the container (`ContainerItem.contents()`). With one body the answer is trivial, but the question is already being asked in the right place.
2. **Recursive model and file format.** In the Qt-free model a body has states and transitions, and a state has an optional child body (always `None` for now). In XML, `<State>` and `<Transition>` elements nest inside `<Body>`, and a `<State>` may later contain a `<Body>`. Loaders reject a nested body with a clear "not supported by this version" message rather than ignoring it.
3. **Names are scoped to a body.** State names are unique within their body; a transition names its endpoints relative to its own body. Cross-level transitions, if ever wanted, become dotted paths without changing existing files.
4. **Initial is not reset.** Each body has an initial state. Reset is a property of the machine (a port role) and sends the top-level body to its initial state. A child body would need an initial state and has nothing to do with reset, so the two concepts must not be fused into a "reset state" flag on states, which is what draft 1 had.
5. **Containment is a general item capability (D1), not an FSM special case.** A state is contained in its body through `ContainerItem`, the same mechanism that holds declarations in the header. A hierarchical state would later own a body in the same way, so nesting needs no new concept. §4.3 discusses how containment is implemented.
6. **One document, several subjects.** `HdlFsmDiagramDoc` is written against the `DocBinding(doc, subject)` mechanism (as symbols under a schematic are) with exactly one subject for now, rather than assuming doc = scene.

**What is deliberately not decided.** How a child body would be presented:

- (a) **Child diagram in its own window** (Aldec/HDL Designer): "Push" opens the state's body in a subwindow, "Pop" returns; child bodies have entry and exit points. Maps directly onto subjects. Cheapest.
- (b) **Nested on the same canvas** (Stately/Stateflow superstates): the child body is drawn inside the state. Needs containment-aware move/resize/selection.

The model, file format and semantics are the same for both, so the choice can wait until hierarchy is wanted (Q3). Semantics would also need settling then (does a transition out of a parent pre-empt the child? history?); the generator would flatten the hierarchy into one state type, or emit one state register per body.

**Concurrent machines** follow the same route: a second top-level `FsmBodyItem` on the same sheet under the shared header, each body its own state register and processes (Aldec's frames). Draft 1 preferred one tab per machine because one-canvas frames needed containment logic; with bodies as container items (D1) that logic exists anyway, and the shared header reads naturally. Not planned in detail; Q4.

### 3.7 Validation feedback

- Live, debounced checks (§4.6), shown as item decorations and as entries in the Messages dock with Error / Warning / Info icons.
- Status bar counter (`widgets/window/status_bar.py`).
- "Generate HDL" refuses on errors and offers "Generate anyway" on warnings.

### 3.8 Keyboard and mouse summary

- Existing: wheel zoom, middle-drag pan, Ctrl+Home zoom all, Ctrl+G grid display, Ctrl+Shift+G snap, Delete, Ctrl+D, Esc cancels (`editCancel`).
- New: **S** state, **T** transition (note `Actions` already uses **T** for `placeTap` in schematic diagrams; the Place menu is chosen per subwindow, so shortcuts can differ per diagram type, but check for `QAction` shortcut collisions), **Enter** edit text of selection, **F2** rename, **P** edit priority of selected transition, **Ctrl+Alt+G** generate HDL (placeholder; to be chosen).
- Context menu on items via `ItemMenuMixin`/`ctxMenuItems`, as `BlockItem.ctxMenuItems` does.

### 3.9 Layout aids

- Grid and snap as existing.
- **Distribute / align** commands (later, shared with schematic).
- **Auto layout** (optional, later): compute state positions with Graphviz-like layout (Qfsm imports DOT) or a simple force/layered layout using `networkx` (already a dependency: `networkx==3.6.1`); never touch user-placed positions unless asked ("Tidy up").
- "New diagram wizard" (Aldec): language, name, clock, reset, ports, number of states, orientation, reset state. Phase 2.

### 3.10 Simulation overlay (later)

Aldec's current/previous/next colouring, plus transition coverage, driven from a waveform (VCD/FST) rather than a live simulator link: pick a signal as the state vector, map values to states, then scrub with a time cursor. ConnectEd has no simulator integration today (no VCD/simulation code found in the repo).

---

## 4. Implementation notes

### 4.1 Architecture overview

```
 FsmDiagramDoc (core.doc.Doc)           domains/hdl/fsm/diagram_doc.py (replace stub)
   ├─ FsmScene (DiagramScene subclass)   widgets/graphics/scenes/fsm/
   │    items: FsmHeaderItem, FsmBodyItem,
   │           FsmStateItem, FsmTransitionItem, FsmInitialItem
   │    (+ LabelItem/TextItem for text)
   ├─ FsmView / FsmSubWindow             widgets/graphics/views/fsm/
   └─ semantic model (Qt-free)           hdl/fsm/
          model.py      FsmModel  ←  scene.extractModel()   (read only, like Netlist)
          validate.py   FsmModel  →  diagnostics
          plan.py       FsmModel  →  FsmPlan   (language neutral: all semantic decisions)
          vhdl.py       FsmPlan   →  text
          verilog.py    FsmPlan   →  text
   expressions (Qt-free)                hdl/expr/
          ast.py  types.py             common expression tree, neutral types, checker
          connected.py  vhdl.py  verilog.py   per syntax: parse text → tree, print tree → text
          (defined in doc/EXPRESSIONS.md; shared with parameters and vector bounds)
```

Principle: follow the schematic's existing division of labour. **Items are the source of truth** (they hold state and properties and are what is serialised); a **derived, Qt-free `FsmModel`** is extracted when validating or generating, in the same spirit as `Netlist` being derived from segments and nodes. This keeps validation and code generation unit-testable without a `QApplication`.

### 4.2 Document, scene and view

1. **Make the stub real.** Implement `HdlFsmDiagramDoc` fully (copy the shape of `HdlSchematicDiagramDoc`, with no symbols), then remove `unsupported=` from its `DocType`.
2. **Scene base class.** `DiagramScene.__init__` always creates a `Netlist`, symbol table, sheet geometry and schematic-specific properties, and `DiagramSceneXmlMixin.fromXml` hard-codes `DiagramScene`. Two options:
   - **A (MVP):** `FsmScene(DiagramScene)`, like `SymbolScene`, overriding `_XML_TAG = "HdlStateDiagram"`, `toXml`, `fromXml`, `drawBackground`. Cheapest; carries unused netlist/symbol baggage (it stays empty).
   - **B (cleaner, do it when the second diagram kind exists):** extract `BaseDiagramScene` (undo stack, properties, grips, guides, resources, selection, API for add/edit/properties) from `DiagramScene` and make schematic and FSM scenes siblings. `DiagramView.scene()` type-check and every `asDiagramScene` narrowing would move to the base. Larger refactor touching `scenes/diagram/api/*`, `cmd/*`, `views/*`.
   Recommendation: A for the MVP, with all FSM-specific code kept out of the shared mixins, then B if it proves painless.
3. **View.** `FsmView(DiagramView)` as `SymbolView` does: override `drawForeground` if needed, construct from `FsmScene`. `DiagramView.scene()` already accepts subclasses of `DiagramScene` under option A.
4. **Doc subjects.** `DocSubjectProtocol` needs `name()`/`setName()`. The scene already provides them. For multiple machines and child diagrams, each machine/child diagram is its own subject (and scene), as `SymbolDefinitionItem` is for the schematic.
5. **Registration.** `main.py` already imports `domains.hdl.fsm.diagram_doc`; the "Loading diagram…" splash step imports schematic items only, so also import FSM items there (startup progress messages in `main.py`).
6. **Menus and actions.** Add `placeFsmState`, `placeFsmTransition` etc. to `widgets/window/menu_bar/actions.py`; wire slots in `slots.py`; extend `MenuBar.updatePlaceMenu` with an `FsmSubWindow` branch. Add `Generate HDL` under a new FSM menu (or File → Export).

### 4.3 Data model and serialisation

Items (all under `widgets/graphics/items/`, prefix `fsm_` to follow the flat layout; a subpackage `items/fsm/` is equally defensible, Q8):

- **`ContainerItem(FunctionalItem, BaseRectangleItem)`** (new, general, `items/container.py`; nothing FSM-specific in it). A framed rectangle with a title strip that **contains** other items. What the base class provides:
  - *Membership:* `contents()`, `add(item)`, `remove(item)`, `containerOf(item)`; `accepts(item)` lets a subclass restrict what it holds (a declaration cannot be dropped into a body, nor a state into a header).
  - *Layout policy,* chosen by the subclass: **free** (contents keep the positions the user gives them; the container grows to enclose them and will not shrink past them) or **list** (the container positions its contents in order and sizes itself to fit; the user controls order only).
  - *Lifecycle:* moving the container moves its contents; deleting it deletes them (one undo step); copying it copies them; its `toXml` writes them as child elements and its `fromXml` reads them back.
  - *Hit-testing:* the frame and title strip select the container; its interior is transparent to clicks, so a marquee can be started inside it and its contents are picked normally.
- **How containment is implemented: Qt parenting, proposed.** Contents are `QGraphicsItem` children of the container. Draft 2 argued against this because the existing code tests `parentItem() is None` to mean "an item in its own right, not a part of another item" (`scenes/diagram/private.py` `_topItems` and `_selectedTopItems`, `scenes/diagram/xml.py`, `api/edit.py`, `views/diagram/menu.py`, `state/idle.py`). With a real container type that argument reverses: the test is already not quite right (`api/edit.py` special-cases labels and block pins around it), and the fix is to give it a name. Add one predicate, `isIndependent(item)`: true when the item has no parent **or its parent is a `ContainerItem`**; replace the half-dozen `parentItem() is None` tests with it. Then:
  - contents get relative coordinates (moving a container costs nothing and does not touch the contents' saved positions), nested XML falls out of the item tree, and a nested body inside a state (§3.6 option b) needs no further mechanism;
  - a pin on a block remains a *part* (parent is not a container); a state in a body is *independent* (parent is a container). That distinction is what the existing code was reaching for.
  - **Risk:** code that treats `pos()` as a scene position. There are about 90 uses of `scenePos`/`mapToScene`/`mapFromScene` under `widgets/graphics`, mostly wiring and netlist code that FSM items never reach, but move, snap, paste-at-cursor and marquee need checking. Containers are never rotated or mirrored, so the mapping is a pure offset.
  - **Spike in Phase 0, before anything depends on it:** put an existing `RectangleItem` and a `TextItem` into a free-layout container and exercise select, marquee, move, snap, resize, delete, undo/redo, copy/paste and XML round trip. If it goes badly, the fallback is logical membership (contents stay top-level in Qt; the container keeps a list and moves them itself) behind the same `ContainerItem` API, so nothing above this bullet changes.
- **`FsmHeaderItem(ContainerItem)`**: the header (D1), list layout in three groups. Properties: `Name` (module/entity), `Expression Syntax`, `Require Portable Expressions`, comment, the VHDL-only fields, generation options. Accepts declaration items only.
- **`FsmParameterItem`, `FsmPortDeclItem`, `FsmSignalDeclItem`** (common base `FsmDeclItem`): one row each. (`PortItem` is already the schematic's port symbol, hence `FsmPortDeclItem`.) Their fields are ordinary `PropertySpec` properties (`Name`, `Type`, `Direction`, `Role`, `Kind`, `Default`, `Reset Value`, `Comment`, and an order index), so the Properties dialog, property undo commands, XML attributes and copy/paste all work without new commands. Painted as one line of text in columns the header aligns. Only ever exist inside a header. Renaming a port does **not** rewrite action and condition text in the MVP; validation rule A001 reports the now-undeclared name.
- **`FsmBodyItem(ContainerItem)`**: the body (D1, D5), free layout. Properties: `Name`, state register name, encoding. Accepts states, transitions, the initial marker and decorative items. A transition is contained in the body that holds both its states.
- **`FsmStateItem(FunctionalItem, BaseRectangleItem-like, PartItemMixin?)`**, rounded rectangle. Properties (via `PropertySpec`, new `DataKind`s only if needed): `Name`, `Comment`, `StateActions`, `EntryActions`, `ReentryActions`, `ExitActions`, `Encoding` (optional), geometry (`X`, `Y`, `Width`, `Height`) as `BaseRectangleMixin._PROPERTIES`. Name and action text are `LabelItem`s via the existing label/cleat machinery (`PropertiesMixin.labelItems`, `LabelSpec`), so they get appearance, alignment and tether behaviour for free. Do **not** make states `ItemEdgeLocParentMixin` parents like `BlockItem` (no pins); transitions attach by angle.
- **`FsmTransitionItem(FunctionalItem, ItemMixin, …)`**: holds references to source and target `FsmStateItem` (by `suid()` at runtime; by state name in XML), `srcAngle`, `dstAngle` (anchor on the border), `sweep` (arc), `Priority` (None = auto), `Condition`, `Actions`, `Else`, `Global` (later), `Comment`. Geometry is derived: `updatePath()` rebuilds a `PainterPath` using `arcSpanTo(dst, sweep)`; shape for hit-testing is the stroked path; arrowhead drawn in `paint`. The mid-arc grip (a `PolySegItem`-like `GripItem`) edits `sweep`; end grips edit anchors and reconnection. This mirrors `SegmentItem` (an item attached to two other items that recomputes its geometry in `onGeometryChanged`) rather than `PolylineItem`, but reuses `PainterPath`'s arc maths and the sweep convention (-180..180, + = CCW) of `PolySegItem`.
- **`FsmInitialItem`**: a small filled dot plus an arrow to the body's initial state; exactly one per body, created with the body, cannot be deleted. It has no signal, level or mode: those are the reset port's role in the header. Several resets with different target states (HDL Designer's "any number of reset points") would be a Phase 2 extension: further markers, each naming a reset port.
- Sheet geometry (`Sheet Width`, `Sheet Height`, `Margin`, `Border`) stays as the inherited `DiagramScene` properties; header and body sit on the sheet like any other item.
- **Junction (Phase 2):** a `NodeItem`-like dot; semantic: a transition into a junction continues with the junction's outgoing transitions, each with its own condition (Aldec, HDL Designer). Extraction expands junctions into combined transitions (with `AND`ed conditions).
- Text items: reuse `LabelItem`/`TextItem`.

There is no document-level data outside items: everything draft 1 held as scene properties and tables (language, module name, parameters, ports, signals, generation settings) belongs to `FsmHeaderItem` and the declaration items it contains. Draft 1 also listed global pre/post actions, concurrent statements and extra declarations (HDL Designer features); these are raw text in one language and are deferred with the "raw statements" question (Q13). "Parameter" is the neutral word throughout (VHDL generic, Verilog parameter), matching `HdlParameter` in `hdl/hdl_model.py`.

**File format.** Extend the existing XML conventions (`core/xml.py`, `<ConnectEd>` root, property attributes with underscores for spaces, per-tag `<Defaults>`):

```xml
<ConnectEd>
  <HdlStateDiagram Version="1">
    <Defaults> ... </Defaults>
    <Header Name="uart_rx_ctrl" Expression_Syntax="ConnectEd" X=".." Y=".." Width="..">
      <Parameter Name="CLKS_PER_BIT" Type="integer" Value="868" Syntax="ConnectEd"/>
      <Port Name="clk"   Dir="in"  Type="bit" Role="clock" Edge="rising"/>
      <Port Name="rst_n" Dir="in"  Type="bit" Role="reset" Level="low" Mode="async"/>
      <Port Name="start" Dir="in"  Type="bit"/>
      <Port Name="busy"  Dir="out" Type="bit" Kind="registered" Default="0" Reset="0"/>
      <Signal Name="timer" Type="unsigned[15:0]" Kind="registered" Reset="0"/>
    </Header>
    <Body Name="main" Initial="IDLE" X=".." Y=".." Width=".." Height="..">
      <State Name="IDLE" X="100" Y="100" Width="120" Height="60" StateActions="busy = 0" EntryActions="timer = 0">
        <Label Name="Name" .../>
        <!-- a child <Body> would go here; rejected on load for now -->
      </State>
      <Transition From="IDLE" To="RUN" Condition="start" Actions="" Priority="" Sweep="20" SrcAngle="0" DstAngle="180"/>
    </Body>
  </HdlStateDiagram>
</ConnectEd>
```

Notes:
- Declarations are written inside `<Header>`, and states and transitions inside `<Body>`, by `ContainerItem.toXml`. Positions of contained items are relative to their container.
- Reference states by **name** (unique per body, ignoring case), not by index or uuid, so the file diffs and merges sensibly.
- The initial marker's position is presentation only; `Initial=` on the body is the semantic fact.
- Keep **semantic** data (names, conditions, actions, priorities, targets) separate from **presentation** (X/Y/size/sweep/label positions) in the attribute naming so a future generator or external tool can ignore presentation. This is Fizzim's lesson: the file should be consumable without the GUI.
- Files have a `Version` attribute on `<ConnectEd>` (`FORMAT_VERSION` in `core/xml.py`). Raise it when state diagrams change what an older ConnectEd can read.
- Reuse `toXmlProperties`/`fromXmlProperties`, `ItemXmlMixin`, and the copy/paste XML path (`copyXml`/`pasteXml` in `core/xml.py`) so clipboard works across diagrams.

### 4.4 Semantics (decide early; they drive validation and codegen)

Define the execution semantics explicitly in a short doc (`doc/FSM_SEMANTICS.md`), as the tools disagree:

- **Synchronous machine:** one clock edge samples current state and inputs, selects **at most one** transition from the current state (highest priority among those whose condition is true), executes transition actions, updates the state. If none fires, stay in state.
- **State actions (Moore):** assignments that hold while in the state. Outputs assigned only here are pure Moore.
- **Transition actions (Mealy):** assignments that depend on the taken transition (and therefore on inputs).
- **Entry, re-entry and exit actions (D6).** Each action block is defined by the clock edges at which its assignments apply. For a state S:

  | Block | Applies at a clock edge when… |
  |---|---|
  | state | the machine is in S after the edge (so: every cycle spent in S) |
  | entry | a transition **into S from a different state** is taken at the edge |
  | re-entry | a transition **from S to S** (a drawn self-transition) is taken at the edge |
  | exit | a transition **from S to a different state** is taken at the edge |
  | transition | that transition is taken at the edge |

  - Staying in S because no transition fired is neither entry, re-entry nor exit: only the state block applies.
  - A self-transition runs re-entry **only**, not exit followed by entry. That is the point of having re-entry as a separate block; a user who wants the same thing in both writes it in both.
  - Reset is not an entry. After reset, registered targets have their reset values; the initial state's entry block has not run. (Q5.)
  - So entry, re-entry and exit are shorthand for writing the same assignments on every incoming, self and outgoing transition respectively, and `plan.py` expands them exactly that way. When one edge applies several blocks to the same target, the order is exit (of the source), transition, entry (of the destination) or re-entry, then the destination's state block, and the last one wins. Validation notes the overlap (A008).
  - **These blocks act at an edge, so their targets must be registered.** A registered target assigned at the edge shows the new value from the next cycle: an entry assignment is visible from the first cycle in S, an exit assignment from the first cycle after S. Whether it then *holds* or *pulses* is a property of the target, not of the action (see Registered, below).
  - A **combinational** target in an entry, re-entry or exit block is an error in the MVP (A007). There is no edge to capture the event, so the only direct implementation makes the output depend on the *previous* state and its inputs, one cycle early. A sound version exists (a one-flop "arrived by a transition last edge" flag, giving a pulse in the first cycle in S) and can be added if wanted (Q5).

  ```
  clock edge            e1      e2      e3      e4
  state            A    |   S   |   S   |   S   |   B
  transition taken     A→S    none     S→S     S→B
  block applied       entry     -    re-entry  exit
                  (the state block also applies at e1, e2 and e3)

  registered target, with default 0 (pulses):
    entry:   x = 1    x:   0    |   1   |   0   |   0   |   0
    reentry: y = 1    y:   0    |   0   |   0   |   1   |   0
    exit:    z = 1    z:   0    |   0   |   0   |   0   |   1
  registered target, no default (holds):
    entry:   h = 1    h:   0    |   1   |   1   |   1   |   1   ... until assigned again
  ```
- **Output kinds:** per output or signal, **combinational** (derived from state/inputs) or **registered** (a flop updated on the clock). HDL Designer's "Signals Status" and Fizzim's `comb`/`regdp`/`statebit` distinction map here.
  - *Combinational:* the default value is applied at the top of the combinational process, before state-specific assignments, so no latch is possible. A missing default is a warning (M003).
  - *Registered:* assignments go in the clocked process; a reset value is expected. **Default is optional and selects the behaviour:** with no default the register *holds* its value on any edge where nothing assigns it (a mode bit, a loaded counter); with a default it returns to the default on any such edge (a one-cycle strobe). This is Fizzim's `regdp` behaviour as an option. It is what makes "pulse on entry" and "set on entry, clear on exit" both expressible with the same action blocks.
- **Timing of registered targets (settle in `FSM_SEMANTICS.md`):** a transition action on a registered target takes effect at the same edge as the state change, which is what anyone expects. A *state* action on a registered target has two possible meanings: assign while `state = S` (the output lags the state by one cycle) or assign when `next_state = S` (the output is aligned with the state, Cummings' glitch-free registered Moore output). Proposal: the second, since "state action" should mean "true while in the state" regardless of kind. This costs nothing in the two-process style because `next_state` already exists.
- **Routing (D4):** because actions are assignment lists, the planner sends each assignment to the right place by the target's kind: combinational → combinational process; registered → clocked process. The user never chooses a process and the diagram reads the same whichever way an output is implemented, so changing an output from combinational to registered is one edit to its `Kind`.
- **Priorities:** transitions leaving a state are evaluated in priority order (1 = highest); auto priority orders by creation order unless overridden; an unconditional/`else` transition is last. The UI shows the order (Stately numbers guards in evaluation order).
- **Global/interrupt transitions (Phase 2):** evaluated before the state's own transitions; generated either as an override or as an exclusive `if/elsif` chain (HDL Designer offers both).
- **Reset:** sends the machine to its initial state and every registered target to its reset value. Async reset in the clocked process sensitivity list; sync reset as first branch in the clocked process. Several prioritised resets: Phase 2.
- **Enable:** when the enable port is inactive, the state register and all registered targets hold. Combinational outputs are unaffected.
- **Asynchronous machines:** out of scope for MVP; model allows a `Type` field but the generator rejects it with a clear message.

### 4.5 HDL code generation

New Qt-free package `hdl/fsm/` (a deliberate departure from the Qt-coupled `hdl/hdl_model.py` and `hdl/vhdl/vhdl_model.py`, which are `QStandardItem` trees built for parsed source):

- `model.py`: frozen dataclasses `FsmModel` (one machine: name, clock, reset, enable, signals, states, transitions, initial, and the names in scope with their types), `FsmStateModel` (with `child: FsmModel | None` for D5), `FsmTransitionModel`, `FsmSignal`, `FsmType`, `FsmAssignment(target, expression)`, ... produced by `FsmScene.extractModel()`. Action text is split into assignments here (D4).
- `validate.py`: `validate(model) -> list[Diagnostic]` (§4.6).
- `plan.py`: `plan(model, options) -> FsmPlan`. **All semantic decisions are made here, once**: priority ordering, entry/re-entry/exit expansion, junction expansion (Phase 2), defaults, routing of each assignment to the clocked or combinational block, reset values, state list and encoding. An `FsmPlan` is a small language-neutral tree: interface; state names; a clocked block (reset branch, enable, state update, per-state registered assignments); a combinational block (defaults, then per state: assignments and an ordered list of `(condition, assignments, target)` branches).
- `vhdl.py`, `verilog.py`: `emit(plan, options) -> str`. Printers only: keywords, type and literal rendering, assignment operators, sensitivity lists. A tiny indenting writer; no templating dependency. Deterministic output (stable ordering) so diffs are clean.
- `options.py`: `FsmGenOptions` (below), saved in the document.

The test of this split (D2): if a feature needs code in both `vhdl.py` and `verilog.py` beyond spelling, it belongs in `plan.py`.

**What differs between the languages, and where it is handled:**

| Aspect | VHDL | Verilog | Handled by |
|---|---|---|---|
| Parameters | `generic` | `parameter` | emitter |
| `bit` | `std_logic` | 1-bit `wire`/`reg` | emitter, from neutral type |
| `vector[m:l]` | `std_logic_vector(m downto l)` | `[m:l]` | emitter |
| `unsigned[m:l]` / `signed[m:l]` | `numeric_std` types (adds the `use` clause) | `[m:l]` / `signed [m:l]` | emitter |
| `integer` | `integer` | `integer` (parameter: untyped) | emitter |
| Custom type | verbatim | verbatim | user |
| Integer default/reset value | `'0'`, `(others => '0')`, `to_unsigned(n, w)` | `1'b0`, `{w{1'b0}}`, sized decimal | emitter, from type |
| State type | enumerated type | `localparam` constants + `reg` vector (width from state count); `typedef enum` with the SystemVerilog option | emitter |
| Clocked block | `process(clk, rst)` + `rising_edge` | `always @(posedge clk or negedge rst_n)` | emitter |
| Combinational block | `process(all)` or explicit list | `always @*` | emitter |
| Assignment operator | `<=` (signals) | `<=` clocked, `=` combinational | emitter, from block (D4) |
| Output declared as | `out` port | `output reg` | emitter |
| Conditions, right-hand sides | printed from the expression tree, or the user's text when the diagram's syntax is VHDL | likewise for Verilog | `hdl/expr` (§4.5.1) |
| Identifier case | insensitive | sensitive | validation: unique ignoring case |
| State names vs signal names | share the architecture's namespace | share the module's namespace | validation S006 |

#### 4.5.1 Expressions (D3)

The expression syntaxes, the types, the portable constructs in each syntax, the strictness rules and the VHDL and Verilog printing are defined in [EXPRESSIONS.md](EXPRESSIONS.md). `hdl/expr/` implements that document and is shared with parameters and vector bounds. This section covers only what is specific to state machines.

**Emission rule.** For each condition and right-hand side:

1. Diagram syntax is ConnectEd: print from the tree, in whichever language is being generated.
2. Diagram syntax is VHDL or Verilog and that language is being generated: emit the **user's own text**, untouched. Nothing is lost or reformatted for someone who only ever uses one language.
3. Diagram syntax is VHDL or Verilog, the other language is being generated, and the expression is portable: print from the tree.
4. As 3, but the expression is native-only: generation of *that* language fails with a diagnostic naming the expression (X002). The diagram is still valid and still generates its own language.

So ConnectEd syntax guarantees both languages, and VHDL or Verilog syntax never limits what can be written: function calls, attributes, custom types, anything exotic are fine in the native language. Each native-only expression label can show a small marker, and the Messages dock can list them, so a user who cares about both languages sees where they stand as they type.

**Contexts.** A condition is a *condition* expression in EXPRESSIONS.md's terms (boolean; a bit is accepted). The right-hand side of an action, a default and a reset value are *value* expressions, checked against the type of the target. The names in scope are the header's ports, signals and parameters. A name with a **custom** type makes any expression that uses it native-only, which in ConnectEd syntax is an error.

**Assignment targets** (D4) are written in the diagram's syntax too: `count[3]` in ConnectEd and Verilog syntax, `count(3)` in VHDL.

**Equivalence is the risk.** The portable rules (widths must match, signedness not mixed, refuse rather than guess; X003) exist so that the VHDL and the Verilog generated from one expression can never simulate differently. The equivalence test in §4.9 polices this.

**Require Portable Expressions.** A diagram property, off by default, meaningful when the syntax is VHDL or Verilog. When it is on, a native-only expression is an error where it is written (X001) instead of blocking one language at generation.

**Staging.** Follows EXPRESSIONS.md. First the ConnectEd parser, checker and both printers: a diagram in ConnectEd syntax generates both languages from the first milestone. VHDL and Verilog text used unchanged in its own language needs only a lexer (for the names an expression uses) and comes with it. The VHDL and Verilog parsers, which make those expressions portable, come last (Phase 1c), with the portability markers and Convert Expression Syntax.

Generation options, taken from what Aldec, HDL Designer and Fizzim offer, staged:

| Option | Values | Phase |
|---|---|---|
| Processes | **two** (default; Aldec's default), one, three | 1 (two), 2 (one, three) |
| Next-state style | **`case` on state** (default), `if/elsif` chain | 1 (case), 2 |
| State type | **enumerated type** (VHDL), **`localparam`s** (Verilog) | 1 |
| VHDL standard | **2008** (`process(all)`), 93 (explicit sensitivity list) | 1 (2008), 2 (93) |
| Verilog standard | **Verilog-2001**, SystemVerilog (`typedef enum`, `always_ff`, `always_comb`, `logic`) | 1 (2001), 2 (SV) |
| Encoding | enum/auto + synthesis attribute (`fsm_encoding` for Vivado, `syn_encoding`, `enum_encoding`), explicit constants: binary/sequential, one-hot, Gray, Johnson, manual values | 2 |
| Outputs | combinational, registered | 1 |
| Outputs | Moore "output-encoded" | 2 |
| Header / comments | on/off, comments from the diagram | 1 |
| Architecture only | yes/no (VHDL: several architectures per entity) | 2 |
| Clock/reset style | rising/falling, async/sync, active level (from the port roles in the header) | 1 |
| Testbench stub | skeleton with clock and reset | 3 |

SystemVerilog is an **option of the Verilog back end**, not a third language: expression text is the same, only the skeleton changes. Draft 1's "Verilog assignments: blocking vs non-blocking" option is gone; D4 makes it automatic.

Shape of the MVP output (two-process, VHDL; registered outputs omitted for brevity):

```vhdl
-- Generated by ConnectEd from uart_rx_ctrl.fsm.hdl.ce. Do not edit.
library ieee; use ieee.std_logic_1164.all;
entity uart_rx_ctrl is port ( ... ); end entity;
architecture fsm of uart_rx_ctrl is
  type state_t is (IDLE, RUN, FAULT);
  signal state, next_state : state_t;
begin
  seq : process(clk, rst_n) begin            -- state register
    if rst_n = '0' then state <= IDLE;
    elsif rising_edge(clk) then state <= next_state; end if;
  end process;
  comb : process(all) begin                  -- next state + Moore/Mealy outputs
    next_state <= state;  busy <= '0';       -- defaults avoid latches
    case state is
      when IDLE => ... if start = '1' then next_state <= RUN; end if;
      ...
    end case;
  end process;
end architecture;
```

The same plan through the Verilog-2001 back end:

```verilog
// Generated by ConnectEd from uart_rx_ctrl.fsm.hdl.ce. Do not edit.
module uart_rx_ctrl #(parameter CLKS_PER_BIT = 868) (
  input  wire clk, input wire rst_n, input wire start, ...,
  output reg  busy
);
  localparam [1:0] IDLE = 2'd0, RUN = 2'd1, FAULT = 2'd2;
  reg [1:0] state, next_state;

  always @(posedge clk or negedge rst_n)     // state register
    if (!rst_n) state <= IDLE;
    else        state <= next_state;

  always @* begin                            // next state + Moore/Mealy outputs
    next_state = state;  busy = 1'b0;        // defaults avoid latches
    case (state)
      IDLE: begin ... if (start) next_state = RUN; end
      ...
      default: next_state = IDLE;
    endcase
  end
endmodule
```

Points to settle:
- **Identifier extraction.** Needed for A001 (undeclared name), M004 (unused), and the VHDL-93 sensitivity list. Done by the syntax's lexer in `hdl/expr` (§4.5.1), which exists before the VHDL and Verilog parsers do.
- **Expression text is checked by `hdl/expr`** (§4.5.1). A portable expression has been parsed and type-checked, so syntax and type errors are reported on the diagram, in any of the three syntaxes. A native-only expression is inserted verbatim and unchecked, as Aldec and HDL Designer do for everything; an external compile (§4.9) is then the only check. Draft 1's idea of running the ANTLR VHDL parser over wrapped fragments is dropped (Q6).
- **Unused states in Verilog.** A `localparam`-encoded state vector has unused codes when the state count is not a power of two; the `default:` branch sends them to the initial state. VHDL enumerations do not need this (`when others` is added only if an encoding option creates unused codes).
- Where files go: next to the `.fsm.hdl.ce` as `<name>.vhd` or `<name>.v` (`.sv` with the SystemVerilog option), overwritten with a header marking it generated; a project/export directory later. The empty `hdl/export/` directory in the repo is unused leftover; do not rely on it.
- Registered outputs: generate in the clocked process (one extra flop per output; HDL Coder calls this "clock-driven outputs").
- State type to port (Aldec "state register to port"): optional.
- **Keep generator and GUI decoupled** (Fizzim lesson): everything generator-specific should be an attribute in the model/options, not a new dialog widget per feature.

### 4.6 Validation rules

Implement as pure functions over `FsmModel`; each rule has an id, severity and item reference. MVP set:

| Id | Rule | Severity |
|---|---|---|
| S001 | duplicate state name within a body, ignoring case (both languages) | error |
| S002 | name not a legal identifier in both languages, or a reserved word of either | error |
| S003 | body has no initial state | error |
| S004 | state unreachable from the initial state | warning |
| S005 | dead state: no outgoing transition and not intentionally terminal | warning (Sigasi marks these) |
| S006 | state name clashes with a parameter, port or signal name (same namespace in both languages) | error |
| S007 | state lies outside its body's frame | warning |
| H001 | duplicate parameter/port/signal name, ignoring case | error |
| H002 | no port has the clock role | error |
| H003 | no port has the reset role | warning |
| X001 | VHDL or Verilog expression is not portable (native-only) | info; error when generating the other language; error at once if Require Portable Expressions is on |
| X002 | generating a language for which some expression is native-only | error (lists them) |
| X003 | ConnectEd expression with mismatched widths or mixed signedness (in VHDL or Verilog syntax this makes the expression native-only, X001) | error |
| X004 | syntax or type error in a ConnectEd expression (e.g. arithmetic on a plain `vector`, a vector used as a condition) | error |
| A007 | entry, re-entry or exit block assigns a combinational target | error |
| A008 | one edge assigns the same target from more than one block (e.g. source's exit and destination's entry) | info (last wins, in the order given in §4.4) |
| A009 | re-entry block on a state with no self-transition (never runs) | warning |
| T001 | transition with missing source or target | error |
| T002 | several transitions from one state with no distinct priority and overlapping/unknown conditions | warning ("order is by creation, set priorities") |
| T003 | unconditional transition that is not last in priority (shadows others) | warning |
| T004 | two unconditional transitions from one state | error |
| A001 | action or condition references an identifier that is not declared | warning |
| A002 | action line is not an assignment (D4) | error |
| A003 | assignment target is not a declared output or signal, or is an input or parameter | error |
| A004 | expression fails to parse | error (VHDL, once parser integrated) |
| A005 | same target assigned twice in one action block | warning |
| A006 | target assigned in more than one machine | error (when concurrent machines exist) |
| M003 | combinational output or signal without default | warning (latch risk) |
| M005 | registered output or signal without reset value | info |
| M004 | unused port or signal | info |

Checking overlap exactly needs a boolean engine and is out of reach in general; start with syntactic checks (T002/T003/T004). Qfsm's "integrity check" and the Sigasi/Stately visuals are the model for presentation.

### 4.7 Rendering and editing engine details

- **Transition routing.** Endpoints anchor at an *angle* on the state's rounded-rect border (not a free point), computed by intersecting the ray from the state centre with the shape's path, so moving or resizing a state keeps the transition attached (Fizzim retains anchor points through moves; HDL Designer tools do similar). Default anchors: along the line between the two state centres, offset by half the sweep. Path via `PainterPath.arcSpanTo` (angle) or `arcSagittaTo` (bulge height); the sagitta variant is handy for "bend by N pixels" UI. Self-loop: two anchors a fixed angle apart on the top border, loop drawn as a cubic.
- **Parallel edges and reverse edges:** automatic sweep spreading: for *n* transitions between the same ordered pair, assign sweeps symmetric around 0; for A→B and B→A, bias both to the right of travel so they separate.
- **Arrowhead:** a filled triangle at the end, oriented by `PainterPath.currentAngle`.
- **Labels:** one `LabelItem` per text field, with its cleat anchored to the arc midpoint (`currentMidPos`) with a default perpendicular offset; user can drag it (existing label drag and tether behaviour). Long conditions wrap (Sigasi wraps long conditions).
- **Hit-testing:** a stroked outline of the path with a minimum width in view pixels (see `ItemShapeMixin` in `items/mixin/shape.py` for the existing hook).
- **Performance:** items currently use `DeviceCoordinateCache`; arcs are cheap. Diagrams are small (tens of states); no special handling.
- **Interaction code:** add `DiagramPlaceFsmStateInteraction`, `DiagramPlaceFsmTransitionInteraction`, `EditReconnectTransitionInteraction`, `EditAdjustTransitionInteraction` under `views/diagram/interaction/` (or a new `views/fsm/interaction/`), deriving from `DiagramInteraction`/`DiagramItemInteraction` and implementing `valid`/`update`/`_commit`/`_complete`/`_cancel` like `DiagramPlacePolylineInteraction` in `interaction/place.py`. Add matching `DiagramViewState` subclasses with `StartMixin`/`ClickMixin`/`DragMixin` and register them in `views/diagram/state/__init__.py` (`initStates`).
- **Commands.** New commands in `scenes/diagram/cmd/` style: `CmdAddFsmState`, `CmdAddFsmTransition`, `CmdSetFsmInitialState`, `CmdSetTransitionAnchors`, etc., each `CmdBase` with `redo`/`undo`, executed through `cmdExec(scene, cmd, undoable)`; expose them via an `FsmSceneApiMixin` (`addFsmState`, `addFsmTransition`, `setTransitionPriority`, ...) matching `DiagramSceneApiAddMixin`. Deleting a state must be one **macro** (`undoMacro` in `core/undo.py`) that also removes transitions.
- **Reference integrity:** transitions hold object references; commands must also store the *previous* endpoints for undo, and `FsmStateItem` should notify attached transitions on geometry change (`onGeometryChanged` protocol in `items/protocols.py`).
- **Undo safety:** `releaseUndoStacks` in `core/session.py` already clears scene stacks on close; the FSM scene inherits `undo_stack`, so it is covered, but verify by test (the review warns that destroying a scene with commands that hold item pointers aborts the process).
- **Properties wiring:** new `PropertySpec` entries go through the existing property commands (`cmd/edit/properties.py`) for undo; `PropertiesMixin.propertyAdd` etc. are for *custom* properties, not needed here.

### 4.8 Integration with the rest of ConnectEd

- **Schematic ↔ FSM:** "Create symbol from state diagram": build a `SymbolDefinitionItem` (pins from the header's ports; set `VHDL_Selected_Name` etc.) and add to the schematic's symbol table via `SymbolsMixin.addSymbol` / library (`library_doc.py`). Alternatively place a `BlockItem` whose `Path` points to the generated `.vhd` or `.v`. This makes a diagram-first flow: draw the FSM, generate HDL, drop it as a block into the schematic. Phase 3.
- **Libraries:** `HdlSchematicLibrary` holds symbols and property defaults; FSM-generated symbols can be saved there.
- **Navigator and sessions:** doc type registration, `navItemSpec`, `navContextMenu` with "Generate HDL…", "Validate".
- **Settings/themes:** `core/settings.yaml`, `core/themes/*.yaml`, `core/palette.py` (new keys go in `themes/base.yaml`, and new preset names in `palette.py` and in each theme).
- **AI/MCP:** `doc/AI_MCP.md` plans typed tools; the existing `ai/tools/` modules (`block.py`, `block_pin.py`, `conn.py`, `get.py`) show the pattern. Add `fsm.py` tools later (`add_state`, `add_transition`, `set_actions`, `validate`, `generate_hdl`); the FSM API mixin from §4.7 gives them a ready surface. Not in scope for the first milestones.
- **Scripting:** `ConnectEd/scripting` (QTest mouse driver) gives GUI tests for placing states and transitions without hand-built event code.
- **HDL import (later):** `hdl/vhdl` can already parse entities; extracting FSMs from `case`-on-state code is a larger project (Sigasi does it for visualisation; Aldec has a "code to graphics converter"). A read-only "visualise this architecture's FSM" is a possible later feature.

### 4.9 Testing

Follow the repo layout and `tests/README.md` rules (single `QApplication`, no `Cls.__new__`, `connect_ed_app` fixture).

- **Pure unit tests (no Qt):** `tests/unit/hdl/test_fsm_validate.py`, `test_fsm_plan.py`, `test_fsm_vhdl.py`, `test_fsm_verilog.py`: build `FsmModel` objects directly. Most semantic cases are asserted on the `FsmPlan` (language neutral, so each case is written once); the emitters get golden-file compares in `tests/fixtures/hdl/fsm/*.{vhd,v}`. **Every structural fixture is emitted in both languages** (written in ConnectEd syntax; a few also carry VHDL and Verilog text to test the verbatim path); a fixture that can only be generated in one is a sign that something language-specific has leaked into the model.
- **Compile check of generated code:** if a compiler is on PATH, analyse the goldens (`ghdl -a --std=08` or `nvc -a` for VHDL; `iverilog -g2001` or `verilator --lint-only` for Verilog); skip otherwise. CI is `windows-latest`, so make this a local or optional job rather than a blocker.
- **Equivalence check (optional, later):** simulate the VHDL and Verilog outputs of one fixture against the same stimulus and compare traces. The strongest test that the two back ends agree.
- **Item and scene tests (`tests/unit/widgets/`):** state/transition construction, anchor maths, sweep, resize keeps attachment, label geometry, XML round trip (the `test_text_item_geometry.py` pattern: save, load, compare), undo/redo of every command including the delete-state macro, copy/paste.
- **Property tests:** random diagrams round-trip through XML with identical `extractModel()` output.
- **Doc tests:** New → save → load via `Session`; closing with modified state prompts; `releaseUndoStacks` leaves no crash (as the review's native-crash note warns).
- **Scripted GUI test (`tests/integration/`):** drive Place → State, Place → Transition with `ConnectEd.scripting` mouse helpers, then generate HDL and compare to a golden.
- **Style gate:** `tools/coding_style.py`, ruff (CI already runs both).

### 4.10 Phased milestones

**Phase 0: groundwork (about a week)**
- **`ContainerItem` and its spike (§4.3)**: the generic container with free and list layouts, the `isIndependent` predicate replacing the `parentItem() is None` tests, exercised with existing item types in a schematic scene. This is independent of FSMs and goes first because everything else sits on it.
- Make `HdlFsmDiagramDoc` a real `Doc` and drop `unsupported=`; empty `FsmScene` option A, `FsmView`/`FsmSubWindow`, menu branch, icon, theme keys, XML shell and Version attribute. A new diagram is created with an empty **header** and an empty **body** (D1), both movable and resizable. File → New → HDL State Diagram opens it and saves/loads.
- Write `doc/FSM_SEMANTICS.md` (§4.4), in particular the timing of registered targets.

**Phase 1a: the Qt-free core** (can run in parallel with Phase 0; needs no GUI)
- `hdl/fsm/`: model, action splitting, validation, `plan.py` including entry/re-entry/exit expansion (D6), **both emitters** (two-process, case-based, combinational and registered outputs with hold or default, async or sync reset, enable, comments). `hdl/expr/`: the ConnectEd parser, type checker, constant evaluator and both printers (EXPRESSIONS.md), plus VHDL and Verilog lexers so that native text can be used unchanged in its own language (§4.5.1 rules 1 and 2).
- Pure tests and goldens in both languages; compile checks where tools are present.
- Doing this first proves D2–D4 on hand-built models before any drawing code depends on them.

**Phase 1b: MVP editor**
- Header: declaration items, list layout, reorder, in-place and table editing, port roles. Body: free layout, grow/clamp, move with contents.
- Items: state (with its four action blocks), transition (arc, self-loop, arrowhead), initial marker; Place and Edit interactions; labels for name/condition/actions; Properties dialogs; undo/redo, copy/paste, XML round trip.
- `extractModel()`; validation decorations; "Generate HDL…" writes a file and shows a preview; messages dock.
- Auto priority by creation order with the numbers shown, and the `else` flag (both are needed for any state with two exits to be deterministic; draft 1 had them in Phase 2).
- Tests per §4.9 (widget and doc levels).
- *Done when:* a UART/traffic-light style FSM can be drawn, validated, exported as VHDL and as Verilog, both compiled, and reopened without loss.

**Phase 1c: portable VHDL and Verilog syntax (D3)**
- `hdl/expr/`: VHDL and Verilog parsers onto the common tree; emission rules 3 and 4; portability markers; Require Portable Expressions; Convert Expression Syntax; target-language choice (either or both) in the generation settings.
- Equivalence test: one fixture, written in each of the three syntaxes, generated in both languages and simulated against the same stimulus. (The ConnectEd-syntax half of this test can run from Phase 1a.)
- *Done when:* the Phase 1b diagram, converted to VHDL syntax and to Verilog syntax, still generates both languages, both compile, and all simulations match.

**Phase 2: completeness of the single machine**
- Explicit priorities, junctions, global/interrupt transitions, multiple resets, wait states; combinational targets in entry/exit blocks if wanted (Q5).
- One- and three-process styles, if-style, encodings (one-hot, Gray, Johnson, manual) and synthesis attributes, architecture-only, VHDL-93, SystemVerilog option.
- New-diagram wizard; wider portable subset (shifts, multiply, conditional); identifier completion; rename-refactoring of ports into action text; docked Generated HDL view.

**Phase 3: structure**
- If wanted: hierarchical states (§3.6, Q3) and concurrent machines (Q4). The groundwork from D5 is in place; the presentation and semantics are not designed.
- Symbol/block generation into schematics; testbench stub; ASM-chart-like table view ("Transitions Table", Sigasi-style).
- Optional auto-layout.

**Phase 4: verification and tooling**
- Waveform-driven animation and coverage overlay (VCD/FST), breakpoints-by-state only if a simulator hook is ever added.
- HDL → diagram import for visualisation.
- AI/MCP tools.

---

## 5. Risks

| Risk | Mitigation |
|---|---|
| `DiagramScene` is schematic-shaped (netlist, symbols, sheet); subclassing drags it along | Option A for MVP, keep FSM code out of shared mixins, refactor to `BaseDiagramScene` after the first release (§4.2) |
| User-written text makes generation fragile | D4 limits user text to expressions; the generator owns statements, operators and placement. Portable expressions are parsed and type-checked (§4.5.1) |
| A translated expression simulates differently from its original (width extension, signedness) | Narrow portable subset, widths must match (X003), refuse rather than guess, equivalence test in §4.9. Native-only fallback means the subset never has to stretch |
| Expression parsers, checker and printers are a sizeable piece of new code | One parser (ConnectEd) is needed first and parameters need it anyway; the VHDL and Verilog parsers are staged later (Phase 1c); all Qt-free and testable in isolation |
| VHDL assumptions leak into the model, making Verilog a rewrite | Both emitters from Phase 1a; neutral types; every fixture emitted in both languages (§4.9) |
| Assignment-only actions (D4) prove too restrictive | Conditional behaviour goes on transitions, which is what the diagram is for; raw-statement escape hatch held in reserve (Q13) |
| Qt-parented containment breaks existing code that assumes top-level items or scene coordinates | One `isIndependent` predicate; Phase 0 spike with existing items before FSM work starts; logical-membership fallback behind the same `ContainerItem` API (§4.3) |
| Entry/re-entry/exit semantics surprise users (registered only, reset is not entry) | The edge table and timing diagram of §4.4 shown in the dialog's help; A007 and A009 diagnostics; generated-HDL preview |
| A state is dragged outside its body's frame | Free layout grows the container on drag, so it cannot happen by dragging; S007 catches hand-edited files |
| Hierarchy groundwork (D5) turns out wrong when hierarchy is designed | It is limited to things that are also right for a flat machine (body object, nested XML, initial ≠ reset); `Version` attribute allows migration |
| Semantics disagreements (Moore/Mealy/entry/exit) cause surprising HDL | Write semantics doc first; show generated HDL preview next to the diagram |
| Transition layout looks bad with many states | Auto sweep spreading, anchor memory, optional auto-layout; MVP targets tens of states |
| Test and UI breakage in existing code paths (`doc/REVIEW.md` lists numerous bugs; many fixed on `dev` 1–4 Dec) | Build FSM on top of fixed paths, keep a green CI, add FSM tests early |
| Unproven VHDL parser on fragments | Treat parser check as optional and non-blocking (Q6) |

---

## 6. Open questions

- **Q1.** *Settled (D2, D3, draft 9):* both languages from one diagram; three expression syntaxes (ConnectEd, VHDL, Verilog) on a common tree, defined in EXPRESSIONS.md, with its own open questions E3 to E6; one syntax per diagram for conditions and actions. **Still open:** is Verilog-2001 the right default output, with SystemVerilog as an option, or the reverse?
- **Q2.** Source of truth: diagram only (assumed), or round-trip with hand-edited HDL (Stately "sources" style)? Round-trip is much harder; assumed out of scope.
- **Q3.** *Deferred (D5).* Hierarchy presentation: child diagrams in separate windows (Aldec) vs nested on the canvas (Stately/Stateflow). Nothing done now depends on the answer (§3.6).
- **Q4.** *Deferred.* Concurrent machines: now leaning to several bodies on one canvas under the shared header (§3.6), not draft 1's separate tabs.
- **Q5.** *Mostly settled (D6):* entry, re-entry and exit are separate blocks, defined edge by edge in §4.4. **To confirm:** (a) Hold versus pulse is chosen per output (registered with or without a default), not per action. Is that the right place for it? (b) Should entry/re-entry/exit also be allowed to drive **combinational** outputs, meaning a pulse during the first cycle in the state, at the cost of one extra flop per machine? Left out of the MVP. (c) A self-transition runs re-entry only (not exit then entry), and reset does not run the initial state's entry block. Agreed?
- **Q6.** *Dropped.* The ANTLR VHDL parser is not used for expressions; `hdl/expr` has its own small parsers (§4.5.1). The ANTLR parser remains relevant to HDL import (§4.8).
- **Q7.** Where generated HDL is written and whether regeneration should refuse to overwrite files without the "generated" header.
- **Q8.** Code layout: flat `items/fsm_*.py` (matches the current flat layout) or a subpackage `items/fsm/`? A top-level `domains/hdl/fsm/` already exists for the document; should items/scenes/views live under `domains/` rather than `widgets/graphics/`?
- **Q9.** Keyboard shortcuts for the Place commands (`T` is already used by `placeTap`; Ctrl+G is bound twice in `Actions`: `viewGridDisplay` and `placeGate`, and Ctrl+P twice: `placeBlockPin` and `placeSymbolPin`, though only some are active at a time).
- **Q10.** Simulation overlay: VCD/FST file import vs a live link to a simulator (JanusHDL, GHDL, NVC are all on the user's machines). Which first?
- **Q11.** License constraints if borrowing ideas from GPL tools: ConnectEd is GPL-3.0 (`pyproject.toml`) and Fizzim is GPL, so reading its design is fine; copying code is not covered here.
- **Q12.** Minimum Python/Qt: CI tests 3.11 and 3.14; PyQt6 6.10.2 pinned. No new dependencies are required by this plan.
- **Q13.** Assignment-only action text (D4). This question is about what may be written *inside* an action block, and is separate from *when* a block runs (D6, Q5). Under D4 every line of every block (state, entry, re-entry, exit, transition) is `target = expression`. That covers "specify outputs on entry, re-entry and exit" completely. What it rules out is control flow inside a block (`if rx_valid then count = count + 1`), procedure/task calls, and HDL Designer's free-text extras (global actions, concurrent statements, extra declarations). The cost of allowing those is that free statements cannot be translated between languages, routed to the right process, or checked. Proposed: keep D4; a condition belongs on a transition (a self-transition with a condition and an action does the example above). Say if there is a case this cannot express.
- **Q14.** *Settled (D1):* header and body are container items, free rectangles that start stacked.
- **Q15.** Are internal signals wanted in the header (assumed, as a third compartment), or should the header be strictly the external interface, with signals declared in the body (which would scope them to a machine)? With containers either is easy: a declaration item could be accepted by a body too.
- **Q17.** Containment by Qt parenting (proposed, §4.3) or logical membership? Decided by the Phase 0 spike unless there is a preference.
- **Q16.** Timing of state actions on registered targets: aligned with the state via `next_state` (proposed, §4.4) or one cycle late?

---

## 7. Things I could not establish from the repo

(From draft 1, apart from the first item, which draft 2 resolved.)

- ~~Whether File → New → HDL State Diagram fails at run time.~~ Resolved: the type is marked unsupported (`1387e0e5`) until it is implemented (§4.2).
- Whether Adam has local, uncommitted FSM work, other branches in his checkout, or private notes on FSM design. Only the pushed branches were read. The `ac2` branch (last commit 10 Jan 2026) has the same three `fsm` files; I did not diff their contents against `dev`.
- Intended FSM design decisions: nothing in the repo (no TODO entry, no doc) describes them beyond the doc-type registration.
- Aldec's internal `.asf` format and Active-HDL's help pages: I did not find a public specification, and the Aldec help site was not reachable via the fetch tool. Aldec details come from Aldec's workshop notes, FAQ/application notes, the Active-HDL tutorial videos and third-party tutorials (§9). HDL Designer details come from the V2007.1 State Machine Editors manual, so newer versions may differ.
- StateCAD and Synopsys/Verdi FSM views were not studied in depth.
- Whether Adam wants this inside `widgets/graphics` or `domains/` (Q8).

---

## 8. Immediate next steps (suggested)

1. Confirm Q5 (a–c) and Q13; they fix the action semantics. The questions in EXPRESSIONS.md (E3 to E6) need answers before Phase 1a's expression work.
2. Write `doc/FSM_SEMANTICS.md`, settling Q16.
3. `ContainerItem` and its spike (§4.3, Q17), in a schematic scene with existing items.
4. Phase 1a: `hdl/fsm/` with both emitters and goldens, on hand-built models. No GUI needed, and it tests D2, D4 and D6 before anything is drawn.
5. The rest of Phase 0: doc stub made real, empty header and body on a canvas, XML shell.

---

## 9. Sources

Aldec
- Aldec FAQ, Code Generation Settings for State Machines: https://www.aldec.com/en/support/resources/documentation/faq/1014
- Aldec workshop notes, "FPGA Design & Verification in Aldec Active-HDL: Design Entry FSM": https://www.aldec.com/files/file/Design%20Entry-FSM_bw.pdf
- Aldec FSM Editor feature slides (Japanese): https://www.aldec.com/files/tutorials/FSM_Editor.pdf
- Aldec CADSTAR/FPGA tool training (State Diagram Editor features, `.asf`): http://www.pldworld.com/_hdl/4/aldec/CADSTARFPGATOOLTRAINING.pdf
- Aldec application note, HDL Debugging in Active-HDL (state machine tracing, breakpoints): https://www.aldec.com/en/support/resources/documentation/articles/1057
- Aldec FAQ (Japanese), graphical simulation and debug of state diagrams (current state yellow, Trace Over Transition, breakpoints on states): https://www.aldec.com/jp/support/resources/documentation/faq/1156
- Aldec product page text, HDL graphical entry, FSM coverage, state machine graphical debugging: https://www.aldec.com/en/solutions/do_254_compliance/hdl_detailed_design_and_verification/print_page
- Active-HDL Basics: FSM Editor (video, chapters and transcript): https://www.youtube.com/watch?v=Nv29UGHZHec
- Active-HDL Design Entry: FSM Editor (video): https://www.youtube.com/watch?v=HCMAjbp6f9I
- Shalagin, "Learning Active-HDL 7.1, Lesson 13: building efficient SDE projects" (Russian; priorities, comments, hierarchy, signal vs variable): https://kit-e.ru/izuchaem-active-hdl-7-1-urok-13-metody-postroeniya-effektivnyh-sde-proektov/
- Lesson 12 (Russian; State Properties dialog, entry/state/exit actions, global transitions): https://cyberleninka.ru/article/n/izuchaem-active-hdl-7-1-urok-12-proektirovanie-tsifrovyh-avtomatov (search-result excerpts only; the site refused direct fetch)

Siemens / Mentor HDL Designer
- State Machine Editors User Manual V2007.1 (copy hosted by University of Tennessee): https://web.eecs.utk.edu/~dbouldin/protected/hds_state_ed_user.pdf
- HDL Designer product page: https://eda.sw.siemens.com/en-US/ic/hdl-designer/

Others
- Fizzim home: https://fizzim.com/ and tutorial: https://fizzim.com/mydownloads/fizzim_tutorial_20160423.pdf
- Qfsm: https://github.com/AaronErhardt/qfsm and manual https://qfsm.sourceforge.net/qfsm_doc/user/qfsm.html
- Sigasi State machines diagram: https://www.sigasi.com/manual/visualizing-your-design/working-with-state-machines/diagram/
- Stately editor, states and transitions: https://github.com/statelyai/docs/blob/main/content/docs/editor-states-and-transitions.mdx ; sources: https://stately.ai/blog/2024-01-09-introducing-sources
- MathWorks Stateflow, states and state labels: https://www.mathworks.com/help/stateflow/ug/states.html
- MathWorks HDL Coder, guidelines for Stateflow charts (Mealy/Moore, clock-driven outputs, default state): https://www.mathworks.com/help/hdlcoder/ug/guidelines-for-hdl-code-generation-using-stateflow-charts.html
- AMD Vivado UG912, FSM_ENCODING: https://docs.amd.com/r/en-US/ug912-vivado-properties/FSM_ENCODING
- Xilinx StateCAD (Xcell article and a lab tutorial found via search, not read in detail): http://ebook.pldworld.com/_semiconductors/XILINX/DataSource%20CD-ROM/Rev.5%20(Q4-2001)/xcell_archives/xl38/xcell38_24.pdf , https://cseweb.ucsd.edu/classes/fa05/cse140L/Lab3Turorial/Lab3Tut.htm
- C. Cummings, "Coding And Scripting Techniques For FSM Designs With Synthesis-Optimized, Glitch-Free Outputs" (background on registered outputs and process styles; referenced by Fizzim; not read in full): https://web.eecs.utk.edu/~dbouldin/courses/551/fsm.pdf

Repo references (branch `dev`, commit `5a8899c0`)
- `ConnectEd/domains/hdl/fsm/diagram_doc.py`, `ConnectEd/core/doc.py`, `core/session.py`, `core/xml.py`
- `ConnectEd/domains/hdl/schematic/diagram_doc.py`
- `ConnectEd/widgets/graphics/scenes/diagram/__init__.py`, `scenes/symbol.py`, `scenes/diagram/cmd/__init__.py`, `scenes/diagram/api/add.py`, `scenes/diagram/xml.py`
- `ConnectEd/widgets/graphics/items/polyline.py`, `block.py`, `segment.py`, `label.py`, `mixin/primary.py`, `role.py`; `widgets/graphics/painter_path.py`; `widgets/graphics/properties.py`
- `ConnectEd/widgets/graphics/views/diagram/` (`__init__.py`, `state/idle.py`, `state/place.py`, `interaction/__init__.py`)
- `ConnectEd/widgets/window/menu_bar/__init__.py`, `actions.py`
- `doc/REVIEW.md` (items 15 and the HDL-export remarks), `doc/AI_MCP.md`, `tests/README.md`
