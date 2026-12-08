# METAR Pipeline

Pipeline que baixa e decodifica METAR em planilha, com dataset SBGO 2016-2025 e experimento: a LLM decodifica METAR certo?

Repositório fruto do trabalho da disciplina de IA generativa do mestrado em Engenharia de Transportes (PPGET/UFG).

Coleta os METAR de um aeródromo num período de anos, separa cada grupo do código em uma coluna e gera uma planilha pronta para análise.

> **Uso acadêmico e informativo, não operacional.** Os dados vêm de serviços gratuitos sem garantia. Não use para planejar voos.

## O que faz

1. **Coleta** os METAR e SPECI no [IEM – Iowa Environmental Mesonet](https://mesonet.agron.iastate.edu/request/download.phtml?network=BR__ASOS), um arquivo por ano, guardado em cache.
2. **Decodifica** cada relatório em colunas: vento, visibilidade, tempo presente, nuvens (até 4 camadas), temperatura, pressão, tempo recente, tendência e observações. O decodificador é código determinístico, sem IA.
3. **Limpa** o dataset: tira duplicatas, mantém só a versão corrigida (COR) de cada horário e marca valores fisicamente suspeitos.
4. **Calcula** teto, umidade relativa, condição visual (VMC/IMC) e a hora de Brasília.
5. **Exporta** a planilha Excel, o CSV completo e um CSV em formato longo.
6. **Confere** (opcional) um mês do IEM contra o [Ogimet](https://www.ogimet.com/metars.phtml.en) e lista as diferenças.

## Instalação

Requer Python 3.10 ou mais novo.

```bash
python -m venv .venv
```

```bash
.venv\Scripts\activate
```

No Linux ou macOS, use `source .venv/bin/activate`.

```bash
pip install -r requirements.txt
```

## Uso

Goiânia (SBGO) de 2016 a 2025:

```bash
python -m metar_app SBGO 2016 2025
```

O mesmo período, conferindo outubro de 2025 contra o Ogimet:

```bash
python -m metar_app SBGO 2016 2025 --conferir 2025-10
```

Opções: `--saida` muda a pasta dos arquivos gerados (padrão `saida/`) e `--cache` muda a pasta dos downloads (padrão `cache/`). O ano corrente é sempre baixado de novo, porque ainda está incompleto.

## Arquivos gerados

| Arquivo | Conteúdo |
| --- | --- |
| `ICAO_inicio_fim.xlsx` | Abas `decodificado` (uma linha por relatório), `cobertura_mensal` (horas com METAR em cada mês) e `dicionario` (o que é cada coluna) |
| `ICAO_inicio_fim.csv` | O mesmo dataset decodificado, em CSV |
| `ICAO_inicio_fim_longo.csv` | Uma linha por grupo preenchido (`data_hora_utc`, `grupo`, `valor`) |
| `ICAO_AAAA-MM_iem_x_ogimet.csv` | Com `--conferir`: cada relatório e se está nas duas fontes ou só em uma |

O METAR original fica sempre na coluna `metar_bruto`, ao lado das colunas decodificadas. A aba `dicionario` descreve todas as colunas.

## Dataset pronto

A pasta `data/` traz o resultado de `python -m metar_app SBGO 2016 2025`, para quem só quer os dados:

| Arquivo | Conteúdo |
| --- | --- |
| `SBGO_2016_2025.csv` | 89.873 relatórios (87.209 METAR e 2.664 SPECI) de Goiânia, 57 colunas |
| `SBGO_2016_2025.xlsx` | O mesmo, com as abas `cobertura_mensal` e `dicionario` |
| `SBGO_2025-10_iem_x_ogimet.csv` | Conferência de outubro de 2025 entre IEM e Ogimet |

O CSV em formato longo (50 MB) não foi publicado; gere-o com o comando acima.

## Fontes de dados

| Fonte | Papel | Observação |
| --- | --- | --- |
| IEM | Principal | CSV com período longo numa requisição; SBGO tem dados desde 1972, com lacunas nos anos antigos |
| Ogimet | Conferência | Só HTML, uma consulta por mês; precisa de cabeçalho de navegador e de datas com dois dígitos |

As duas fontes são gratuitas. O programa espera 5 segundos entre requisições e guarda o que já baixou.

**Teste de SBGO em outubro de 2025:** 735 relatórios iguais nas duas fontes. O Ogimet não trazia 5 SPECI de trovoada que estão no IEM. A maior parte das outras diferenças é de versão: uma fonte guarda o METAR corrigido (COR) e a outra, o original.

## Limitações conhecidas

- **Condição visual:** os limites de VMC (teto de 1.500 ft e visibilidade de 5 km) ainda precisam ser confirmados na ICA 100-12. Eles ficam em `metar_app/decoder.py`.
- **Tipo do relatório:** o IEM não diz se é METAR ou SPECI. O programa considera SPECI todo relatório fora da hora cheia.
- **Grupos partidos na fonte:** em 2017–2019 o IEM traz grupos com espaço no meio (`Q10 15`, `B KN100`, `2 6/20`). O decodificador une os dois pedaços só quando o primeiro, sozinho, não é um grupo válido e a união é exatamente um grupo de pressão, temperatura, nuvem ou tempo recente. O que foi unido fica na coluna `grupos_reparados`, e o `metar_bruto` não muda. Em SBGO 2016–2025 foram 905 relatórios reparados. Uma amostra de 22 reparos sorteados foi conferida por outro agente, o Hermes, pelo Anexo 3: 22/22 corretos (`experiment/repair_check.md`). Na versão 0.1.0, sem o reparo, `Q 1016` era lido como visibilidade de 1.016 m e 38 horas apareciam como IMC sem ser.
- **Grupos não reconhecidos** vão para a coluna `nao_reconhecidos`, e o programa informa quantos foram. Grupos ausentes (`/////`, `Q////`, `/////KT`, orvalho em `24///`) são reconhecidos e deixam a coluna vazia. Em SBGO 2016–2025 sobraram 16 relatórios com erro de digitação na fonte (`Q10204`, `32009T`): o programa não tenta adivinhar.
- **Dois relatórios diferentes no mesmo horário**, sem COR: fica só um deles. Compare com o `metar_bruto` se isso importar para a análise.
- **Falhas das fontes:** se o IEM ou o Ogimet responderem algo inesperado, o programa para com uma mensagem de erro, em vez de gerar planilha ou conferência incompleta.
- **Excel:** aceita até cerca de 1 milhão de linhas por aba. Para períodos maiores, use os CSV.

## Testes

Os testes não precisam de internet: as falhas das fontes são simuladas. Rode cada arquivo:

```bash
python tests/test_decoder.py
```

```bash
python tests/test_sources_spreadsheet.py
```

Com o pytest instalado, `python -m pytest` roda os dois.

## Estrutura

```
metar-app/
├── metar_app/
│   ├── __main__.py      # linha de comando
│   ├── sources.py       # coleta no IEM e no Ogimet; comparação das fontes
│   ├── decoder.py       # decodificador de METAR e dicionário das colunas
│   └── spreadsheet.py   # limpeza, cobertura mensal e exportação
├── tests/               # testes sem internet
├── data/                # dataset SBGO 2016–2025 pronto
├── experiment/          # experimento com a LLM e seus resultados
├── requirements.txt
└── README.md
```

## Experimento: a LLM decodifica METAR certo?

Em `experiment/`. Compara 199 METAR de SBGO decodificados por uma LLM (via Hermes, NVIDIA NIM) com três prompts (zero-shot, few-shot, few-shot com raciocínio) contra o decodificador. O gabarito é conferido pela biblioteca independente `python-metar` e por um segundo agente, o Hermes (`experiment/manual_check.xlsx`). O parecer que recalculou os resultados está em `experiment/validation_report.md`. Depois, o autor conferiu à mão, por amostra, o gabarito, as respostas brutas, os reparos, os erros de teto e as conclusões (`experiment/human_check.xlsx`). O experimento usou o decodificador 0.1.0; com o 0.2.0 (reparo de grupos partidos) os 199 METAR da amostra decodificam igual, coluna por coluna.

```bash
python experiment/experiment.py preparar
```

```bash
python experiment/experiment.py llm
```

```bash
python experiment/experiment.py avaliar
```

O `llm` precisa do Hermes instalado (caminho no topo do script) e retoma de onde parou. Os resultados ficam em `experiment/results.xlsx`.

## Uso de IA neste projeto

O código do pipeline e o gabarito do experimento foram escritos com ajuda do Claude (Anthropic). As regras de decodificação e de limpeza estão explícitas no código e cobertas pelos testes em `tests/`, para que qualquer pessoa possa revisá-las e reproduzir os resultados.

No experimento, o modelo testado é outro (Nemotron 3.5 Super, NVIDIA, chamado pelo agente Hermes), para evitar viés de autoavaliação. A revisão do Hermes está em `experiment/validation_report.md`, e a auditoria manual do autor, em `experiment/human_check.xlsx`.

## Próximos passos

Gráficos (rosa dos ventos, mapa de calor hora × mês), porcentagem do tempo abaixo dos mínimos, vento cruzado pelo Anexo 14, relatório escrito com IA conferido contra o dataset, e repetir o experimento com outros modelos e aeroportos.
