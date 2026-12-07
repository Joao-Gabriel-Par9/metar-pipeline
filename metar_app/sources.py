"""Coleta de METAR: IEM (fonte principal) e Ogimet (conferência)."""
import re
import time
from datetime import date
from pathlib import Path

import pandas as pd
import requests

IEM_URL = "https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py"
OGIMET_URL = "https://www.ogimet.com/display_metars2.php"
# O Ogimet só devolve os METAR para requisições com cara de navegador vindas do formulário.
NAVEGADOR = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/130 Safari/537.36",
    "Referer": "https://www.ogimet.com/metars.phtml.en",
}
PAUSA_S = 5  # espera entre requisições: os dois serviços são gratuitos


def baixar_iem(icao, ano_inicio, ano_fim, cache=Path("cache")):
    """Baixa um CSV por ano do IEM e guarda em cache.

    O ano corrente é sempre baixado de novo, porque ainda está incompleto.
    Devolve as colunas data_hora_utc, metar_bruto e fonte.
    """
    cache.mkdir(parents=True, exist_ok=True)
    partes = []
    for ano in range(ano_inicio, ano_fim + 1):
        arquivo = cache / f"iem_{icao}_{ano}.csv"
        if not arquivo.exists() or ano >= date.today().year:
            params = {
                "station": icao, "data": "metar", "tz": "Etc/UTC", "format": "onlycomma",
                "year1": ano, "month1": 1, "day1": 1, "year2": ano + 1, "month2": 1, "day2": 1,
                "latlon": "no", "missing": "M", "trace": "T", "direct": "no",
                "report_type": [3, 4],  # 3 = METAR de rotina, 4 = SPECI
            }
            resposta = requests.get(IEM_URL, params=params, timeout=180)
            resposta.raise_for_status()
            if not resposta.text.startswith("station,valid,metar"):  # erro do IEM não vai para o cache
                raise RuntimeError(f"O IEM respondeu algo que não é o CSV esperado para {icao}/{ano}: "
                                   f"{resposta.text[:200]!r}")
            arquivo.write_text(resposta.text, encoding="utf-8")
            time.sleep(PAUSA_S)
        partes.append(pd.read_csv(arquivo))
    df = pd.concat(partes, ignore_index=True)
    return pd.DataFrame({
        "data_hora_utc": pd.to_datetime(df["valid"]),
        "metar_bruto": df["metar"].astype(str).str.strip(),
        "fonte": "IEM",
    })


def extrair_ogimet(html, icao, ano, mes):
    """Tira os METAR/SPECI da página de resultado do Ogimet."""
    achados = re.findall(rf"((?:METAR|SPECI) (?:COR )?{icao} [^=<]*)=", html)
    linhas = []
    for metar in dict.fromkeys(re.sub(r"\s+", " ", a).strip() for a in achados):
        hora = re.search(r" (\d{2})(\d{2})(\d{2})Z", metar)
        if hora:
            quando = pd.Timestamp(ano, mes, int(hora[1]), int(hora[2]), int(hora[3]))
            linhas.append({"data_hora_utc": quando, "metar_bruto": metar, "fonte": "Ogimet"})
    return pd.DataFrame(linhas, columns=["data_hora_utc", "metar_bruto", "fonte"])


def baixar_ogimet(icao, ano, mes):
    """Baixa um mês de METAR/SPECI do Ogimet (uma requisição)."""
    ultimo_dia = (pd.Timestamp(ano, mes, 1) + pd.offsets.MonthEnd(0)).day
    params = {  # o Ogimet recusa ("Bad date argument") mês, dia e hora sem dois dígitos
        "lang": "en", "lugar": icao, "tipo": "SA", "ord": "REV", "nil": "SI", "fmt": "html",
        "ano": ano, "mes": f"{mes:02d}", "day": "01", "hora": "00",
        "anof": ano, "mesf": f"{mes:02d}", "dayf": f"{ultimo_dia:02d}", "horaf": "23", "minf": "59", "send": "send",
    }
    resposta = requests.get(OGIMET_URL, params=params, headers=NAVEGADOR, timeout=60)
    resposta.raise_for_status()
    time.sleep(PAUSA_S)
    html = resposta.content.decode("latin-1")
    df = extrair_ogimet(html, icao, ano, mes)
    if df.empty:  # sem isso, uma recusa do Ogimet viraria "tudo só no IEM" na conferência
        texto = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"<script.*?</script>", "", html, flags=re.S)))
        raise RuntimeError(f"O Ogimet não devolveu relatórios de {icao} em {ano}-{mes:02d}. "
                           f"Final da resposta: {texto.strip()[-150:]!r}")
    return df


def _normalizar(metar):
    texto = re.sub(r"\s+", " ", str(metar)).strip().rstrip("=").strip()
    return re.sub(r"^(METAR|SPECI) ", "", texto)


def comparar_fontes(iem, ogimet):
    """Lista cada relatório e diz se está nas duas fontes ou só em uma."""
    a = set(iem["metar_bruto"].map(_normalizar))
    b = set(ogimet["metar_bruto"].map(_normalizar))
    situacao = {m: "nas duas" if m in a and m in b else "só no IEM" if m in a else "só no Ogimet" for m in a | b}
    return pd.DataFrame(sorted(situacao.items()), columns=["metar", "situacao"])
