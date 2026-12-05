"""What a client is told when it connects.

Most clients put this text in front of the model and nothing else: they do
not fetch the prompt (``ai/prompt.md``) unless the user asks. So it carries
the rules a diagram goes wrong without. The app's server and the stdio shim
both send it. Keep it short: some clients cut it off at 2000 characters.
"""

from __future__ import annotations

from ...core.defs import APP_NAME

from .names import PROMPT_NAME

MAX_INSTRUCTIONS_CHARS = 2000

INSTRUCTIONS = f"""\
Tools for editing diagrams in the running {APP_NAME} application. A diagram \
is one HDL design unit: a VHDL entity or a Verilog module.

Start: call get_active_view (or list_documents) to get a view ref; most \
tools take one. Read before you edit: get_sheet, get_items, \
get_item_details, get_netlist. A ref such as item:12 stays the same for as \
long as its object exists.

Layout: positions are in sheet units, origin at the top left, Y downwards. \
Keep everything on a 10-unit grid and inside the sheet border. Put input \
ports on the left, rotated by 180 degrees, and output ports on the right. \
Stack related ports one grid step apart, in the same order as the block \
pins they serve. Label blocks U1, U2, and so on.

Names: a bus has a range suffix, as in data[7:0]; one bit of a bus has an \
index suffix, as in data[3]. A wire takes its name from a net label placed \
on it, or else from a port it connects to.

Wiring: after you wire, call get_netlist and check that each net connects \
what you meant. A net with no name still needs a net label or a port.

Every edit is one undo step, and the user sees it happen. Use undo to take \
back a mistake. {APP_NAME} asks the user before it saves over another file \
or closes a document with unsaved changes; if the user declines, do not \
try another way.

The prompt {PROMPT_NAME} holds the full guide."""
