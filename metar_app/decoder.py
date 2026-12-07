"""Decodificador de METAR: separa cada grupo do código em uma coluna.

É determinístico e não usa IA: serve de referência para conferir o que a IA disser.
"""
import math
import re

VERSAO = "0.2.0"
MAX_CAMADAS = 4  # vagas fixas de nuvens na planilha
MAX_TEMPO = 3    # vagas fixas de tempo presente
# shortcut: limites de condições visuais a confirmar na ICA 100-12; ajuste aqui se mudarem.
TETO_VMC_FT = 1500
VIS_VMC_M = 5000

TENDENCIAS = {"NOSIG", "BECMG", "TEMPO"}
SEM_NUVEM = {"NSC", "NCD", "SKC", "CLR"}
RE_HORA = re.compile(r"^(\d{2})(\d{2})(\d{2})Z$")
RE_VENTO = re.compile(r"^(\d{3}|VRB)(\d{2,3})(?:G(\d{2,3}))?(KT|MPS)$")
RE_VARIACAO = re.compile(r"^(\d{3})V(\d{3})$")
RE_VIS = re.compile(r"^(\d{4})$")
RE_VIS_DIR = re.compile(r"^(\d{4})(N|NE|E|SE|S|SW|W|NW)$")
RE_RVR = re.compile(r"^R\d{2}[LCR]?/")
RE_PISTA = re.compile(r"^R\d{2}[LCR]?$")
RE_NUVEM = re.compile(r"^(FEW|SCT|BKN|OVC)(\d{3}|///)(CB|TCU|///)?$")
RE_VV = re.compile(r"^VV(\d{3}|///)$")
RE_TEMP = re.compile(r"^(M?\d{2})/(M?\d{2}|//)$")  # 24/// = orvalho ausente
RE_QNH = re.compile(r"^([QA])(\d{4})$")
RE_TEMPO = re.compile(
    r"^(?:[-+]|VC)?(?:MI|BC|PR|DR|BL|SH|TS|FZ)?"
    r"(?:DZ|RA|SN|SG|PL|GR|GS|UP|BR|FG|FU|VA|DU|SA|HZ|PO|SQ|FC|SS|DS)*$"
)

COLUNAS = {
    "tipo": "METAR ou SPECI (sem prefixo na fonte, SPECI = minuto diferente de 00)",
    "icao": "Indicativo do aeródromo",
    "dia": "Dia do mês do relatório (grupo DDHHMMZ)",
    "hora_utc": "Hora e minuto UTC do relatório (HH:MM)",
    "cor": "Relatório corrigido (COR)",
    "auto": "Relatório automático (AUTO)",
    "nil": "Relatório ausente (NIL)",
    "vento_dir": "Direção do vento, graus verdadeiros (vazio se variável)",
    "vento_variavel": "Direção variável (VRB)",
    "vento_kt": "Velocidade do vento, nós",
    "rajada_kt": "Rajada, nós",
    "vento_var_de": "Início do setor de variação da direção, graus",
    "vento_var_ate": "Fim do setor de variação da direção, graus",
    "cavok": "CAVOK: visibilidade de 10 km ou mais, sem nuvem significativa e sem tempo significativo",
    "visibilidade_m": "Visibilidade predominante, metros (9999 = 10 km ou mais)",
    "visibilidade_min_m": "Visibilidade mínima, metros",
    "visibilidade_min_dir": "Direção da visibilidade mínima",
    "rvr": "Alcance visual na pista (grupos R..), texto",
    **{f"tempo{n}": f"Tempo presente, grupo {n} (ex.: -RA, TSRA, BR)" for n in range(1, MAX_TEMPO + 1)},
    "chuva": "Há precipitação no tempo presente (DZ, RA, SN, GR, GS...)",
    "trovoada": "Há trovoada (TS) no tempo presente",
    "nevoeiro": "Há nevoeiro (FG) no tempo presente",
    "nevoa": "Há névoa úmida (BR) ou seca (HZ) no tempo presente",
    **{
        chave: texto
        for n in range(1, MAX_CAMADAS + 1)
        for chave, texto in (
            (f"camada{n}_cob", f"Cobertura da camada {n} (FEW, SCT, BKN, OVC ou VV)"),
            (f"camada{n}_ft", f"Altura da base da camada {n}, pés"),
            (f"camada{n}_tipo", f"Nuvem convectiva da camada {n} (CB ou TCU)"),
        )
    },
    "sem_nuvens": "Código de ausência de nuvens (NSC, NCD, SKC, CLR)",
    "temp_c": "Temperatura, °C (vazio se o grupo vier como /////)",
    "orvalho_c": "Ponto de orvalho, °C",
    "qnh_hpa": "Pressão QNH, hPa (grupo A, em polegadas, convertido)",
    "tempo_recente": "Tempo recente (grupos RE), sem o prefixo RE",
    "windshear": "Cortante do vento (grupo WS), texto",
    "tendencia": "Previsão de tendência (NOSIG, BECMG, TEMPO), texto",
    "rmk": "Observações (RMK), texto",
    "teto_ft": "Teto: base da primeira camada BKN, OVC ou VV, pés (vazio = sem teto)",
    "umidade_rel": "Umidade relativa calculada de temp_c e orvalho_c, %",
    "condicao_visual": f"VMC se teto ≥ {TETO_VMC_FT} ft e visibilidade ≥ {VIS_VMC_M} m, senão IMC "
                       "(limites a confirmar na ICA 100-12)",
    "grupos_excedentes": "Grupos de nuvem ou de tempo além das vagas fixas",
    "nao_reconhecidos": "Grupos que o decodificador não reconheceu",
    "grupos_reparados": "Grupos partidos por espaço na fonte e unidos pelo decodificador (ex.: Q10 15 → Q1015)",
    "alerta_fisico": "Valores fisicamente suspeitos",
    "versao_decodificador": "Versão do decodificador",
}


def _num(s):
    """'M05' -> -5 (M = menos)."""
    return -int(s[1:]) if s.startswith("M") else int(s)


def _umidade(t, td):
    """Umidade relativa pela fórmula de Magnus."""
    if t is None or td is None:
        return None
    return round(100 * math.exp(17.625 * td / (243.04 + td)) / math.exp(17.625 * t / (243.04 + t)))


def _reconhecido(t):
    """True se o token sozinho já é um grupo que o laço de decodificar() entende."""
    return (t in ("COR", "AUTO", "NIL", "CAVOK", "WS") or t in SEM_NUVEM
            or any(p.match(t) for p in (RE_VENTO, RE_VARIACAO, RE_VIS, RE_VIS_DIR, RE_RVR, RE_NUVEM,
                                        RE_VV, RE_TEMP, RE_QNH))
            or (t.startswith("RE") and len(t) > 2 and RE_TEMPO.match(t[2:]))
            or set(t) == {"/"} or re.fullmatch(r"[QA]/{4}|/{5}(KT|MPS)", t) is not None
            or RE_TEMPO.match(t) is not None)


def _reparar(tokens):
    """Une grupos partidos por espaço na fonte (Q10 15, R ETS, 2 6/20, B KN100).

    Só une quando o 1º pedaço sozinho não é grupo válido e a união é exatamente um grupo de
    pressão, temperatura/orvalho, nuvem ou tempo recente: nada é adivinhado.
    """
    saida, reparos, k = [], [], 0
    while k < len(tokens):
        a = tokens[k]
        if k + 1 < len(tokens) and not _reconhecido(a):
            junto = a + tokens[k + 1]
            if RE_QNH.match(junto) or RE_TEMP.match(junto) or RE_NUVEM.match(junto) or (
                    junto.startswith("RE") and len(junto) > 2 and RE_TEMPO.match(junto[2:])):
                saida.append(junto)
                reparos.append(f"{a} {tokens[k + 1]} → {junto}")
                k += 2
                continue
        saida.append(a)
        k += 1
    return saida, reparos


def decodificar(metar):
    """Recebe o texto de um METAR/SPECI e devolve um dicionário com as colunas de COLUNAS."""
    d = dict.fromkeys(COLUNAS)
    d.update(cor=False, auto=False, nil=False, cavok=False, versao_decodificador=VERSAO)
    tokens = re.sub(r"\s+", " ", str(metar)).strip().rstrip("=").split()

    if "RMK" in tokens:
        i = tokens.index("RMK")
        d["rmk"] = " ".join(tokens[i + 1:]) or None
        tokens = tokens[:i]
    i = next((k for k, t in enumerate(tokens) if t in TENDENCIAS), None)
    if i is not None:
        d["tendencia"] = " ".join(tokens[i:])
        tokens = tokens[:i]

    while tokens and tokens[0] in ("METAR", "SPECI", "COR"):
        t = tokens.pop(0)
        if t == "COR":
            d["cor"] = True
        else:
            d["tipo"] = t
    if tokens and re.fullmatch(r"[A-Z]{4}", tokens[0]):
        d["icao"] = tokens.pop(0)
    if tokens and (m := RE_HORA.match(tokens[0])):
        tokens.pop(0)
        d["dia"], d["hora_utc"] = int(m[1]), f"{m[2]}:{m[3]}"
        if d["tipo"] is None:  # no Brasil o METAR sai na hora cheia; fora dela é SPECI
            d["tipo"] = "METAR" if m[3] == "00" else "SPECI"

    tokens, reparos = _reparar(tokens)
    d["grupos_reparados"] = "; ".join(reparos) or None
    camadas, tempos, recentes, rvr, desconhecidos = [], [], [], [], []
    k = 0
    while k < len(tokens):
        t = tokens[k]
        k += 1
        if t in ("COR", "AUTO", "NIL"):
            d[t.lower()] = True
        elif m := RE_VENTO.match(t):
            fator = 1.94384 if m[4] == "MPS" else 1
            d["vento_variavel"] = m[1] == "VRB"
            d["vento_dir"] = None if m[1] == "VRB" else int(m[1])
            d["vento_kt"] = round(int(m[2]) * fator)
            d["rajada_kt"] = round(int(m[3]) * fator) if m[3] else None
        elif m := RE_VARIACAO.match(t):
            d["vento_var_de"], d["vento_var_ate"] = int(m[1]), int(m[2])
        elif t == "CAVOK":
            d["cavok"], d["visibilidade_m"] = True, 9999
        elif m := RE_VIS.match(t):
            d["visibilidade_m"] = int(m[1])
        elif m := RE_VIS_DIR.match(t):
            d["visibilidade_min_m"], d["visibilidade_min_dir"] = int(m[1]), m[2]
        elif RE_RVR.match(t):
            rvr.append(t)
        elif m := RE_NUVEM.match(t):
            altura = None if m[2] == "///" else int(m[2]) * 100
            camadas.append((t, m[1], altura, m[3] if m[3] in ("CB", "TCU") else None))
        elif m := RE_VV.match(t):
            camadas.append((t, "VV", None if m[1] == "///" else int(m[1]) * 100, None))
        elif t in SEM_NUVEM:
            d["sem_nuvens"] = t
        elif m := RE_TEMP.match(t):
            d["temp_c"] = _num(m[1])
            d["orvalho_c"] = None if m[2] == "//" else _num(m[2])
        elif m := RE_QNH.match(t):
            d["qnh_hpa"] = int(m[2]) if m[1] == "Q" else round(int(m[2]) / 100 * 33.8639)
        elif t.startswith("RE") and len(t) > 2 and RE_TEMPO.match(t[2:]):
            recentes.append(t[2:])
        elif t == "WS":  # WS R11, WS ALL RWY
            partes = [t]
            while k < len(tokens) and (tokens[k] in ("ALL", "RWY") or RE_PISTA.match(tokens[k])):
                partes.append(tokens[k])
                k += 1
            d["windshear"] = " ".join(partes)
        elif set(t) == {"/"} or re.fullmatch(r"[QA]/{4}|/{5}(KT|MPS)", t):
            pass  # grupo enviado sem dado (ex.: ///// = temperatura, Q//// = pressão); a coluna fica vazia
        elif RE_TEMPO.match(t):
            tempos.append(t)
        else:
            desconhecidos.append(t)

    for n, (_, cob, altura, tipo) in enumerate(camadas[:MAX_CAMADAS], 1):
        d[f"camada{n}_cob"], d[f"camada{n}_ft"], d[f"camada{n}_tipo"] = cob, altura, tipo
    for n, t in enumerate(tempos[:MAX_TEMPO], 1):
        d[f"tempo{n}"] = t
    d["grupos_excedentes"] = " ".join([c[0] for c in camadas[MAX_CAMADAS:]] + tempos[MAX_TEMPO:]) or None
    d["rvr"] = " ".join(rvr) or None
    d["tempo_recente"] = " ".join(recentes) or None
    d["nao_reconhecidos"] = " ".join(desconhecidos) or None

    fenomenos = " ".join(tempos)
    d["chuva"] = bool(re.search(r"DZ|RA|SN|SG|PL|GR|GS|UP", fenomenos))
    d["trovoada"] = "TS" in fenomenos
    d["nevoeiro"] = "FG" in fenomenos
    d["nevoa"] = bool(re.search(r"BR|HZ", fenomenos))

    tetos = [alt for _, cob, alt, _ in camadas if cob in ("BKN", "OVC", "VV") and alt is not None]
    d["teto_ft"] = min(tetos) if tetos else None
    d["umidade_rel"] = _umidade(d["temp_c"], d["orvalho_c"])
    if d["visibilidade_m"] is not None:
        teto_ok = d["teto_ft"] is None or d["teto_ft"] >= TETO_VMC_FT
        d["condicao_visual"] = "VMC" if teto_ok and d["visibilidade_m"] >= VIS_VMC_M else "IMC"

    alertas = []
    if d["temp_c"] is not None and d["orvalho_c"] is not None and d["orvalho_c"] > d["temp_c"]:
        alertas.append("orvalho acima da temperatura")
    if d["vento_kt"] is not None and d["vento_kt"] > 150:
        alertas.append("vento acima de 150 kt")
    if d["qnh_hpa"] is not None and not 900 <= d["qnh_hpa"] <= 1060:
        alertas.append("QNH fora de 900-1060 hPa")
    if d["icao"] is None or d["hora_utc"] is None:
        alertas.append("sem indicativo ou sem horário")
    d["alerta_fisico"] = "; ".join(alertas) or None
    return d
