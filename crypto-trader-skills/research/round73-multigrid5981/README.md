# Hummingbot #5981 Multi Grid Strike

The public issue includes a Derive ETH-PERP configuration with one buy grid. The matching controller allocates 899% of the declared capital. The pinned Derive connector rejects its HEDGE mode and cannot apply the requested 5× setting on that route. The archive establishes traded prices and quantities across three sessions. An executable order-book and funding path is still required. [Public issue and configuration](https://github.com/hummingbot/hummingbot/issues/7845) · [Detailed evidence](../nonpine-round73-hummingbot-multi-grid-5981.json)

Run the following in an environment with the Python packages required by the linked verifier. Set `<grid-verifier>` to the absolute path of [verify_grid5978.py](../round69-grid5978/verify_grid5978.py).

```text
python stage_multigrid5981.py --folder <scratch-folder> --base <grid-verifier>
python verify_multigrid5981.py --folder <scratch-folder> --base <grid-verifier> --write
python verify_multigrid5981.py --folder <scratch-folder> --base <grid-verifier>
```

The stager reads only two named public strategy settings from the issue archive and keeps the fields used by the replay. The verify-only run checks the regenerated receipt byte for byte.
