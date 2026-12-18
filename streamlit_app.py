"""image-archive studio on Streamlit Community Cloud (or any host that runs ``streamlit run``).

The studio itself lives in the package (``src/image_archive/app.py``); this file only
starts it, so the hosted version is always the one released on PyPI.
"""

import runpy

runpy.run_module("image_archive.app", run_name="__main__")
