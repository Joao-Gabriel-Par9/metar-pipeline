"""Testes sem internet: extração do HTML do Ogimet, comparação de fontes e limpeza do dataset.

Rode com `python -m pytest` ou, sem pytest, com `python tests/test_sources_spreadsheet.py`.
"""
import os
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from metar_app.sources import comparar_fontes, extrair_ogimet  # noqa: E402
from metar_app.spreadsheet import cobertura_mensal, formato_longo, montar_dataset  # noqa: E402

HTML = """<pre>METAR SBGO 181400Z 34008KT 9999 FEW007 SCT025 BKN080
      22/20 Q1015=
METAR COR SBGO 190400Z 02005KT CAVOK 22/21 Q1013=
METAR SBGO 181400Z 34008KT 9999 FEW007 SCT025 BKN080 22/20 Q1015=</pre>"""


def test_extrair_ogimet_junta_linha_quebrada_e_tira_repetido():
    df = extrair_ogimet(HTML, "SBGO", 2026, 11)
    assert len(df) == 2
    assert df.loc[0, "metar_bruto"] == "METAR SBGO 181400Z 34008KT 9999 FEW007 SCT025 BKN080 22/20 Q1015"
    assert df.loc[1, "data_hora_utc"] == pd.Timestamp(2026, 11, 19, 4, 0)


def test_comparar_fontes():
    iem = pd.DataFrame({"metar_bruto": ["COR SBGO 190400Z 02005KT CAVOK 22/21 Q1013",
                                        "SBGO 182137Z 34012KT 9999 -TSRA BKN019 24/21 Q1013"]})
    ogimet = extrair_ogimet(HTML, "SBGO", 2026, 11)
    situacao = dict(comparar_fontes(iem, ogimet).values)
    assert situacao["COR SBGO 190400Z 02005KT CAVOK 22/21 Q1013"] == "nas duas"
    assert situacao["SBGO 182137Z 34012KT 9999 -TSRA BKN019 24/21 Q1013"] == "só no IEM"
    assert list(situacao.values()).count("só no Ogimet") == 1


def test_montar_dataset_fica_com_o_cor_e_calcula_hora_local():
    quando = pd.Timestamp(2026, 11, 19, 4, 0)
    brutos = pd.DataFrame({
        "data_hora_utc": [quando, quando, quando],
        "metar_bruto": ["SBGO 190400Z 02005KT 9999 FEW030 22/21 Q1013",
                        "COR SBGO 190400Z 02005KT CAVOK 22/21 Q1013",
                        "SBGO 190400Z 02005KT 9999 FEW030 22/21 Q1013"],
        "fonte": "IEM",
    })
    df = montar_dataset(brutos)
    assert len(df) == 1 and bool(df.loc[0, "cor"]) and bool(df.loc[0, "cavok"])
    assert df.loc[0, "hora_local"] == pd.Timestamp(2026, 11, 19, 1, 0)


def test_cobertura_e_formato_longo():
    horas = pd.date_range("2026-10-01", periods=48, freq="h")
    brutos = pd.DataFrame({
        "data_hora_utc": horas,
        "metar_bruto": [f"SBGO {h:%d%H}00Z 02005KT 9999 FEW030 22/21 Q1013" for h in horas],
        "fonte": "IEM",
    })
    df = montar_dataset(brutos)
    cob = cobertura_mensal(df)
    assert cob.loc[0, "mes"] == "2026-10" and cob.loc[0, "horas_com_metar"] == 48
    assert cob.loc[0, "horas_no_mes"] == 744
    longo = formato_longo(df)
    assert set(longo["grupo"]) >= {"vento_kt", "camada1_cob", "qnh_hpa"}
    assert "cor" not in set(longo["grupo"])  # valores False ficam de fora


class _Resposta:
    """Resposta HTTP falsa, para testar as falhas das fontes sem internet."""

    def __init__(self, texto):
        self.text, self.content = texto, texto.encode("latin-1")

    def raise_for_status(self):
        pass


def _espera_erro(funcao, trecho):
    try:
        funcao()
    except RuntimeError as erro:
        assert trecho in str(erro), str(erro)
    else:
        raise AssertionError("deveria ter levantado RuntimeError")


def test_iem_com_erro_nao_vai_para_o_cache():
    import tempfile
    from unittest import mock

    from metar_app import sources as fontes

    with tempfile.TemporaryDirectory() as pasta, \
            mock.patch.object(fontes.requests, "get", return_value=_Resposta("ERROR: estação inválida")), \
            mock.patch.object(fontes.time, "sleep"):
        _espera_erro(lambda: fontes.baixar_iem("SBGO", 2024, 2024, Path(pasta)), "não é o CSV esperado")
        assert not list(Path(pasta).iterdir())


def test_ogimet_sem_relatorios_avisa_em_vez_de_voltar_vazio():
    from unittest import mock

    from metar_app import sources as fontes

    with mock.patch.object(fontes.requests, "get", return_value=_Resposta("<html>Bad date argument</html>")), \
            mock.patch.object(fontes.time, "sleep"):
        _espera_erro(lambda: fontes.baixar_ogimet("SBGO", 2025, 10), "Bad date argument")


def test_linha_de_comando_recusa_icao_invalido():
    import subprocess

    raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    r = subprocess.run([sys.executable, "-m", "metar_app", "SBG", "2025", "2025"], cwd=raiz,
                       capture_output=True, text=True)
    assert r.returncode == 2 and "4 letras" in r.stderr
    r = subprocess.run([sys.executable, "-m", "metar_app", "SBGO", "2025", "2025", "--conferir", "2025-13"],
                       cwd=raiz, capture_output=True, text=True)
    assert r.returncode == 2 and "AAAA-MM" in r.stderr  # recusado antes de baixar qualquer coisa


if __name__ == "__main__":
    testes = [f for nome, f in sorted(globals().items()) if nome.startswith("test_")]
    for teste in testes:
        teste()
    print(f"{len(testes)} testes passaram")
