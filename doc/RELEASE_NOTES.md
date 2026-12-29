# Release notes

## Unreleased

### AI features now work through an MCP client

The AI chat panel inside ConnectEd has been removed. In its place, ConnectEd can let an AI client that you already use, such as Claude Code, Claude Desktop, VS Code or Cursor, read and edit your diagrams. It does this through MCP (the Model Context Protocol).

**What you need to do**

- To keep using AI with ConnectEd, set up a client. [MCP_CLIENTS.md](MCP_CLIENTS.md) shows how, step by step.
- If you do not use AI features, you need do nothing. The MCP server is off unless you turn it on.

**What changed**

- The **AI > New Chat** and **AI > Settings** menu items are gone. The AI menu now has **MCP Server**, which turns the server on and off, and **Copy MCP Client Config**.
- ConnectEd no longer talks to an AI provider itself, so it no longer stores provider profiles or API keys. The first time you start this version, it deletes the profiles and keys that earlier versions stored. Your AI client now holds its own account details.
- If you used a local model through Ollama or another OpenAI-compatible server, you now need an MCP client that can use that model.
- The setting `ai/confirm_destructive` is now `mcp/confirm_destructive`. Your choice is carried over.
- The `openai` and `anthropic` packages are no longer needed. The MCP support is optional: install it with `pip install -e ".[mcp]"`.

**What an AI client can do that the chat could not**

- Edit much more: ports, gates, net labels, taps, wires, shapes and text; move, rotate, copy and delete; change any property; and open, save and close documents.
- Check its work by reading the netlist.
- Every edit is one step in the undo history, and ConnectEd asks you before a client saves over another file or discards unsaved changes.

**For script authors:** `AiChatDock`, `AiChatManager` and `AiManager` are no longer available from `ConnectEd.scripting`.

### Rotating several items

**Rotate CW** and **Rotate CCW** (the `]` and `[` keys and the Edit menu) now turn a selection of several items as a group, about the centre of the selection. Before, they turned each item in place. The context menu still turns the group about the point where you opened the menu. In both cases the pivot is now snapped to the grid when snap is on, so items on the grid stay on it. One item still turns in place. To turn several items in place, set their Rotation in the Properties dialog.

Wires in the selection now turn with it, and stay connected to the items that turn with them. So **Select All** followed by `]` turns a whole wired diagram. Before, a wire in the selection caused an error. As with Move, a wire you leave out of the selection stays where it is and is detached from the items that turn, and a turned wire joins whatever it lands on.

### Changing the size of a diagram

**File > Page Setup...** changes the size of the sheet, for example from A4 to A3. Choose a standard size, A4 to A0 or A to E, in landscape or portrait, or give a width and height of your own. The items stay where they are. The change is one step in the undo history.

### Marking ports and pins no connect

The right-click menu of a port, a block pin, or a pin in the symbol editor now has **No Connect**, with a tick when it is on. Use it to mark a port or pin that you mean to leave unconnected. The mark is saved with the diagram or symbol, and is also in the **Properties** dialog. It is off to begin with. A cross is drawn on the end of a marked port or pin, and stays there if you connect a wire to it, so that you can see the mistake. Nets are worked out as before. The pins of a placed symbol show the mark set in the symbol editor.

### Fixes

- An installed copy of ConnectEd now has its icons, fonts and primitives library, and starts with the `connected` command.
- `ConnectEd --version` now prints the version. The `--exec` option, which did nothing, is gone.
- The status bar now names what you are editing, for example "And Gate Properties" or "Symbol Properties". Before, it showed `{Item}` and `{Diagram}`.
- **Cancel** in the right-click menu, while you are placing or moving something, now returns the view to idle.
- Right-clicking an item that is not selected now selects it, so **Cut**, **Copy** and **Delete** in the menu act on that item. Before, they acted on whatever was selected, which could be something else. Right-clicking one of several selected items still acts on them all.
- **Slide** and **Move** in the right-click menu now keep items on the grid when snap is on.
- **Duplicate** (Ctrl+D, the Edit menu and the right-click menu) now works: a copy of the selection follows the mouse until you click to place it, or press Esc. Before, it did nothing, and the diagram ignored clicks until you pressed Esc. It is greyed out when nothing is selected that can be duplicated.
- Dragging with Ctrl held to duplicate items no longer fails when a label is part of the selection.
- The **Properties** dialog can now change every kind of value: numbers, colors, line and fill styles, fonts, directions, alignment and origin, and the check boxes, such as **MirrorH**. Before, it could change only text. Custom properties can now be changed there too. A value that an item does not use, such as a gate's **Line Width**, is now read-only.
- **Query** (Ctrl+Q and the Edit menu) now works with items selected: it shows their properties in a small window. Before, it failed with an error.
- **Save** and **Save As** now work when a library window is active, and so does **Theme**. Commands that need a diagram, such as **Select All** and **Properties**, are greyed out there. Before, they failed with an error.
- Changing the theme now repaints every open window at once.
- Pressing Esc while you drag out a selection or zoom rectangle, or pan, now removes the rectangle or the hand cursor.
- Dragging a selection rectangle with Shift now adds to the selection, and with Ctrl toggles the items inside it. Before, both dropped the existing selection first.
- Alt+click, where items overlap, now lets you choose which one to select. Before, choosing one failed with an error. Pressing Esc leaves the selection as it was.
- Each window now keeps its zoom and position when you switch to another window and back, or minimize, restore or maximize it. Before, it went back to showing the whole sheet.
- Dragging a label now moves it with the pointer when its item is rotated or mirrored, as every input port is, and it lands where you drop it. Before, it could move the wrong way.
- Resizing a rotated or mirrored rectangle, ellipse or block by its handles now works: the handle follows the pointer, and the opposite side stays where it is. Before, the wrong side could move. A shape made as small as it can be also no longer slides along.
- A rotated line now keeps its rotation when the diagram is saved, and lines have a **Rotation** property. **X2** and **Y2** are where the second end would be without the rotation. Before, rotating a line caused an error, and it was saved unrotated.
- The ends of a rotated line, and the handles of a rotated polyline, now follow the pointer, and the other end or side stays where it is.
- Diagrams with hundreds of labelled wires are much faster to work with. Deselecting 200 of them took over a minute, and now takes a fraction of a second. Deleting many items at once, and undoing that, is also much faster.
- Saving a diagram again without changing it now gives the same file, so version control shows only real changes. The first save of an older file renumbers its netlist once.
- Undoing a delete now puts items back at their old depth. Before, they came back in front of everything else.
- Net names are now right after every move and undo. Before, a net could keep the name of a label that it had only passed over, and a wire that stretched onto a label did not take its name until the file was reopened.
- Copies of overlapping items, made with Duplicate or Copy and Paste, now overlap in the same way as the originals.
- Undoing an AI tool's delete of an item's label now puts the label back on its item. Before, the diagram could not be saved afterwards.
- Opening a file made by a newer version of ConnectEd, or one with parts that ConnectEd cannot read, now says so. Saving over such a file would delete those parts, so ConnectEd asks first and offers Save As. Files now record the version of their format, which is added the next time each file is saved.
- **Place > Pin** in the symbol editor now adds a pin to the symbol. The pin follows the pointer round the outline until you click. Drag a pin to move it round the outline, and press Delete to remove the selected pins.
- **Delete** and **Cut** in the symbol editor now leave the symbol's outline alone. Before, **Select All** and then **Delete** removed it, with its pins. **Copy** leaves the outline out too.
- When you drag several selected pins of a block or a symbol, the pin you grabbed now follows the pointer. Before, any one of them could, so they could jump.
- Right-clicking a symbol, or the outline in the symbol editor, now opens a menu. Before, it failed with an error.
- In the right-click menu of a text item, **Edit**, **Origin**, **Alignment** and **Mirror** now work, and so does **Edit** in the menu of a port. Before, they failed with an error.
- The right-click menu of a gate now has **Properties**, and lists **Rotate CW** and **Rotate CCW** once instead of twice.
- The right-click menus of ports, gates and block pins no longer offer **Appearance**, as these have no colors or lines of their own to change.
- **Appearance** now works with different kinds of item selected, as after **Select All**. A setting that differs between them is shown without a value, and is changed only if you choose a new one. Before, it failed with an error.
- **Rotate CW** and **Rotate CCW** in the symbol editor now leave the symbol's outline alone and turn whatever else is selected. Before, they failed with an error if the outline was selected.
- The light theme now draws ports, pins, gates, blocks, wire ends, labels and text in black. Before, they were yellow and hard to read.
- **Zoom Area** with an empty rectangle now does nothing. Before, it zoomed out to 1%.
- Renaming a diagram, a library or a symbol in the navigator now counts as an unsaved change: the asterisk appears, and closing asks you to save. Before, the new name could be lost without a word.
- A symbol library now shows its own name in the navigator and its window title. Before, it always showed as "Untitled", and a new name given in the navigator was not saved.
- Renaming something in the navigator no longer puts its asterisk in the name, and an empty name is ignored.
- Renaming a symbol in the navigator while its editor is open now keeps the new name. Before, the next commit put the old name back.
- ConnectEd can now be started with the names of files to open, for example `connected top.sch.hdl.ce`. Before, they were ignored.
- A mistyped command-line option, or a port that is not valid for `--mcp-port`, now gives a message, and ConnectEd does not start. Before, a mistyped option was ignored, and a bad port ended in a traceback.
- Text with an invisible control character in it, such as a form feed pasted from a PDF, no longer stops the diagram being saved. A page break from a PDF, or a Shift+Enter line break from Word, becomes a line break in block text and a space in a single line, so words are not joined. Other control characters are removed.
- The log file no longer grows without limit, and is no longer written to whatever folder ConnectEd was started from. It is now kept with your other ConnectEd data (on Windows, `%LOCALAPPDATA%\ConnectEd\ConnectEd.log`), is capped at 1 MB, and keeps the three files before it. A `ConnectEd.log` left in another folder by an earlier version can be deleted.
- Committing a change to a symbol in a diagram now updates the instances already placed there. A wire stays connected if the symbol still has a pin of that name, and follows the pin if it moved. A wire on a pin that was removed or renamed stays where it is, ending in free space where the pin was. Before, instances kept the old outline and pins until the diagram was reopened.
- A saved symbol library now opens with its name and its symbols. Before, it opened empty and untitled.
- Renaming a symbol now works, from the navigator and from the symbol editor, and renames the symbol's instances in the diagram. A name that another symbol already has is refused, with a message in the status bar.
- A symbol that has been committed but not yet saved is now marked as changed in the navigator.
- Lines, rectangles, ellipses, polylines and text drawn in the symbol editor are now saved with the symbol, and so are changes to its properties, its labels and its name. Before, only the outline and pins were saved.
- A symbol's outline size is now saved with it, and the lines, rectangles, ellipses, polylines and text inside a symbol are saved and are shown in the symbol editor and the library preview. Before, a saved symbol lost its size and its graphics.
- Undoing a resize of a polyline from a grip now puts its points back exactly. Before, a drag past the opposite side came back at a different size.
- Deleting a block pin no longer deletes the wires attached to it. As when a port or gate is deleted, the wires stay and end in free space where the pin was.
- Text, labels and net labels with padding: turning off **Auto Width** or **Auto Height**, or resizing from a grip, no longer makes the box jump by the size of the padding.
- **Auto Width** and **Auto Height** can now be undone.
- Undoing a resize of text from a grip now restores the size it had, including an automatic size. Before, it left a fixed size.
- Switching a text item between a single line and a block no longer leaves a stray copy of the old text on the diagram.
- Changing a gate's **Inputs** property now takes effect: the gate gains or loses input pins and each is inverted as the letters say (`H` or `L`, one per input). Before, the change was ignored. A wire on a pin that moves or is removed stays where it is, detached.
- Changing a wired item's position, rotation or mirroring in the Properties dialog no longer leaves its wires attached to pins that have moved away. As with Move, the wires stay where they are and are detached from those pins.
- Rotating a single wired item in place no longer leaves its wires attached to pins that have moved away. As with Move, the wires stay where they are and are detached from those pins. A pin that the turn does not move, such as a port's, keeps its wire.
- A net label now names its net as soon as it is added, and the name is removed when the label is deleted. Undo and redo keep the name in step.
- A net connected to several names now always gets the same one, and ConnectEd logs a warning if net labels, taps or ports disagree. A net label wins, then a tap, then a port, then a pin. [NET_NAMES.md](NET_NAMES.md) gives the full rules. Before, the choice between, say, two input ports could differ each time you opened the diagram.
- Renaming a port, a pin, or a block's or symbol's reference now renames its net at once. Before, the net kept the old name until the diagram was reopened.
- Blocks and symbols with no reference no longer have their nets joined. Before, the `clk` pins of two such blocks were on one net named `_clk`. The first time you open a diagram saved with such a net, the log says that the net was not found; save the diagram to clear this.
- When an AI client moves an item, or you resize a block, a wire that stretches across a pin or the end of another wire is now connected there at once. Before, it was connected only when the diagram was reopened.
- Deleting a wire from a junction on a straight wire now leaves one wire. Before, it left two, end to end, until the diagram was reopened.
- Two pins, ports or taps placed on each other are now connected, for as long as they touch. So two blocks can be joined by putting them side by side. Moving one away disconnects them. Sliding it away the way that the pins point keeps them connected, and draws a wire between them, unless that wire would touch another net. Before, they looked connected but were not. In a diagram saved by an earlier version, pins that already touch stay as they were until you move one of them or draw a wire to them.
- A tap now keeps its suffix label when the diagram is reopened, and the wire it feeds is named for the part of the bus it takes out, such as `data[3]`. Before, every tapped wire was plain `data`. A diagram saved by an earlier version still has its labels, unless it was opened and saved again since.
- A net label such as `data[3]` can now say which part of a bus a wire takes when its tap has no suffix. Before, the range of the whole bus became unresolved.
- Pressing Delete or Cut with only a junction dot selected now leaves it alone, as it belongs to its wires. Before, the dot vanished but the netlist kept it.
- A diagram that contains a tap can now be saved and opened.
- Wiring to the bus side of a tap no longer raises an error.
