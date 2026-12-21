# Janela Contextual

[English](README.md) · [Nota técnica sobre o manuscrito de 223.657 palavras](docs/Estudo-Exploratorio-224k.md)

> Memória externa versionada para agentes de IA que trabalham em projetos de longa duração sujeitos a mudanças ao longo do tempo

**Versão 4.0** · **Python 3.11+ (Apenas biblioteca padrão: SQLite + FTS5)** · **73/73 testes automatizados** · **Licença Apache-2.0**

---

## Visão geral

Um assistente de IA pode recuperar a instrução certa e aplicá-la no momento errado. Em projetos longos — como manuscritos, bases de código, contratos ou programas de pesquisa — uma instrução registrada com precisão pode perder a validade silenciosamente quando uma premissa, identidade ou regra anterior muda.

A **Janela Contextual** combina busca direta sobre os textos-fonte versionados com um histórico estruturado de decisões e premissas (`SQLite` + `FTS5`). No cenário central do protótipo (*O Banquete do Rei*), um autor divide um personagem em dois (*Rei Aldric* e *o Usurpador*) e transfere a cena do banquete do capítulo 4 para o 7. O sistema preserva a instrução independente de manter a redação da cena enquanto suspende a decisão de explorar a pista até que o autor esclareça quem estava à mesa.

---

## Documentação

| Documento | Finalidade | Tamanho / Público |
|---|---|---|
| [Proposta Formal (Markdown)](docs/Formal-Proposal-Janela-Contextual-v4-EN.md) · [PDF](docs/Formal-Proposal-Janela-Contextual-v4-EN.pdf) | Apresentação executiva concisa, resumo da arquitetura e estudo proposto com LLMs | 3 páginas · Liderança de pesquisa e engenharia |
| [Especificação Técnica Completa](docs/Janela-Contextual-v4-EN.md) | Arquitetura completa, modelo de dados, regras de governança, resultados do piloto e protocolo da Seção 13.5 | Especificação completa · Pesquisa aplicada e sistemas |
| [Estudo de escala em 223.657 palavras](docs/Estudo-Exploratorio-224k.md) | Desempenho do SQLite/FTS5 e preservação de evidências nos trechos entregues ao modelo | Nota técnica · Engenharia e avaliação |
| [Contratos de Armazenamento e API](ciclo1/contracts.md) | Contrato do esquema SQLite em seis tabelas, IDs tipados e invariantes de `MemoryStore` | Referência técnica |
| [Changelog](CHANGELOG.md) | Notas da versão 4.0.0 | Acompanhamento de versões |

---

## O que o protótipo demonstra (e o que permanece em aberto)

O **piloto da v4.0.0** usou regras programadas, sem chamadas a modelos de linguagem. Abrangeu seis revisões de *As Cinzas de Valdris* (cerca de 4.000 palavras cada) e três variantes controladas. Cada configuração passou em todas as verificações que executou. Os totais refletem diferenças na cobertura dos scripts.

| Configuração | Descoberta | Histórico e regras | Não executados | Total | Leituras de cena¹ | Buscas | Caracteres | Tokens est.² |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **C2B** · Busca em arquivos | 4/4 | 5/11 | 6 | **9/15** | 32 | 4 | 34.886 | 8.721 |
| **C3** · Memória sem busca retrospectiva | 2/4 | 11/11 | 2 | **13/15** | 26 | 2 | 21.628 | 5.407 |
| **C4A** · Memória com busca retrospectiva | 4/4 | 11/11 | 0 | **15/15** | 33 | 4 | 27.258 | 6.814 |

¹ Contagem de operações incluindo releituras e verificações isoladas de variantes (leituras de variantes são contabilizadas separadamente das leituras da série principal). As seis leituras do cânone de `C2B` também entram no total de caracteres.

² Contagem de caracteres dividida por 4 (parte inteira). Implantações reais com LLM também precisam contabilizar prompts, chamadas de ferramentas, saídas, indexação e cache.

**Limite metodológico:** o piloto offline valida reconstrução de versões, isolamento temporal (`zero vazamento do canário`), contabilização de orçamento e integridade da máquina de estados sob regras fixas. Ele **ainda não mede** geração de consultas em linguagem natural, precisão de extração ou qualidade das respostas com um modelo de linguagem real.

### Quais dados são públicos?

O [gabarito do piloto](eval_pilot/README.md) é público para que revisores possam reproduzir os resultados. O avaliador o mantém fora da raiz do agente avaliado. Trate esses casos como testes de regressão. Um estudo cego exige material inédito e um gabarito separado mantido fora deste repositório.

### Estudo exploratório com GPT

Em um [estudo separado com um romance inédito](docs/Estudo-Exploratorio-224k.md), o autor enviou ao GPT três dossiês preparados localmente a partir de 251 cenas. Juntos, eles somaram 18.573 tokens estimados, **5,86% do volume do texto canônico**. O estudo não mediu economia líquida de tokens ou custos.

A busca encontrou oito cenas com um nome, mas só cinco recortes o preservaram. Após ajustes no montador, a conferência da terceira rodada confirmou correspondências em **27 de 29 pares de consulta e cena** e em **duas de cinco referências cruzadas**. Essas contagens medem a presença dos termos. A qualidade das respostas ainda precisa de avaliação controlada.

### Próximo estudo proposto (Seção 13.5)

O protocolo formal de avaliação compara **C4A** (memória estruturada versionada) contra **C2C** (um agente mantendo um diário explícito de decisões em Markdown com tarefas idênticas — incluindo as 6 verificações de histórico/governança omitidas em `C2B` — o mesmo modelo e orçamentos equivalentes):

- **Fase 1 (ensaio controlado com LLM):** duas ou mais obras inéditas (a primeira com 10.000 a 15.000 palavras), controle de contexto integral verificado pelo tokenizador (`C1`, apenas quando não houver truncamento), avaliação humana cega (`>= 2` avaliadores, $\kappa$ de Cohen ou $\alpha$ de Krippendorff $\ge 0{,}70$) e verificações determinísticas de estado.
- **Fase 2 (escala e frequência de revisões):** coleções maiores (100.000–210.000 palavras) ou orçamentos de contexto restritos sob edições frequentes.
- **Métrica principal:** **Taxa de Decisões Desatualizadas (*Stale Decision Rate*)** — aplicações obsoletas divididas pelo total de aplicações vigentes + obsoletas, excluindo explicitamente citações históricas e abstenções.

---

## Como reproduzir o piloto sintético localmente

Não são necessários pacotes externos nem chaves de API. Apenas Python 3.11+ com suporte nativo a SQLite FTS5 (verificado localmente em **Python 3.13.17** e **SQLite 3.54.1**).

Execute todas as seis suítes de verificação (**73 testes no total**) a partir da raiz do repositório:

```bash
python -B -X utf8 -m unittest discover -s ciclo1 -v
python -B -X utf8 gpt/checar_ciclo1.py
python -B -X utf8 -m unittest discover -s ciclo2 -v
python -B -X utf8 gpt/checar_ciclo2.py
python -B -X utf8 -m unittest discover -s ciclo3 -v
python -B -X utf8 gpt/checar_ciclo3.py
```

No Windows PowerShell, se o comando `python` padrão apontar para o atalho da Microsoft Store, invoque o interpretador Python explicitamente (ex.: `& "C:\caminho\para\python.exe" -B -X utf8 ...`).

### Contagem esperada por suíte (73/73)

| Suíte | Testes | Escopo |
|---|---:|---|
| `ciclo1/test_ciclo1.py` | 13 | Esquema em 6 tabelas, máquinas de estado dos Casos 4 e 9, sanitização de hifens no FTS5, `project_rev` monotônico, filtro `permissions_json` |
| `gpt/checar_ciclo1.py` | 11 | Auditoria independente do Ciclo 1 (isolamento histórico, atomicidade da divisão de entidades, atualizações atrasadas, rejeição de cliente defasado) |
| `ciclo2/test_corpus_isolation.py` | 11 | Geração determinística do corpus, zero vazamento do canário, pistas sem etiquetas, rollback atômico no SQLite |
| `gpt/checar_ciclo2.py` | 14 | Auditoria independente SHA-256 dos snapshots do Ciclo 2, isolamento de variantes, neutralidade de manifestos |
| `ciclo3/test_harness.py` | 8 | Limites de orçamento, raízes neutras de agente, isolamento de variantes no `BudgetTracker`, reprodutibilidade do benchmark |
| `gpt/checar_ciclo3.py` | 16 | Auditoria independente do Ciclo 3 (edições contrafactuais de premissas, rejeição de achados prematuros, controle de paridade de busca de `C2B`) |

Para executar o comparador sem sobrescrever `ciclo3/resultados_piloto.json` e `ciclo3/relatorio_piloto.md`, chame `run_pilot_benchmark` em [run_benchmark.py](ciclo3/run_benchmark.py) com um diretório de saída separado (`pilot_out/` abaixo):

```bash
python -B -X utf8 -c "import sys; sys.path.insert(0, 'ciclo3'); from pathlib import Path; from run_benchmark import run_pilot_benchmark; run_pilot_benchmark(Path('.'), Path('pilot_out'))"
```

---

## Estrutura do repositório e nota de idioma

```text
.
├── docs/
│   ├── Estudo-Exploratorio-224k.md
│   ├── Exploratory-Study-224k.md
│   ├── Formal-Proposal-Janela-Contextual-v4-EN.md
│   ├── Formal-Proposal-Janela-Contextual-v4-EN.pdf
│   └── Janela-Contextual-v4-EN.md
├── ciclo1/                 # Motor SQLite + FTS5 em 6 tabelas, contratos e testes unitários
├── ciclo2/                 # Gerador determinístico do corpus sintético e carregador de revisões
├── ciclo3/                 # Harness comparativo offline (C2B vs. C3 vs. C4A), avaliador e saídas do piloto
├── corpus_snapshots/       # Snapshots das 6 revisões + 3 variantes controladas (As Cinzas de Valdris)
├── eval_pilot/             # Gabarito público e metadados de revisão do piloto publicado
├── gpt/                    # Scripts independentes de auditoria (checar_ciclo1..3.py)
├── .github/workflows/      # CI executando os 73 testes em Python 3.11–3.13
├── README.md
├── README.pt-BR.md
├── CHANGELOG.md
├── CITATION.cff
├── CONTRIBUTING.md
└── LICENSE                 # Apache-2.0
```

**Nota de idioma:** a proposta, a especificação e os contratos estão em inglês. Os nomes internos de diretórios (`ciclo1/`, `ciclo2/`, `ciclo3/`, `gpt/checar_ciclo*.py`), docstrings, enums e o corpus narrativo sintético (*As Cinzas de Valdris*) preservam seus identificadores e textos originais em português para que todos os comandos da Seção 15 e verificações SHA-256 dos snapshots sejam reproduzidos exatamente.

---

## Autoria, colaboração, citação e licença

- **Autor e idealizador do projeto:** Rafael Gomes (`rafaelgedsaki@gmail.com`)
- **Colaboração:** Rafael Gomes idealizou a Janela Contextual. Ferramentas de IA da OpenAI e do Google auxiliaram no desenvolvimento da arquitetura, na implementação experimental e na revisão da documentação.
- **Citação:** consulte [CITATION.cff](CITATION.cff).
- **Licença:** distribuído sob a [Licença Apache 2.0](LICENSE).
