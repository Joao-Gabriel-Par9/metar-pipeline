> **Nomes de arquivo:** este registro foi escrito antes da renomeação para inglês. Correspondência: `amostra_200.csv` = `sample_200.csv`, `gabaritos.csv` = `ground_truth.csv`, `respostas/` = `responses/`, `respostas_avaliadas.csv` = `scored_responses.csv`, `lotes.csv` = `batches.csv`, `resultados.xlsx` = `results.xlsx`, `experimento/` = `experiment/`.

# Conclusões do experimento (para validação independente)

Arquivos de dados, todos em experiment/:
- amostra_200.csv: os 199 METAR da amostra (id, estrato, metar_bruto)
- gabaritos.csv: para cada id e campo, o valor do decodificador do app, o da biblioteca python-metar e se concordam
- respostas\<prompt>_<lote>.txt: resposta bruta da LLM (1ª linha = segundos); prompts zero_shot, few_shot, few_shot_raciocinio; 10 lotes de 20 METAR
- respostas_avaliadas.csv: uma linha por prompt × id × campo, com gabarito, valor da LLM e acertou
- lotes.csv: tempo e reparo de JSON por lote

Regra de acerto: a LLM só é avaliada nos (id, campo) em que app e python-metar concordam. Números são comparados como inteiros; textos sem diferença de maiúsculas e de ordem das palavras; vazio = null.

## Afirmações

C1. Campos corretos: zero-shot 99,9%; few-shot 98,4%; few-shot + raciocínio 99,1%.
C2. METAR com todos os campos corretos: zero-shot 99,5%; few-shot 89,9%; few-shot + raciocínio 94,5%.
C3. Quase todos os erros estão no teto (teto_ft) e na condição visual derivada dele: a LLM lê alturas de três dígitos como dez vezes menores (OVC080 → 800 ft em vez de 8000 ft).
C4. Os erros se concentram em poucos lotes (ids 21–40 e 101–120), o que sugere que um erro se repete dentro da mesma chamada.
C5. Dar exemplos (few-shot) e pedir raciocínio não melhorou o resultado; ficou pior que o zero-shot.
C6. No prompt com raciocínio, 3 dos 10 lotes vieram com JSON quebrado e precisaram de reparo automático.
C7. A LLM levou de 12 a 18 minutos por prompt para 199 METAR; o decodificador do app processa 89 mil METAR em segundos e acerta 100% por definição.
C8. Tese: a IA generativa foi mais útil para construir o decodificador do que para ser o decodificador.
