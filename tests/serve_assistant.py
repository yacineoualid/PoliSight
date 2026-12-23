"""The assistant of the language model, for the browser test: its own page and its own work, a local copy of
the sites and a stand-in engine. Arguments: the folder of the studies, and a folder for the stand-ins."""

import sys
from pathlib import Path

from polisight.setup import catalogue, install, server
from tests.fake_engine import write_engine
from tests.local_sites import LocalSites

home, folder = Path(sys.argv[1]), Path(sys.argv[2])
folder.mkdir(parents=True)
with LocalSites(folder) as sites:
    sites.pause = 0.25
    catalogue.FILE = sites.catalogue
    install.Sites = sites.reach                                                       # type: ignore[assignment,misc]
    raise SystemExit(server.start(home, browser=False, engine=write_engine(folder / "engine")))
