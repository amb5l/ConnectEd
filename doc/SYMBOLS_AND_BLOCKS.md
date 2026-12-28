# Symbols and blocks

How symbols and blocks differ, and what can be changed on a diagram.

**Status:** this is the agreed design. Only step 1 of [Order of work](#order-of-work) is done.

## The difference

What separates them is who owns the pins, not whether the pins move.

| | Block | Symbol |
|---|---|---|
| Made | On the diagram, as a one-off | In the symbol editor, normally kept in a library |
| Owner of the pins | The block | The definition, shared by every copy |
| Pins added, deleted, renamed or given a direction | On the diagram | In the symbol editor |
| Graphics, and dot and clock on pins | No | Yes, in the symbol editor |
| Pins moved on the diagram | Yes | Only pins that are not fixed |
| Resized on the diagram | Yes | Only in the directions that the definition allows |

So an XOR gate can have fixed pins that match its graphics, while an FPGA memory can be laid out much like a block. A symbol can also mix the two.

## Set in the symbol editor

| Attribute | Belongs to | Default | Effect on a placed symbol |
|---|---|---|---|
| Fixed | Each pin | On | The pin's edge and offset cannot be changed |
| Resizable X | The symbol | Off | The width can be changed |
| Resizable Y | The symbol | Off | The height can be changed |

These limit placed symbols only. In the symbol editor, every pin can be moved and the outline can be resized.

### Fixed pins and resizing

A symbol can be resizable and have fixed pins. [Offsets](EDGE_LOC.md) are measured from the top or left end of an edge, so:

- A fixed pin on the right or bottom edge moves with that edge, and keeps its offset.
- Dragging the top or left edge moves the corner that offsets are measured from, and fixed pins move with it. Other pins stay where they are on the sheet, as a block's do.
- A symbol cannot be made too small for the offset of any of its pins.

Graphics do not stretch. If they must meet the pins on both sides, leave that direction not resizable.

## Set on the diagram

**Lock Size and Pins**, in the context menu of a placed block or symbol, prevents:

- resizing
- moving any pin
- adding or deleting a block's pins

It applies to the mouse, the Properties dialog and AI tools. The block or symbol can still be moved, rotated and mirrored. A locked symbol still follows changes to its definition.

A pin can therefore be moved on a diagram only if it is not fixed and its block or symbol is not locked.

## Saving

- A placed symbol saves its size, in each direction that is resizable, and the location of each pin that has been moved. Everything else follows the definition.
- Moved pins are saved by name, so pin names must be unique within a symbol.
- If a pin becomes fixed, or a direction stops being resizable, placed symbols go back to the definition's value.
- **Reset Pin Positions** puts the pins of a placed symbol back where the definition has them.
- The file format version goes up, so that an older ConnectEd warns that it cannot read everything.

## Order of work

1. Move and delete pins in the symbol editor. **Done.**
2. Place symbols on a diagram.
3. Fixed pins, and saving the pins that have been moved.
4. Lock Size and Pins.
5. Resizable X and Y.
