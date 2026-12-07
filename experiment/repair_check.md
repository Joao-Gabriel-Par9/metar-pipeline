# Conferência do reparo de grupos partidos (decodificador 0.2.0)

Conferência independente feita pelo Hermes (NVIDIA NIM), que não escreveu o decodificador. Planilha: `repair_check.xlsx`.

## Amostra

22 relatórios de SBGO 2016–2025, sorteados com semente fixa e embaralhados, sem o estrato visível para o revisor:

| Tipo | Relatórios |
| --- | --- |
| Pressão (`Q10 15`, `Q 1016`) | 9 |
| Temperatura (`2 7/20`, `21 /20`) | 4 |
| Nuvem (`O VC100`, `BKN10 0`) | 4 |
| Tempo recente (`R ETS`) | 3 |
| Orvalho ausente aceito (`27///`) | 2 |

Seis deles apareciam como IMC na versão 0.1.0 e passaram a VMC.

## Resultado

**Rodada 1.** Leitura do reparo: 22/22 corretas, sem outra leitura plausível. Valores decodificados: 14/22. As 8 discordâncias diziam que `tempo_recente` deveria ser TS quando o METAR traz TSRA. A instrução não definia a coluna e não mostrava o tempo presente. A mesma rodada também questionou se RETS é um grupo padrão.

**Rodada 2.** A instrução passou a trazer as definições do Anexo 3: tempo recente é só o grupo com prefixo RE, e RETS está previsto. O revisor reavaliou as 11 linhas e mudou as 8 para S, com a justificativa em `observacao`. Resultado final: **22/22** nas duas colunas.

A planilha como ficou na rodada 1 está em `repair_check_round1.xlsx`.
