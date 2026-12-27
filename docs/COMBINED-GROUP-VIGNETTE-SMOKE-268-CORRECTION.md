# Held fixture-only absolute sequence index correction
Prior 2595f2d actual failure receipt 678ca837 remains intact.
The intended third selected range [1,2) requires frame_00000001.png
by native png_sequence absolute frame indexing (server -start_number,
pack range(start,end)). Fix the independent expected archive members to
explicit caller indices (0,0,1); no arbitrary archive naming accepted.
Add finite markers after exact marker plan, exact save/reopen and inventory,
and third PNG decode before independent blue pixel oracle.
All prior assertions, full-pixel tests, source/inventory checks, exact
product bytes, runtime and ownership/resource/network guards unchanged.
The actual earlier immediate exception was unobserved. No product defect
or success claim; independent review before future execution.
