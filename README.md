# ConnectEd

ConnectEd (**Connect**ion **Ed**itor) is a diagramming tool for HDL designers. Similar to an EDA schematic editor, it allows designs to be built by from hierarchical blocks, symbols (e.g. simple gates and vendor primitives), ports, wires and busses.

Today, ConnectEd draws, saves and edits diagrams. An AI client can also read and edit them: see [doc/MCP_CLIENTS.md](doc/MCP_CLIENTS.md).

These are planned, for both VHDL and Verilog, and do not work yet:
- exporting diagrams to HDL
- creating blocks from the interfaces in existing HDL source

**This project is in an early stage of development.**

## Development

See [README-DEV.md](README-DEV.md) for venv setup, tests, and Cursor / VS Code
extensions.

## Acknowledgements

ConnectEd is written in Python, and built on the PyQt6 Python bindings for Qt.
