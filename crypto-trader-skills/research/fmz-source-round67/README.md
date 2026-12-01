# Exact FMZ source checks

Copy these files into scratch alongside the pinned strategy documents named 1389.md, 1391.md, 1850.md and 4416.md. The previous round coverage audit lists the pinned public URLs. Save the corresponding public FMZ pages as publisher-1389.html, publisher-1391.html, publisher-1850.html and publisher-4416.html. The canonical report records all input hashes.

Run this with Node and Python available and network access disabled for the source checks.

~~~text
python verify_fmz_source67.py PATH_TO_RESEARCH PATH_TO_REPRODUCED_ROUND62_GRID_SCRATCH
~~~

The first argument is the public research directory. The second contains the reproduced inputs and receipts from the [round 62 grid qualification](../fmz4415-round62/qualification-notes.md). The spot-fill fixture uses the verified prior recorded quote and fill from its public report.
