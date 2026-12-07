"""Testes do decodificador com METAR reais de Goiânia (SBGO) e casos de borda.

Rode com `python -m pytest` ou, sem pytest, com `python tests/test_decoder.py`.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from metar_app.decoder import decodificar  # noqa: E402


def test_metar_com_chuva_e_teto_baixo():
    d = decodificar("METAR SBGO 201200Z 33012G25KT 4000 -RA BR BKN008 OVC030 21/19 Q1016 RERA=")
    assert (d["tipo"], d["icao"], d["dia"], d["hora_utc"]) == ("METAR", "SBGO", 20, "12:00")
    assert (d["vento_dir"], d["vento_kt"], d["rajada_kt"]) == (330, 12, 25)
    assert d["visibilidade_m"] == 4000
    assert (d["tempo1"], d["tempo2"], d["tempo3"]) == ("-RA", "BR", None)
    assert d["chuva"] and d["nevoa"] and not d["trovoada"]
    assert (d["camada1_cob"], d["camada1_ft"], d["camada2_cob"], d["camada2_ft"]) == ("BKN", 800, "OVC", 3000)
    assert d["teto_ft"] == 800
    assert (d["temp_c"], d["orvalho_c"], d["qnh_hpa"]) == (21, 19, 1016)
    assert d["tempo_recente"] == "RA"
    assert d["condicao_visual"] == "IMC"
    assert d["umidade_rel"] == 88
    assert d["nao_reconhecidos"] is None and d["alerta_fisico"] is None


def test_speci_do_iem_sem_prefixo_com_trovoada():
    # formato do IEM: sem "METAR"/"SPECI" no início
    d = decodificar("SBGO 182137Z 34012KT 320V020 9999 2500N -TSRA BKN019 SCT030 FEW045CB 24/21 Q1013")
    assert d["tipo"] == "SPECI"
    assert (d["vento_var_de"], d["vento_var_ate"]) == (320, 20)
    assert (d["visibilidade_m"], d["visibilidade_min_m"], d["visibilidade_min_dir"]) == (9999, 2500, "N")
    assert d["trovoada"] and d["chuva"]
    assert (d["camada3_cob"], d["camada3_ft"], d["camada3_tipo"]) == ("FEW", 4500, "CB")
    assert d["teto_ft"] == 1900
    assert d["condicao_visual"] == "VMC"


def test_cor_e_cavok():
    d = decodificar("COR SBGO 190400Z 02005KT CAVOK 22/21 Q1013")
    assert d["cor"] and d["cavok"]
    assert d["visibilidade_m"] == 9999 and d["teto_ft"] is None
    assert d["condicao_visual"] == "VMC"


def test_temperatura_negativa_polegadas_tendencia_e_rmk():
    d = decodificar("METAR SBXX 010000Z VRB02KT 9999 NSC M02/M05 A2992 NOSIG RMK TESTE")
    assert d["vento_variavel"] and d["vento_dir"] is None and d["vento_kt"] == 2
    assert (d["temp_c"], d["orvalho_c"]) == (-2, -5)
    assert d["qnh_hpa"] == 1013
    assert d["sem_nuvens"] == "NSC"
    assert (d["tendencia"], d["rmk"]) == ("NOSIG", "TESTE")


def test_windshear_rvr_e_vv():
    d = decodificar("METAR SBXX 051000Z 18004KT 0300 R11/0400 FG VV002 12/12 Q1018 WS R11")
    assert d["rvr"] == "R11/0400"
    assert d["nevoeiro"]
    assert (d["camada1_cob"], d["camada1_ft"], d["teto_ft"]) == ("VV", 200, 200)
    assert d["windshear"] == "WS R11"
    assert d["condicao_visual"] == "IMC"


def test_vagas_fixas_e_grupo_desconhecido():
    d = decodificar("METAR SBXX 051000Z 18004KT 9999 FEW010 SCT020 BKN030 BKN040 OVC050 25/20 Q1012 XYZ")
    assert d["camada4_cob"] == "BKN" and d["grupos_excedentes"] == "OVC050"
    assert d["nao_reconhecidos"] == "XYZ"


def test_temperatura_ausente_real_do_iem():
    # caso real de SBGO em 2025: grupo de temperatura enviado como /////
    d = decodificar("SBGO 281700Z 02006KT 9999 SCT040 FEW045TCU ///// Q1015")
    assert d["temp_c"] is None and d["umidade_rel"] is None
    assert d["nao_reconhecidos"] is None and d["qnh_hpa"] == 1015
    # casos reais de SBGO 2016-2025: pressão e vento ausentes
    d = decodificar("SBGO 110300Z /////KT CAVOK ///// Q////")
    assert d["nao_reconhecidos"] is None and d["vento_kt"] is None and d["qnh_hpa"] is None


def test_grupos_partidos_na_fonte():
    # casos reais de SBGO 2017-2019: o IEM traz grupos partidos por espaço
    d = decodificar("SBGO 281700Z 07008KT 010V110 9999 VCSH SCT040 FEW045TCU 31/10 Q 1016")
    assert d["visibilidade_m"] == 9999 and d["condicao_visual"] == "VMC"  # antes: 1016 m e IMC falso
    assert d["qnh_hpa"] == 1016 and d["grupos_reparados"] == "Q 1016 → Q1016"
    d = decodificar("SBGO 151800Z 16008KT 9999 -RA SCT030 2 6/20 Q1 011 R ETS")
    assert (d["temp_c"], d["orvalho_c"], d["qnh_hpa"], d["tempo_recente"]) == (26, 20, 1011, "TS")
    assert d["nao_reconhecidos"] is None
    d = decodificar("SBGO 181700Z 09009KT 9999 FEW025 B KN100 BKN10 0 23/21 Q1016")
    assert (d["camada2_cob"], d["camada2_ft"], d["camada3_ft"]) == ("BKN", 10000, 10000)
    # erro de digitação da fonte: não adivinha, continua marcado
    d = decodificar("SBGO 091400Z 11009KT 9999 SCT025 25/18 Q10204")
    assert d["qnh_hpa"] is None and d["nao_reconhecidos"] == "Q10204" and d["grupos_reparados"] is None


def test_orvalho_ausente():
    d = decodificar("SBGO 011000Z VRB01KT 9999 FEW035 BKN100 24/// Q1018")
    assert (d["temp_c"], d["orvalho_c"], d["nao_reconhecidos"]) == (24, None, None)


def test_vento_em_metros_por_segundo():
    d = decodificar("METAR UUEE 051000Z 18005G10MPS 9999 FEW030 05/01 Q1012")
    assert (d["vento_kt"], d["rajada_kt"]) == (10, 19)


def test_alerta_fisico():
    d = decodificar("METAR SBXX 051000Z 18004KT 9999 FEW010 20/25 Q0850")
    assert "orvalho acima da temperatura" in d["alerta_fisico"]
    assert "QNH fora" in d["alerta_fisico"]


if __name__ == "__main__":
    testes = [f for nome, f in sorted(globals().items()) if nome.startswith("test_")]
    for teste in testes:
        teste()
    print(f"{len(testes)} testes passaram")
