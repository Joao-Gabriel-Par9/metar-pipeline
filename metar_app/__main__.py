"""Linha de comando: python -m metar_app SBGO 2016 2025 [--conferir 2025-10]"""
import argparse
import re
import sys
from pathlib import Path

import requests

from .sources import baixar_iem, baixar_ogimet, comparar_fontes
from .spreadsheet import exportar, montar_dataset


def main():
    sys.stdout.reconfigure(errors="replace")  # acentos não derrubam o programa em terminais sem UTF-8
    p = argparse.ArgumentParser(prog="metar_app", description="Coleta os METAR de um aeródromo e gera a planilha decodificada.")
    p.add_argument("icao", help="indicativo ICAO do aeródromo, ex.: SBGO")
    p.add_argument("ano_inicio", type=int)
    p.add_argument("ano_fim", type=int)
    p.add_argument("--saida", type=Path, default=Path("saida"), help="pasta dos arquivos gerados")
    p.add_argument("--cache", type=Path, default=Path("cache"), help="pasta dos downloads do IEM")
    p.add_argument("--conferir", metavar="AAAA-MM", help="mês para conferir o IEM contra o Ogimet")
    a = p.parse_args()

    icao = a.icao.upper()
    if not re.fullmatch(r"[A-Z]{4}", icao):
        p.error("o indicativo ICAO tem 4 letras, ex.: SBGO")
    if a.ano_inicio > a.ano_fim:
        p.error("ano_inicio deve ser menor ou igual a ano_fim")
    if a.conferir:
        formato_ok = re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", a.conferir)
        if not formato_ok or not a.ano_inicio <= int(a.conferir[:4]) <= a.ano_fim:
            p.error("--conferir deve ser AAAA-MM dentro do período pedido")

    try:
        executar(a, icao)
    except (requests.RequestException, RuntimeError) as erro:
        p.exit(1, f"Erro: {erro}\n")


def executar(a, icao):
    brutos = baixar_iem(icao, a.ano_inicio, a.ano_fim, a.cache)
    if brutos.empty:
        raise RuntimeError(f"o IEM não tem relatórios de {icao} entre {a.ano_inicio} e {a.ano_fim}")
    df = montar_dataset(brutos)
    arquivos = exportar(df, a.saida, f"{icao}_{a.ano_inicio}_{a.ano_fim}")
    print(f"{len(brutos)} relatórios baixados do IEM; {len(df)} no dataset após a limpeza.")
    print(f"{df['nao_reconhecidos'].notna().sum()} com grupos não reconhecidos; "
          f"{df['alerta_fisico'].notna().sum()} com alerta físico.")
    for tipo, caminho in arquivos.items():
        print(f"  {tipo}: {caminho}")

    if a.conferir:
        ano, mes = int(a.conferir[:4]), int(a.conferir[5:])
        ogimet = baixar_ogimet(icao, ano, mes)
        no_mes = brutos[(brutos["data_hora_utc"].dt.year == ano) & (brutos["data_hora_utc"].dt.month == mes)]
        comparacao = comparar_fontes(no_mes, ogimet)
        destino = a.saida / f"{icao}_{a.conferir}_iem_x_ogimet.csv"
        comparacao.to_csv(destino, index=False, encoding="utf-8-sig")
        print(f"Conferência de {a.conferir} com o Ogimet: {destino}")
        print(comparacao["situacao"].value_counts().to_string())


if __name__ == "__main__":
    main()
