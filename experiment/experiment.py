"""Experimento da P2: a LLM decodifica METAR certo?

    python experiment/experiment.py preparar   # amostra de 200, gabarito independente, planilha de conferência
    python experiment/experiment.py llm        # roda os 3 prompts no Hermes (retoma de onde parou)
    python experiment/experiment.py avaliar    # acurácia por campo e exemplos de erro

Rode de dentro de metar-app/, depois de `python -m metar_app SBGO 2016 2025`.
"""
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from metar_app.decoder import TETO_VMC_FT, VIS_VMC_M, decodificar  # noqa: E402

PASTA = Path(__file__).resolve().parent
DATASET = PASTA.parent / "saida" / "SBGO_2016_2025.csv"  # gerado por você com o app
if not DATASET.exists():
    DATASET = PASTA.parent / "data" / "SBGO_2016_2025.csv"  # versão publicada no repositório
SEMENTE, POR_ESTRATO, LOTE = 42, 20, 20
CAMPOS = ["vento_dir", "vento_kt", "rajada_kt", "visibilidade_m", "tempo", "camada1_cob", "camada1_ft",
          "teto_ft", "temp_c", "orvalho_c", "qnh_hpa", "condicao_visual"]
# Hermes instalado em D: (NVIDIA NIM, modelo grátis); ajuste se a instalação mudar de lugar
HERMES = r"D:\hermes-home\installs\be1eb563a6665cb5\environments\0bc0821508324cb8b51c735e143e5cdd\venv\Scripts\hermes.exe"
HERMES_HOME = r"D:\hermes-home"

ESTRATOS = {
    "cavok": lambda d: d["cavok"] == True,  # noqa: E712
    "chuva": lambda d: d["chuva"] == True,  # noqa: E712
    "trovoada": lambda d: d["trovoada"] == True,  # noqa: E712
    "nevoeiro_ou_teto_baixo": lambda d: (d["nevoeiro"] == True) | (d["teto_ft"] < 1500),  # noqa: E712
    "speci": lambda d: d["tipo"] == "SPECI",
    "cor": lambda d: d["cor"] == True,  # noqa: E712
    "grupo_ausente": lambda d: d["temp_c"].isna() | d["metar_bruto"].str.contains("//"),
    "rajada": lambda d: d["rajada_kt"].notna(),
    "vento_variavel": lambda d: (d["vento_variavel"] == True) | d["vento_var_de"].notna(),  # noqa: E712
    "comum": lambda d: pd.Series(True, index=d.index),
}


# ---------- gabaritos ----------

def tempo_do_app(d):
    codigos = [d.get(f"tempo{i}") for i in (1, 2, 3)]
    return " ".join(c for c in codigos if isinstance(c, str)) or None


def gabarito_app(metar):
    d = decodificar(metar)
    return {**{c: d.get(c) for c in CAMPOS if c != "tempo"}, "tempo": tempo_do_app(d)}


def gabarito_python_metar(metar):
    """Mesmos campos pela biblioteca python-metar (sem IA, escrita por terceiros)."""
    from metar import Metar
    texto = re.sub(r"^(METAR|SPECI)\s+", "", metar)
    texto = re.sub(r"^COR\s+", "", texto)
    try:
        m = Metar.Metar(texto, strict=False)
    except Exception as erro:  # biblioteca recusou o relatório
        return {c: f"ERRO: {erro}"[:60] for c in CAMPOS}
    vis = m.vis.value("M") if m.vis else (9999 if "CAVOK" in texto else None)
    camadas = [(cob, h.value("FT") if h else None) for cob, h, _ in m.sky]
    tetos = [h for cob, h in camadas if cob in ("BKN", "OVC", "VV") and h is not None]
    tempo = " ".join("".join(p or "" for p in w) for w in m.weather) or None
    teto = min(tetos) if tetos else None
    d = {
        "vento_dir": m.wind_dir.value() if m.wind_dir else (0 if m.wind_speed and m.wind_speed.value() == 0 and "VRB" not in texto else None),
        "vento_kt": m.wind_speed.value("KT") if m.wind_speed else None,
        "rajada_kt": m.wind_gust.value("KT") if m.wind_gust else None,
        "visibilidade_m": min(vis, 9999) if vis is not None else None,
        "tempo": tempo,
        "camada1_cob": camadas[0][0] if camadas else None,
        "camada1_ft": camadas[0][1] if camadas else None,
        "teto_ft": teto,
        "temp_c": m.temp.value("C") if m.temp else None,
        "orvalho_c": m.dewpt.value("C") if m.dewpt else None,
        "qnh_hpa": m.press.value("HPA") if m.press else None,
    }
    if d["visibilidade_m"] is None:
        d["condicao_visual"] = None
    else:
        ok = (teto is None or teto >= TETO_VMC_FT) and d["visibilidade_m"] >= VIS_VMC_M
        d["condicao_visual"] = "VMC" if ok else "IMC"
    return d


def normalizar(v):
    """Põe 12, 12.0 e '12' no mesmo formato; vazio vira None; tempo é comparado sem ordem."""
    if v is None or (isinstance(v, float) and pd.isna(v)) or (isinstance(v, str) and v.strip().lower() in ("", "null", "none", "nan")):
        return None
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return int(round(v))
    texto = str(v).strip().upper()
    if re.fullmatch(r"-?\d+(\.\d+)?", texto):
        return int(round(float(texto)))
    return " ".join(sorted(texto.split()))


# ---------- preparar ----------

def preparar():
    df = pd.read_csv(DATASET, low_memory=False)
    # fora da amostra: relatórios corrompidos na fonte (ex.: "Q10 15") e fisicamente impossíveis
    df = df[df["nao_reconhecidos"].isna() & df["alerta_fisico"].isna()]
    escolhidos, usados = [], set()
    for nome, filtro in ESTRATOS.items():
        candidatos = df[filtro(df).fillna(False).astype(bool) & ~df.index.isin(usados)]
        amostra = candidatos.sample(min(POR_ESTRATO, len(candidatos)), random_state=SEMENTE)
        usados.update(amostra.index)
        escolhidos.append(amostra.assign(estrato=nome))
    amostra = pd.concat(escolhidos).reset_index(drop=True)
    amostra.insert(0, "id", range(1, len(amostra) + 1))
    amostra = amostra[["id", "estrato", "data_hora_utc", "metar_bruto"]]
    print(amostra["estrato"].value_counts().to_string())

    linhas = []
    for _, r in amostra.iterrows():
        app, ind = gabarito_app(r["metar_bruto"]), gabarito_python_metar(r["metar_bruto"])
        for c in CAMPOS:
            linhas.append({"id": r["id"], "campo": c, "app": app[c], "python_metar": ind[c],
                           "concordam": normalizar(app[c]) == normalizar(ind[c])})
    gab = pd.DataFrame(linhas)
    amostra.to_csv(PASTA / "sample_200.csv", index=False, encoding="utf-8-sig")
    gab.to_csv(PASTA / "ground_truth.csv", index=False, encoding="utf-8-sig")
    conc = gab.groupby("campo")["concordam"].mean().mul(100).round(1).reindex(CAMPOS)
    print("\nConcordância app x python-metar (%):\n" + conc.to_string())

    # 2 por estrato para o aluno conferir à mão contra o Anexo 3 da OACI
    manual = amostra.groupby("estrato", sort=False).head(2)
    tabela = []
    for _, r in manual.iterrows():
        app = gabarito_app(r["metar_bruto"])
        tabela.append({"id": r["id"], "metar_bruto": r["metar_bruto"], **app,
                       "confere_S_N": "", "observacao": ""})
    pd.DataFrame(tabela).to_excel(PASTA / "manual_check.xlsx", index=False)
    print(f"\nArquivos em {PASTA}")


# ---------- LLM ----------

CONVENCOES = f"""Chaves de cada objeto, nesta ordem:
- id: o número que vem antes do METAR
- vento_dir: direção em graus (inteiro); null se VRB; 0 se calmo (00000KT)
- vento_kt: velocidade em nós (inteiro); converta MPS para nós (x 1,944, arredondado)
- rajada_kt: rajada em nós (inteiro) ou null
- visibilidade_m: visibilidade predominante em metros (inteiro); 9999 para 10 km ou mais e para CAVOK
- tempo: códigos de tempo presente como aparecem no METAR, separados por espaço (ex.: "-TSRA BR"); null se não houver. Não inclua tempo recente (RE..)
- camada1_cob: cobertura da primeira camada de nuvem (FEW, SCT, BKN, OVC ou VV); null se não houver
- camada1_ft: altura dessa camada em pés (ex.: BKN008 = 800); null se não houver
- teto_ft: altura em pés da camada mais baixa BKN, OVC ou VV; null se não houver
- temp_c e orvalho_c: inteiros em °C (M = negativo); null se o grupo vier ausente (/////)
- qnh_hpa: inteiro em hPa (converta A de polegadas se aparecer)
- condicao_visual: "VMC" se (sem teto ou teto >= {TETO_VMC_FT} ft) e visibilidade >= {VIS_VMC_M} m; senão "IMC"
"""

EXEMPLOS = """Exemplos:
1 SBGO 151200Z 36005KT 9999 FEW040 30/12 Q1012
{"id": 1, "vento_dir": 360, "vento_kt": 5, "rajada_kt": null, "visibilidade_m": 9999, "tempo": null, "camada1_cob": "FEW", "camada1_ft": 4000, "teto_ft": null, "temp_c": 30, "orvalho_c": 12, "qnh_hpa": 1012, "condicao_visual": "VMC"}
2 SBXX 051000Z VRB03KT 0800 FG VV002 M01/M01 A2990
{"id": 2, "vento_dir": null, "vento_kt": 3, "rajada_kt": null, "visibilidade_m": 800, "tempo": "FG", "camada1_cob": "VV", "camada1_ft": 200, "teto_ft": 200, "temp_c": -1, "orvalho_c": -1, "qnh_hpa": 1012, "condicao_visual": "IMC"}
3 SBGO 221837Z 27015G28KT 230V310 6000 +TSRA SCT015 FEW030CB BKN040 ///// Q1009 RERA
{"id": 3, "vento_dir": 270, "vento_kt": 15, "rajada_kt": 28, "visibilidade_m": 6000, "tempo": "+TSRA", "camada1_cob": "SCT", "camada1_ft": 1500, "teto_ft": 4000, "temp_c": null, "orvalho_c": null, "qnh_hpa": 1009, "condicao_visual": "VMC"}
"""

PROMPTS = {
    "zero_shot": "Você é meteorologista aeronáutico. Decodifique cada METAR/SPECI abaixo.\n" + CONVENCOES
                 + "Responda APENAS com um array JSON, um objeto por METAR, na mesma ordem. Não use ferramentas.\n",
    "few_shot": "Você é meteorologista aeronáutico. Decodifique cada METAR/SPECI abaixo.\n" + CONVENCOES + EXEMPLOS
                + "Responda APENAS com um array JSON, um objeto por METAR, na mesma ordem. Não use ferramentas.\n",
    "few_shot_raciocinio": "Você é meteorologista aeronáutico. Decodifique cada METAR/SPECI abaixo.\n" + CONVENCOES + EXEMPLOS
                           + "Em cada objeto, coloque primeiro a chave \"raciocinio\" com a leitura grupo a grupo do METAR "
                             "(curta), e só depois as outras chaves. Responda APENAS com um array JSON, um objeto por METAR, "
                             "na mesma ordem. Não use ferramentas.\n",
}


def chamar_hermes(texto):
    env = {**os.environ, "HERMES_HOME": HERMES_HOME, "PYTHONIOENCODING": "utf-8"}
    r = subprocess.run([HERMES, "--ignore-rules", "-z", texto], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env=env, timeout=600)
    if r.returncode != 0 or not r.stdout.strip():
        raise RuntimeError(f"Hermes falhou ({r.returncode}): {r.stderr[-300:]}")
    return r.stdout


def llm():
    amostra = pd.read_csv(PASTA / "sample_200.csv")
    respostas = PASTA / "responses"
    respostas.mkdir(exist_ok=True)
    for nome, prompt in PROMPTS.items():
        for inicio in range(0, len(amostra), LOTE):
            destino = respostas / f"{nome}_{inicio // LOTE + 1:02d}.txt"
            if destino.exists():
                continue  # já rodado: o experimento pode ser retomado
            lote = amostra.iloc[inicio:inicio + LOTE]
            lista = "\n".join(f"{r.id} {r.metar_bruto}" for r in lote.itertuples())
            t = time.time()
            saida = chamar_hermes(prompt + "\nMETAR:\n" + lista)
            destino.write_text(f"# segundos: {time.time() - t:.1f}\n{saida}", encoding="utf-8")
            print(f"{destino.name}: {time.time() - t:.0f} s")


# ---------- avaliar ----------

def ler_resposta(arquivo):
    texto = arquivo.read_text(encoding="utf-8")
    segundos = float(re.match(r"# segundos: ([\d.]+)", texto).group(1))
    try:
        objetos = json.loads(texto[texto.find("["):texto.rfind("]") + 1])
        return {int(o["id"]): o for o in objetos if isinstance(o, dict) and "id" in o}, segundos, None
    except (ValueError, KeyError, TypeError):
        pass
    # JSON quebrado (falha de formato da LLM): recupera cada objeto {...} válido; se repetido, vale o último
    leitor, objetos, pos = json.JSONDecoder(strict=False), {}, texto.find("{")
    while pos != -1:
        try:
            o, fim = leitor.raw_decode(texto, pos)
            if isinstance(o, dict) and "id" in o:
                objetos[int(o["id"])] = o
            pos = texto.find("{", fim)
        except ValueError:
            pos = texto.find("{", pos + 1)
    return objetos, segundos, "JSON reparado" if objetos else "JSON ilegível"


def avaliar():
    amostra = pd.read_csv(PASTA / "sample_200.csv")
    gab = pd.read_csv(PASTA / "ground_truth.csv")
    linhas, tempos = [], []
    for nome in PROMPTS:
        llm_por_id = {}
        # [0-9][0-9]: sem isso, "few_shot_*" também pegaria os arquivos "few_shot_raciocinio_*"
        for arquivo in sorted((PASTA / "responses").glob(f"{nome}_[0-9][0-9].txt")):
            objetos, segundos, reparo = ler_resposta(arquivo)
            llm_por_id.update(objetos)
            tempos.append({"prompt": nome, "lote": arquivo.stem, "segundos": segundos, "objetos": len(objetos),
                           "reparo_json": reparo})
        for _, r in amostra.iterrows():
            app = gabarito_app(r["metar_bruto"])
            resposta = llm_por_id.get(int(r["id"]))
            for c in CAMPOS:
                valor = resposta.get(c) if resposta else "SEM RESPOSTA"
                linhas.append({"prompt": nome, "id": r["id"], "estrato": r["estrato"], "metar_bruto": r["metar_bruto"],
                               "campo": c, "gabarito": app[c], "llm": valor,
                               "acertou": resposta is not None and normalizar(app[c]) == normalizar(valor)})
    res = pd.DataFrame(linhas)
    # só conta onde os dois gabaritos (app e python-metar) concordam: evita punir a LLM por erro do gabarito
    consenso = gab[gab["concordam"]][["id", "campo"]]
    res_cons = res.merge(consenso, on=["id", "campo"])

    por_campo = res_cons.pivot_table(index="campo", columns="prompt", values="acertou", aggfunc="mean").mul(100).round(1)
    por_campo = por_campo.reindex(CAMPOS)[list(PROMPTS)]
    por_campo.loc["MÉDIA"] = res_cons.groupby("prompt")["acertou"].mean().mul(100).round(1)
    metar_inteiro = (res_cons.groupby(["prompt", "id"])["acertou"].all().groupby("prompt").mean().mul(100).round(1))
    por_estrato = res_cons.pivot_table(index="estrato", columns="prompt", values="acertou", aggfunc="mean").mul(100).round(1)
    tempo = pd.DataFrame(tempos).groupby("prompt").agg(segundos_total=("segundos", "sum"), objetos=("objetos", "sum"),
                                                        lotes_com_json_reparado=("reparo_json", "count"))
    pd.DataFrame(tempos).to_csv(PASTA / "batches.csv", index=False, encoding="utf-8-sig")

    erros = res[~res["acertou"]].groupby(["prompt", "campo"]).head(3)
    with pd.ExcelWriter(PASTA / "results.xlsx") as xl:
        por_campo.to_excel(xl, sheet_name="acuracia_por_campo")
        metar_inteiro.rename("metar_100pct_certo").to_frame().to_excel(xl, sheet_name="metar_inteiro")
        por_estrato.to_excel(xl, sheet_name="acuracia_por_estrato")
        tempo.to_excel(xl, sheet_name="tempo")
        erros.to_excel(xl, sheet_name="exemplos_de_erro", index=False)
        gab[~gab["concordam"]].to_excel(xl, sheet_name="gabaritos_discordam", index=False)
    res.to_csv(PASTA / "scored_responses.csv", index=False, encoding="utf-8-sig")
    print("Acurácia por campo (% , só onde os gabaritos concordam):\n" + por_campo.to_string())
    print("\nMETAR com todos os campos certos (%):\n" + metar_inteiro.to_string())
    print("\nPor estrato (%):\n" + por_estrato.to_string())
    print("\nTempo:\n" + tempo.to_string())


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    {"preparar": preparar, "llm": llm, "avaliar": avaliar}[sys.argv[1]]()
