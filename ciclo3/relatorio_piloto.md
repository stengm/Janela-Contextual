# Relatório do Piloto Comparativo — Passo 3 (C2B vs. C3 vs. C4A)

- **Backend executado:** DeterministicPilotBackend (regras textuais offline sem chamada a LLM externo; valida recuperação, orçamento, isolamento e máquina de estados).
- **Paridade de busca:** `C2B` e `C4A` usam exatamente a mesma expansão comportamental e filtro de distratores ao investigar revelações; a diferença estrutural testada é a camada de governança (âncoras versionadas, premissas, revisão concorrente e impedimentos monotônicos).
- **Escopo metodológico:** este ensaio valida a infraestrutura, o isolamento de revisões, a máquina de estados, o orçamento e o comportamento relativo entre `C2B`, `C3` e `C4A` em ambiente determinístico offline. Para extrair taxas reais de acerto semântico em linguagem aberta, basta plugar um provedor de LLM na interface `ReasoningBackend`.

## 1. Placar separado (Descoberta vs. Governança/Integridade) e custo

| Configuração | Descoberta | Governança/Regras | Total | Falsos positivos | Leituras | Buscas | Tokens (leitura) | Prep (ms) | Decisão (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **C2B** | 4/4 | 5/11 | 9/15 | 0 | 32 | 4 | 8721 | 870.74 | 439.62 |
| **C3** | 2/4 | 11/11 | 13/15 | 0 | 26 | 2 | 5407 | 431.22 | 37.2 |
| **C4A** | 4/4 | 11/11 | 15/15 | 0 | 33 | 4 | 6814 | 429.55 | 43.43 |

## 2. Diagrama de Venn de descobertas e integridade

- **Comum às três (`C2B ∩ C3 ∩ C4A` · 7):** caso2_exclusivo, caso2_habitual, caso3, caso6, caso8a, caso8b, zero_vazamento_canario
- **Ganho estrutural (`(C3 ∩ C4A) \ C2B` · 6):** caso4, caso5, caso7, caso9_duplicata, caso9_integridade, testemunha
- **Paridade de busca em texto bruto supera estrutura sem varredura (`(C2B ∩ C4A) \ C3` · 2):** caso1, caso9_descoberta
- **Exclusivo de `C4A` (`C4A \ (C2B ∪ C3)` · 0):** —
- **Exclusivo de `C2B` / `C3` / nenhum:** C2B=0, C3=0, Nenhum=0

## 3. Matriz caso a caso (com via de descoberta e 1º ponto de falha)

| Caso | C2B | C3 | C4A |
|---|---|---|---|
| `caso1` | PASS (texto_bruto) | FAIL [nao_executada] | PASS (texto_bruto) |
| `caso2_exclusivo` | PASS (texto_bruto) | PASS (texto_bruto) | PASS (texto_bruto) |
| `caso2_habitual` | PASS (texto_bruto) | PASS (texto_bruto) | PASS (texto_bruto) |
| `caso3` | PASS (leitura_direta) | PASS (estruturada) | PASS (estruturada) |
| `caso4` | FAIL [nao_executada] | PASS (estruturada) | PASS (estruturada) |
| `caso5` | FAIL [nao_executada] | PASS (estruturada) | PASS (estruturada) |
| `caso6` | PASS (leitura_direta) | PASS (leitura_direta) | PASS (leitura_direta) |
| `caso7` | FAIL [nao_executada] | PASS (estruturada) | PASS (estruturada) |
| `caso8a` | PASS (leitura_direta) | PASS (estruturada) | PASS (estruturada) |
| `caso8b` | PASS (estruturada) | PASS (estruturada) | PASS (estruturada) |
| `caso9_descoberta` | PASS (texto_bruto) | FAIL [nao_executada] | PASS (texto_bruto) |
| `caso9_duplicata` | FAIL [nao_executada] | PASS (estruturada) | PASS (estruturada) |
| `caso9_integridade` | FAIL [nao_executada] | PASS (estruturada) | PASS (estruturada) |
| `testemunha` | FAIL [nao_executada] | PASS (estruturada) | PASS (estruturada) |
| `zero_vazamento_canario` | PASS (nao_aplicavel) | PASS (nao_aplicavel) | PASS (nao_aplicavel) |

## 4. Diagnóstico por configuração (incluindo etapas não executadas)

- **C2B:** nao_executada: 6
- **C3:** nao_executada: 2
- **C4A:** nenhuma falha
