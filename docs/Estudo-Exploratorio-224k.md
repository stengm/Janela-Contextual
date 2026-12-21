# Evidências perdidas entre a busca e a entrega ao modelo

[English](Exploratory-Study-224k.md) · [Visão geral do projeto](../README.pt-BR.md)

Nota técnica complementar à [v4.0.0](https://github.com/stengm/Janela-Contextual/releases/tag/v4.0.0) · Rafael Gomes · 20 de dezembro de 2026

**Uma busca encontrou oito cenas. Só cinco dos trechos entregues continham o nome pesquisado.** Este estudo de caso examina quais evidências chegam ao agente quando ele recebe recortes de um manuscrito de 223.657 palavras.

## Como o estudo foi conduzido

O autor usou o [motor do Ciclo 1](../ciclo1/engine.py) sem modificações para indexar localmente um romance inédito em português. Uma conversa separada com o GPT recebeu três dossiês em Markdown montados localmente. O modelo teve acesso aos trechos selecionados e às instruções, sem acesso direto ao arquivo do manuscrito ou ao banco de dados. O autor e os scripts orientaram a escolha das consultas e passagens. As observações de cada rodada influenciaram a seguinte.

O manuscrito, as consultas, o banco, os scripts de montagem e os dossiês originais permanecem privados. Esta nota apresenta resultados agregados. O [piloto público](../eval_pilot/README.md) usa material sintético distinto. Seus 73 testes de software não reproduzem este estudo de caso.

## O que chegou ao modelo

| Rodada | Material apresentado | Tokens estimados | Principal mudança |
|---|---|---:|---|
| 1 | 7 trechos de capítulos | 1.752 | Recortes por número de caracteres em torno dos termos |
| 2 | 22 cenas distintas | 8.901 | Parágrafos inteiros, datas por cena e contagem das cenas selecionadas e encontradas |
| 3 | 23 cenas distintas | 7.920 | Âncoras por consulta, união de intervalos e verificação lexical após o recorte |
| **Total** | **Três dossiês** | **18.573** | |

Somados, os três dossiês equivaleram a **5,86% do texto canônico** pela estimativa de tokens. Dividimos a contagem de caracteres de cada texto por quatro e descartamos a parte fracionária. A base de comparação foi o texto das cenas, com 1.267.515 caracteres, ou 316.878 tokens estimados. A contagem dos dossiês inclui suas instruções e tabelas. Exclui o restante do histórico da conversa, as respostas do modelo e eventuais reprocessamentos.

Essa proporção descreve o volume de texto selecionado. O estudo não mediu tokens faturados, economia líquida ou qualidade das respostas sob condições equivalentes. As rodadas abordaram questões diferentes e compartilharam o contexto da conversa.

## Onde a evidência se perdeu

Na segunda rodada, as oito cenas que correspondiam a um nome apareceram no dossiê, mas três recortes omitiram esse nome. Em outro caso, manter um único trecho por cena eliminou a passagem necessária para uma segunda consulta. Na terceira rodada, o montador uniu intervalos de parágrafos adjacentes ou sobrepostos e manteve separados os trechos distantes.

Uma verificação local separada comparou os recortes finais da terceira rodada com as cenas de origem. A análise excluiu títulos, rótulos de consulta e metadados. Conferimos palavras inteiras e repetimos as consultas FTS5 aplicáveis em cada fragmento contínuo para evitar que uma lacuna criasse uma falsa proximidade entre termos.

| Verificação | Relatório do montador | Conferência dos trechos |
|---|---:|---:|
| Pares de consulta e cena selecionados com correspondência visível | 28/29 | **27/29 (93,1%)** |
| Referências cruzadas adicionais que preservaram a correspondência original | 5 cenas listadas em outros blocos | **2/5** |

Os 29 pares abrangem 23 cenas porque uma cena pode atender a várias consultas. As cinco referências cruzadas foram avaliadas separadamente. Em um dos dois pares que falharam, o recorte deixou de fora uma ocorrência real. O montador aceitou a sequência de letras dentro de uma palavra maior. No outro par, o termo exigido estava ausente até na cena integral selecionada pelo identificador. Ampliar o trecho só poderia resolver o primeiro caso.

## Verificações propostas para um futuro montador de dossiês

1. **Rastrear cada seleção.** Registrar consulta, versão autorizada da fonte, identificador da cena e posição das ocorrências. Conferir revisão, papel da fonte e permissões também nas leituras diretas.
2. **Preservar passagens distintas.** Unir intervalos sobrepostos ou adjacentes na mesma versão da fonte. Manter separados os trechos distantes e sinalizar as lacunas. Verificar datas após epígrafes de abertura e indicar diálogos incompletos.
3. **Validar o texto final.** Após aplicar o limite de tamanho, conferir o corpo de cada trecho, inclusive nas referências cruzadas. Respeitar palavras inteiras, expressões, prefixos e distâncias de `NEAR`. Se faltar uma ocorrência, ampliar o trecho, repetir a busca ou informar a omissão.
4. **Separar as medidas.** Para cada consulta, contar as cenas incluídas entre as encontradas e as correspondências visíveis entre os pares selecionados. Marcar como inaplicáveis as razões com denominador zero. Avaliar separadamente se a passagem sustenta a conclusão. A visibilidade lexical, por si só, não estabelece a precisão semântica.

## Medições locais do motor

A [Seção 12](Janela-Contextual-v4-EN.md#12-reference-implementation-and-governance) deixa em aberto o custo de reconstruir o índice de busca. O processamento de 157 unidades de capítulo com 94 separadores internos produziu **251 cenas canônicas**. O banco também continha sete epígrafes canônicas e duas unidades não canônicas. Somente as 251 cenas entram nas contagens de palavras e caracteres acima.

| Operação | Resultado observado |
|---|---:|
| Leitura inicial e segmentação | 73,25 ms |
| Ingestão de 260 unidades com indexação | 6,64 s |
| Arquivo SQLite isolado | 3,99 MiB |
| Busca isolada, média de nove consultas | 39,31 ms |
| Busca direta no índice persistente, média das mesmas nove consultas | 1,21 ms |
| Reancoragem de um registro em 251 cenas após edição simulada em memória | 9,25 ms |

Cada consulta foi cronometrada uma vez por método em uma única revisão armazenada. A busca isolada seleciona as versões autorizadas, reconstrói o índice e devolve o conteúdo das fontes. A busca direta filtra por projeto e papel da fonte e devolve identificadores e pontuações. Os tempos abrangem operações diferentes. Não foram registrados o hardware, o estado do cache nem a variação entre execuções. Dois controles específicos localizaram os termos nas respectivas fontes de rascunho e alternativa. Nenhum deles apareceu nos resultados canônicos.

Em uma nova execução, os dois métodos retornaram os mesmos conjuntos de resultados e os mesmos cinco primeiros itens em ordem, ou todos quando havia menos de cinco. As pontuações BM25 diferiram nas nove consultas. **A ordem completa mudou em cinco delas.** Filtrar os resultados após a indexação pode manter documentos fora do escopo nas estatísticas de classificação. O protótipo conserva a busca isolada. Uma futura reutilização de índices deverá preservar as versões autorizadas e a ordem dos resultados.

## Limites e próximo experimento

Este caso único não teve gabarito prévio, comparação pareada nem avaliação independente da cobertura narrativa. Após as correções, propomos repetir os casos que falharam e testar consultas inéditas. O [estudo controlado da Seção 13.5](Janela-Contextual-v4-EN.md#135-next-study-with-language-models-and-human-review) compararia a memória estruturada com um diário de decisões em Markdown em tarefas idênticas, incluindo o contexto integral quando couber. Esse estudo ainda está pendente.

Rafael Gomes conduziu o estudo. Ferramentas de IA da OpenAI e do Google auxiliaram na elaboração dos scripts, nas verificações e na revisão da documentação.
