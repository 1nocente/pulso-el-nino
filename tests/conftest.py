import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))

FIX = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture
def fixture_bytes():
    def _ler(nome: str) -> bytes:
        return (FIX / nome).read_bytes()
    return _ler
