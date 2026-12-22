"""Testes de higiene do repositório: workflows, requirements e documentação alinhada."""

import re
import subprocess
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]


def _wf(nome):
    return (RAIZ / ".github" / "workflows" / nome).read_text(encoding="utf-8")


def test_workflows_disparam_em_main_e_master():
    for nome in ("testes.yml", "coleta-brasil.yml", "coleta-pacifico.yml",
                 "boletim.yml", "coleta-chuva-longa.yml"):
        s = _wf(nome)
        if "branches:" in s:
            assert "main" in s and "master" in s, nome


def test_jobs_de_coleta_usam_branch_padrao_e_requirements_separados():
    for nome in ("coleta-brasil.yml", "coleta-pacifico.yml", "boletim.yml", "coleta-chuva-longa.yml"):
        s = _wf(nome)
        assert "ref: main" in s, nome
        assert "requirements.txt" in s and "requirements-coleta.txt" in s, nome


def test_workflow_de_testes_prova_coleta_dry_run():
    s = _wf("testes.yml")
    assert "coleta-dry-run" in s
    assert "python scripts/coletar.py noaa" in s


def test_requirements_separados_existem_e_fixam_versao():
    app = (RAIZ / "requirements.txt").read_text(encoding="utf-8")
    col = (RAIZ / "requirements-coleta.txt").read_text(encoding="utf-8")
    dev = (RAIZ / "requirements-dev.txt").read_text(encoding="utf-8")
    assert "streamlit==" in app and "rasterio" not in app
    assert "rasterio==" in col and "streamlit" not in col
    assert "pytest==" in dev
    assert "-r requirements.txt" in dev and "-r requirements-coleta.txt" in dev
    for txt in (app, col, dev):
        for ln in txt.splitlines():
            ln = ln.strip()
            if ln and not ln.startswith("#") and not ln.startswith("-r "):
                assert re.match(r"^[A-Za-z0-9_.-]+==", ln), ln


def test_docs_nao_contradizem_status():
    md = {p.name: p.read_text(encoding="utf-8") for p in (RAIZ / "docs").glob("*.md")}
    md["README.md"] = (RAIZ / "README.md").read_text(encoding="utf-8")
    tudo = "\n".join(md.values())
    assert "fase posterior" not in tudo
    assert "experimental" in md["metodologia.md"]
    assert "não validado" in md["metodologia.md"].lower() or "nao validado" in md["metodologia.md"].lower()
    assert "0,5%" in md["metodologia.md"] or "0.5%" in md["metodologia.md"]
    assert "37" in md["operacao.md"]  # atraso do RONI SON/2026 desde a publicação esperada


def test_sem_cache_versionado():
    gi = (RAIZ / ".gitignore").read_text(encoding="utf-8")
    assert "__pycache__" in gi and ".pytest_cache" in gi
    try:
        r = subprocess.run(["git", "ls-files"], cwd=RAIZ, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return
    if r.returncode != 0:
        return
    for ln in r.stdout.splitlines():
        assert "__pycache__" not in ln and ".pytest_cache" not in ln, ln
