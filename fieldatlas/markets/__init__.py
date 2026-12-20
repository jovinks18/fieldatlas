import os
from pathlib import Path

DATA = Path(os.getenv("FIELDATLAS_DATA", "data"))
