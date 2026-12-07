> **Nomes de arquivo:** este registro foi escrito antes da renomeação para inglês. Correspondência: `amostra_200.csv` = `sample_200.csv`, `gabaritos.csv` = `ground_truth.csv`, `respostas/` = `responses/`, `respostas_avaliadas.csv` = `scored_responses.csv`, `lotes.csv` = `batches.csv`, `resultados.xlsx` = `results.xlsx`, `experimento/` = `experiment/`.

# Parecer de revisao independente - experimento de decodificacao de METAR com LLM

**Revisor:** Hermes Agent (revisao independente).  
**Objeto:** arquivo `conclusoes_para_validar.md` e respectivos CSVs da pasta
`experiment/`.  
**Regra de acerto adotada (do pesquisador):** somente os pares (id, campo) em que
app e python-metar concordam são avaliados; numeros como inteiros; textos sem
maiusculas/minusculas e sem ordem de palavras; vazio = null.

---

## 1. Recontagem independente (C1, C2, C4, C6)

O código abaixo foi executado diretamente sobre `amostra_200.csv`,
`gabaritos.csv`, `respostas_avaliadas.csv` e `lotes.csv`, sem confiar na coluna
`acertou` (que conferi depois: 0 conflitos com minha recontagem).

```python
import csv, re
from collections import Counter, defaultdict

ROOT = "experiment"

def read_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))

gabs   = read_csv(ROOT + "/gabaritos.csv")
av     = read_csv(ROOT + "/respostas_avaliadas.csv")
lotes  = read_csv(ROOT + "/lotes.csv")
# consenso: pares (id, campo) onde app e python-metar concordam
consenso = {(g["id"], g["campo"]) for g in gabs if g["concordam"] == "True"}

def normalizar(v):
    if v is None or (isinstance(v, str) and v.strip().lower() in ("", "null", "none", "nan")):
        return None
    if isinstance(v, (int, float)):
        return int(round(v))
    t = str(v).strip().upper()
    if re.fullmatch(r"-?\d+(\.\d+)?", t):
        return int(round(float(t)))
    return " ".join(sorted(t.split()))

# apenas pares do consenso
rows = [r for r in av if (r["id"], r["campo"]) in consenso]
PROMPTS = ["zero_shot", "few_shot", "few_shot_raciocinio"]

def acerto(rs):
    return 100 * sum(1 for r in rs if normalizar(r["gabarito"]) == normalizar(r["llm"])) / len(rs)

print("=== C1: acuracia media por campo ===")
for p in PROMPTS:
    rs = [r for r in rows if r["prompt"] == p]
    print(p, f"{acerto(rs):.1f}%  (n={len(rs)})")

print("=== C2: METAR 100% correto ===")
for p in PROMPTS:
    rs = [r for r in rows if r["prompt"] == p]
    por_id = defaultdict(list)
    for r in rs:
        por_id[r["id"]].append(r)
    todos = sum(1 for x in por_id.values()
                if all(normalizar(r["gabarito"]) == normalizar(r["llm"]) for r in x))
    print(p, f"{100 * todos / len(por_id):.1f}%  ({todos}/{len(por_id)})")

print("=== C4: erros por lote (20 ids por lote) ===")
for p in PROMPTS:
    rs = [r for r in rows if r["prompt"] == p and normalizar(r["gabarito"]) != normalizar(r["llm"])]
    c = Counter((int(r["id"]) - 1) // 20 + 1 for r in rs)
    print(p, "total", len(rs), dict(sorted(c.items())))

print("=== C6: tempo e reparos ===")
for p in PROMPTS:
    sub = [l for l in lotes if l["prompt"] == p]
    print(p, f"tempo={sum(float(l['segundos']) for l in sub)/60:.1f} min",
          "reparos=", sum(1 for l in sub if l["reparo_json"]))
```

Resultados obtidos por mim (reproduzidos na planilha `resultados.xlsx` do pesquisador):

| Item | zero_shot | few_shot | few_shot + raciocínio | Afirmação |
|------|-----------|----------|-----------------------|-----------|
| C1 acurácia campos | 99,9% (2363/2365) | 98,4% (2327/2365) | 99,1% (2344/2365) | batem |
| C2 METAR 100% correto | 99,5% (198/199) | 89,9% (179/199) | 94,5% (188/199) | batem |
| C6 lotes com JSON reparado | 0/10 | 0/10 | 3/10 (_03, _04, _05) | bate |
| C7 tempo total por prompt | 12,3 min | 14,4 min | 17,5 min | dentro de "12 a 18 min" |

A coluna `acertou` original confere com minha recontagem: **0 conflitos** em 7095 linhas do consenso.

---

## 2. Conferencia de 10 linhas sorteadas contra os .txt brutos e o METAR bruto

Sorteio (seed 7) de 10 linhas de `respostas_avaliadas.csv` (diversos prompts, campos e ids).
Cada uma foi re-lida do arquivo bruto em `respostas/<prompt>_<lote>.txt` (reparsei o JSON,
incluindo o modo de recuperacao de JSON quebrado) e comparada com o valor da LLM na CSV:
**10/10 batem** (exemplo: id 23 vento_dir = 110 nos dois; id 163 teto_ft = null/CAVOK nos dois).

Depois verifiquei se o **gabarito** está certo pela norma METAR, decodificando os mesmos 10
METARs com `python-metar` 1.11.0 (python 3.12) de forma independente do app do pesquisador.
Todas as coincidem com o gabarito. Duas notas de leitura da norma:

- `SBGO ... SCT021 BKN100 ...`: `BKN100` = 100 centenas de pes = **10.000 ft** (e nao 1.000 ft);
  o app e o python-metar leem 10.000 ft, certo.
- `CAVOK`: teto e visibilidade nulos no gabarito, correto.

Exemplos da amostra conferidos:
- id 23: `SBGO 300400Z ... OVC080 ...` -> teto 8000 ft (8 centenas x 100), vento 110, -RA. Gabarito ok.
- id 103: `COR SBGO 190300Z ... SCT004 OVC100 ...` -> camada1 400 ft, teto 10.000 ft, VMC. Gabarito ok.

Conclusao do passo 2: a gravacao da CSV e fiel aos .txt brutos e o gabarito segue a norma METAR
na amostra conferida.

---

## 3. C3: os erros de teto sao mesmo um fator 10?

Total de erros no consenso: **61** (de 7095 pares avaliados).

- `teto_ft`: **31 erros (51%)**, e em **todos os 31** o valor da LLM e exatamente
  **gabarito / 10** (razão 0,1 exa). Exemplos: OVC080 -> LLM disse 800 ft (gabarito 8000);
  BKN100 -> 1000 ft (gabarito 10.000); OVC100 -> 1000 ft (gabarito 10.000).
  O fator 10 esta **confirmado**.
- `condicao_visual`: **29 erros**. Como essa condicao e derivada do teto
  (VMC se teto >= 1500 ft e visibilidade >= 5000 m), esses erros sao, na pratica, o
  mesmo erro raiz do teto contado duas vezes. Juntos, teto_ft + condicao_visual =
  **60 de 61 erros (98%)**.
- Excecao: 1 erro de `vento_dir` (few_shot, id 20, METAR `02005KT`: gabarito 20,
  LLM leu 2 — omitiu o zero final). Nao e teto.

Veredito C3: o mecanismo (fator 10) e real, mas "quase todos os erros estao no teto"
sozinho exagera: teto_ft e 51% dos erros; sobe para 98% somente somando a
condicao visual derivada, que nao e um campo independente.

---

## 4. Vereditos C1-C8

| Afirmação | Veredito | Motivo (uma frase) |
|-----------|----------|--------------------|
| C1. Campos corretos: ZS 99,9%, FS 98,4%, FSR 99,1% | SUSTENTADA | Minha recontagem reproduz exatamente 99,9 / 98,4 / 99,1. |
| C2. METAR 100% correto: ZS 99,5%, FS 89,9%, FSR 94,5% | SUSTENTADA | Reproduzo 198/199, 179/199, 188/199. |
| C3. Erros quase todos no teto, fator 10 (OVC080 -> 800 ft) | PARCIAL | Fator 10 confirmado em 31/31 erros de teto_ft, mas teto_ft e apenas 51% dos erros; 98% so contando a condicao visual derivada, e ha um erro de vento_dir (020 lido como 2). |
| C4. Erros concentram-se nos lotes ids 21-40 e 101-120 | PARCIAL | Erros concentram em poucos lotes mesmo, mas o padrao citado vale para few_shot (21 erros no lote 2, 16 no lote 6); no raciocinio todos os 21 estao no lote 2 e no zero-shot os 2 tambem estao no lote 2. |
| C5. Few-shot e raciocínio nao melhoraram; pioram vs zero-shot | SUSTENTADA | 98,4% e 99,1% ficam abaixo de 99,9% do zero-shot (e few-shot cai de 99,5% para 89,9% em METAR inteiro). |
| C6. Raciocínio: 3 de 10 lotes com JSON quebrado reparado | SUSTENTADA | Confirmado em lotes.csv (_03, _04, _05) e por reparse dos arquivos brutos. |
| C7. 12-18 min por prompt; app processa 89 mil METAR e acerta 100% | PARCIAL | Tempo confirmado (12,3 / 14,4 / 17,5 min); o resto e afirmativa sobre o app, fora deste experimento, e "100% por definicao" e tautologico. |
| C8. Tese: IA foi mais util para construir o decodificador do que para sê-lo | NAO SUSTENTADA | Tese/subjetiva; nao e resultado mensuravel deste experimento, e os dados mostram a LLM como decodificador com 99%+ de acerto de campos. |

**Sobregeneralizacoes a apontar:** tudo vem de **uma estação** (SBGO), **uma execucao** de cada prompt (sem repeticao nem intervalo de confianca), **um modelo** (NVIDIA NIM/Hermes, temperatura nao reportada) e **199 METAR** (janela 2016-2025, estratos de 20). Nao se pode afirmar que o resultado vale para outros aerodromos, modelos ouexecucoes.

---

## 5. Outras limitacoes e erros de metodo

1. **Gabarito por consenso de duas fontes que podem errar juntas.** 23 pares (id, campo)
   foram descartados por discordancia app x python-metar; quando concordam, o par entra no
   consenso mesmo que ambos estejam equivocados. Minha conferencia de 10 METARs nao encontrou
   problema, mas nao e prova de ausencia.
2. **Contagem duplicada do mesmo erro raiz.** teto_ft e condicao_visual sao contados como
   campos independentes, embora 29 dos 31 erros de teto gerem o erro de condicao_visual
   associado (60 de 61 erros vêm dessa mesma raiz).
3. **Campo "tempo" ignora ordem de palavras.** "TS VCSH" e "VCSH TS" contam como iguais,
   mascarando erro de sequenciamento de codigos meteorologicos.
4. **Vazio = null beneficia a LLM em campos nulos.** Gabarito nulo (ex.: teto em CAVOK) é
   acerto automatico se a LLM omitir o campo; nao prova leitura correta de METAR com nuvens.
5. **Uma execucao cada, sem estatistica.** Tempos e acuracias sao de um unico rodado;
   com n=199, a margem de erro de uma proporcao e da ordem de +-2,2 pp a 95% — diferencas
   pequenas (ex.: 99,1 vs 99,9) nao sao testadas.
6. **Lotes com 19 objetos.** zero_shot_10, few_shot_10 e few_shot_raciocinio_10 gravaram
   19 objetos, mas respostas_avaliadas.csv cobre os 199 ids (possivel id duplicado no JSON,
   ficando o ultimo; nao auditado quais ids ficaram de fora do parse bruto).
7. **JSON reparado por regex nao e auditado.** O recuperador pode resgatar objetos com
   campos truncados ou valores corrompidos sem sinalizar perda parcial.
8. **Amostra de conveniencia de uma regiao.** Apenas METAR de SBGO (Brasil); nao ha METAR
   internacionais com grupos como QNH em polegadas (A...) ou visibilidade em milhas na
   avaliacao de erro, apesar de o prompt prever essas conversoes.

---

**Assinatura do revisor:** Hermes Agent — revisao independente, refeita do zero sobre os
arquivos brutos da pasta do experimento. Nenhum arquivo original foi alterado.
