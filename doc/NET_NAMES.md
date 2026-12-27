# Net names

A net takes its name from the things connected to it. This is how ConnectEd chooses when there is more than one.

## Order of precedence

The highest in this list wins:

1. Net label
2. Bus tap, which gives the name of the bus it taps, and the part it takes out (`data[3]` for a tap `[3]` on `data[7:0]`)
3. Input port
4. Bidirectional port
5. Output port
6. Block or symbol pin, as `reference_pin` (for example `U1_clk`)

A net label comes first because it is a deliberate choice of name for that net. Gate pins, and ports with no direction, do not name nets.

## Ties

Within a rank, the first name in alphabetical order wins, with capitals before lower case. Pins are ordered by reference, then by pin name. The same drawing therefore always gives the same names.

## Conflicts

If net labels, taps or ports give one net different names, ConnectEd logs a warning that lists the names and says which is used. It warns once, and again only if the conflict is resolved and then comes back.

- Pins never cause a warning, as most nets connect several.
- `data[7:0]` and `data[3]` are not in conflict, as both have the name `data`.

## Blank names

A blank name is ignored. A pin does not name its net if either the pin or its block or symbol has no name to give: `_clk` would join unrelated nets. A net that nothing names is unresolved, and is separate from every other net.

A bus range still counts without a name, so a wire to the pin `d[7:0]` of a block with no reference is drawn as a bus.

A tap with no suffix gives its wire the name of the bus, but does not say which part. A net label, port or pin on the wire can say, for example `data[3]`.

## Nets with the same name

Wires on a diagram that end up with the same name are one net, whether or not they touch. The parts of a bus, such as `data[3]` and `data[7:4]`, belong to its net, which has the widest range among them.

## Renaming

Net names are worked out again as soon as a label, port, pin or reference changes, including by undo and redo. They always match what reopening the saved file would give.

## Comparison with other tools

| Rank | KiCad | OrCAD Capture |
|---|---|---|
| 1 | Global label | Named net |
| 2 | Global, then local power pin | Hierarchical port |
| 3 | Local label | Off-page connector |
| 4 | Hierarchical label | Power symbol |
| 5 | Sheet pin | Net alias |
| 6 | Symbol pin | System-generated name |

ConnectEd follows KiCad, where a label on the sheet beats a port. In OrCAD a port beats a net alias. Both settle remaining ties alphabetically, and both can warn about a net with several names.

The KiCad order is from its [source code](https://gitlab.com/kicad/code/kicad/-/raw/master/eeschema/connection_graph.cpp). The OrCAD order is from search extracts of its [user guide](https://resources.pcb.cadence.com/orcad-x-capture-user-guide/16-design-netlisting), which could not be opened to check.
