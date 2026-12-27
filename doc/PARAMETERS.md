# Parameters

A diagram, and the blocks and symbols within it, may have parameters. These correspond to VHDL generics or Verilog parameters.

I propose to expose these to the user via a Parameters dialog with a table showing...
  - Name (string)
  - Value (expression string)
  - expression syntax (ConnectEd, VHDL, Verilog)
  - Visible (bool)

If one or more parameters are visible then a table item, auto generated from its contents, will be displayed.
