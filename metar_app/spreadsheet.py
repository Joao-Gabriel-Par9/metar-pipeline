"""Montagem do dataset decodificado, limpeza e exportação."""
from pathlib import Path

import numpy as np
import pandas as pd

from .decoder import COLUNAS, decodificar

COLUNAS_FONTE = {
    "data_hora_utc": "Data e hora do relatório, UTC (da fonte)",
    "hora_local": "Data e hora em Brasília (America/Sao_Paulo)",
    "fonte": "Fonte do relatório (IEM ou Ogimet)",
    "metar_bruto": "Texto original do relatório",
}


def montar_dataset(brutos):
    """Decodifica cada relatório, tira duplicatas e deixa só a versão corrigida (COR) de cada horário."""
    decodificado = pd.DataFrame([decodificar(m) for m in brutos["metar_bruto"]], index=brutos.index)
    df = pd.concat([brutos[["data_hora_utc", "fonte", "metar_bruto"]], decodificado], axis=1)
    df = df.drop_duplicates(subset=["data_hora_utc", "metar_bruto"])
    df = (df.sort_values(["data_hora_utc", "cor"])
            .drop_duplicates(subset=["icao", "data_hora_utc", "tipo"], keep="last"))
    df["hora_local"] = (df["data_hora_utc"].dt.tz_localize("UTC")
                        .dt.tz_convert("America/Sao_Paulo").dt.tz_localize(None))
    return df[[*COLUNAS_FONTE, *COLUNAS]].reset_index(drop=True)


def cobertura_mensal(df):
    """Quantas horas de cada mês têm METAR de rotina (mapa de lacunas)."""
    rotina = df[df["tipo"] == "METAR"]
    horas = rotina["data_hora_utc"].dt.floor("h")
    por_mes = horas.groupby(horas.dt.to_period("M")).nunique()
    meses = pd.period_range(df["data_hora_utc"].min(), df["data_hora_utc"].max(), freq="M")
    tabela = pd.DataFrame({"horas_com_metar": por_mes.reindex(meses, fill_value=0)})
    tabela["horas_no_mes"] = meses.days_in_month * 24
    tabela["cobertura_pct"] = (tabela["horas_com_metar"] / tabela["horas_no_mes"] * 100).round(1)
    return tabela.rename_axis("mes").reset_index().astype({"mes": str})


def formato_longo(df):
    """Uma linha por grupo preenchido, para análise em outras ferramentas."""
    grupos = [c for c in COLUNAS if c != "versao_decodificador"]
    longo = df.melt(id_vars=["data_hora_utc"], value_vars=grupos, var_name="grupo", value_name="valor")
    falso = longo["valor"].map(lambda v: isinstance(v, (bool, np.bool_)) and not v)  # "não há" não é dado
    return longo[longo["valor"].notna() & ~falso]


def exportar(df, pasta, nome):
    """Grava a planilha Excel, o CSV completo e o CSV em formato longo."""
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    dicionario = pd.DataFrame([*COLUNAS_FONTE.items(), *COLUNAS.items()], columns=["coluna", "descricao"])
    arquivos = {"xlsx": pasta / f"{nome}.xlsx", "csv": pasta / f"{nome}.csv", "longo": pasta / f"{nome}_longo.csv"}
    # shortcut: o Excel aceita até ~1 milhão de linhas por aba; acima disso, use só os CSV.
    with pd.ExcelWriter(arquivos["xlsx"]) as planilha:
        df.to_excel(planilha, sheet_name="decodificado", index=False)
        cobertura_mensal(df).to_excel(planilha, sheet_name="cobertura_mensal", index=False)
        dicionario.to_excel(planilha, sheet_name="dicionario", index=False)
    df.to_csv(arquivos["csv"], index=False, encoding="utf-8-sig")
    formato_longo(df).to_csv(arquivos["longo"], index=False, encoding="utf-8-sig")
    return arquivos
