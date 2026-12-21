import os
import sys
from pathlib import Path

import pytest

BASE = Path(__file__).resolve().parents[1]
os.environ.setdefault("FILEKNIFE_LANG", "tr")   # most tests are written with the Turkish source strings
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))


@pytest.fixture
def png(tmp_path):
    from PIL import Image
    p = tmp_path / "Tatil fotoğrafı - deniz kenarı.png"
    Image.new("RGB", (320, 200), (200, 120, 40)).save(p)
    return p


@pytest.fixture
def jsonfile(tmp_path):
    p = tmp_path / "rapor.json"
    p.write_text('{"firma": "Örnek", "urunler": [{"kod": "A1", "fiyat": 10}]}', encoding="utf-8")
    return p
