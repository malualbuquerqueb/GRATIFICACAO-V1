# SGGD/SESAU — Regras de negócio (versão 05/12/2026)

29/11/2026 · v2, com as decisões do grupo

## Objetivo

Registrar as regras de negócio aprovadas pelo grupo para concluir os módulos de coleta, apuração, publicação, recurso e pagamento a tempo da apresentação de 05/12/2026.

## Escopo

- Vale para a versão que será apresentada em 05/12/2026: mínima, mas com o fluxo completo funcionando.
- Pode ser revista depois da apresentação. A forma de avaliar as unidades, por exemplo, ainda não foi definida pela área de negócio.

## Fluxo aprovado

1. O CAM/SECOGE abre o ciclo da competência.
2. O **Técnico** lança o resultado de cada **avaliado** em cada indicador e envia.
3. O CAM/SECOGE encerra o ciclo. Se houver pendências, o sistema avisa e pede confirmação.
4. A apuração calcula a nota de cada avaliado e, a partir dela, a da unidade e a do distrito.
5. O CAM/SECOGE homologa os resultados. Indicadores sem valor ou sem meta aparecem num alerta, e o CAM confirma que ficarão zerados.
6. Quando todos os resultados da competência estão homologados, o sistema **publica automaticamente**.
7. Cada avaliado consulta o próprio resultado e os resultados da sua unidade e do seu distrito.
8. O avaliado pode apresentar recurso sobre um indicador seu, em até 5 dias da publicação. O CAM/SECOGE julga.
9. O CAM/SECOGE gera o CSV da remessa para a folha.

## Papéis

| Papel | O que faz |
| --- | --- |
| **Técnico** | Lança os resultados dos avaliados (`registrar_resultado`) e os envia. |
| **CAM/SECOGE** | Abre e encerra o ciclo (`encerrar_ciclo`), homologa (`homologar_resultado`), julga recursos (`julgar_recurso`) e gera a remessa (`enviar_resultado_folha`). |
| **Avaliado** (inclui gestor e coordenador) | Visualiza o próprio resultado, o da sua unidade e o do seu distrito, e as regras de cálculo usadas (`consultar_propria_pontuacao`). Apresenta recurso (`apresentar_recurso`). **Não lança nem valida.** |
| **Configurador** | Cadastra normativa, indicadores e regras (já implementado). |

Não existe etapa de validação nem de devolução pelo coordenador. A correção de um resultado é feita pelo recurso.

## Regras

### Lançamento (coleta)

| ID | Regra |
| --- | --- |
| **L1** | Quem lança é o Técnico. Gestor e coordenador não lançam. |
| **L2** | Não há validação intermediária: depois do envio pelo Técnico, os resultados seguem para cálculo e para homologação pelo CAM/SECOGE. |
| **L3** | Não existe "devolver" nem "solicitar correção". |
| **L4** | Depois do envio, a correção só acontece por recurso do avaliado (ver R1 a R4). Ciclo encerrado bloqueia qualquer alteração. |

### Cálculo (apuração)

| ID | Regra |
| --- | --- |
| **A1** | **O registro é por competência + avaliado + indicador.** A nota do avaliado vem dos seus indicadores. **A nota da unidade é a média das notas dos avaliados da unidade.** A nota do distrito é a média das notas dos avaliados do distrito (provisório: a forma de avaliar unidades ainda não foi definida). |
| **A2** | Nem o cargo nem a unidade entram no cálculo. A regra e o peso valem por indicador, para todos os avaliados. |
| **A3** | A fórmula depende da forma de cálculo do indicador:<br>• **Proporção da meta** (ex.: 5 de 6 relatórios mensais): pontos = mínimo(valor ÷ meta, 1) × peso vigente.<br>• **Média dos subindicadores:** nota = média dos filhos (0 a 100); pontos = (nota ÷ 100) × peso vigente.<br>• **Nota informada (0 a 100):** pontos = (valor ÷ 100) × peso vigente.<br>Peso vigente = peso excepcional, se preenchido; senão, o da portaria. A nota do avaliado soma os pontos dos indicadores de primeiro nível. O sistema calcula pontos, não reais. |
| **A4** | Resultado com 1 casa decimal, arredondando para cima a partir de 0,5. |
| **A5** | Indicador sem valor ou sem meta fica **zerado**, mas só depois de confirmação: na homologação, o CAM/SECOGE vê um alerta com esses indicadores e confirma. |

### Normativa

| ID | Regra |
| --- | --- |
| **N1** | A normativa está pronta quando está vigente para o mês, tem competência cadastrada, indicadores ativos com forma de cálculo e peso. Na proporção, a meta é obrigatória. A soma dos pesos não precisa fechar 100. Sem tela de edição nesta versão. |
| **N2** | Normativa vinculada a uma competência não pode ser editada. Ajuste vira uma normativa nova. |

### Ciclo

| ID | Regra |
| --- | --- |
| **C1** | A data prevista (dia 5 do mês seguinte) é só informativa. Quem abre e encerra é o CAM/SECOGE. |
| **C2** | Dá para encerrar com pendências, mas **o sistema avisa e pede confirmação**. Ciclo encerrado não reabre. |

### Homologação e publicação

| ID | Regra |
| --- | --- |
| **H1** | O CAM/SECOGE homologa os resultados calculados da competência. Antes de homologar, confirma os indicadores que ficarão zerados (A5). |
| **P1** | A publicação é **automática**: acontece quando todos os resultados da competência estão homologados. Não existe botão de publicar. |
| **P2** | O avaliado vê a própria nota, com o detalhe por indicador (valor, meta, peso, pontos e regra usada), e a nota da sua unidade e do seu distrito. Não vê o resultado individual de outros avaliados. |

### Recurso

| ID | Regra |
| --- | --- |
| **R1** | Prazo de 5 dias corridos a partir da publicação. Fora do prazo, o sistema recusa. |
| **R2** | Uma instância de julgamento, pelo CAM/SECOGE, por competência. |
| **R3** | Recurso aberto não suspende a publicação. O avaliado com recurso aberto fica fora do CSV da folha até o julgamento. |
| **R4** | O recurso contesta um **indicador do próprio avaliado**. Se for deferido, a apuração recalcula a nota do avaliado e, com ela, as médias da unidade e do distrito. |

### Pagamento (folha)

| ID | Regra |
| --- | --- |
| **F1** | CSV gerado no sistema e baixado pelo CAM/SECOGE. Sem API com a folha. |
| **F2** | `remessa-{ano}-{mes}.csv`, UTF-8, separador `;`, uma linha por avaliado: `competencia;matricula;nome;cnes;unidade;pontuacao`. Sem valor em reais. |
| **F3** | Sem confirmação de retorno da folha. |
| **F4** | Remessa baixada não é editada. Avaliado com recurso aberto não entra (R3). |

### Relatórios e autenticação

| ID | Regra |
| --- | --- |
| **REL1** | Exportação em CSV dos resultados no recorte da tela (município, distrito ou unidade). |
| **AU1** | Login pela sessão do Django até 05/12/2026. OIDC/SAML fica para depois. |

## Ordem de desenvolvimento

1. Ciclo: ✅ pronto (precisa só do aviso de confirmação do C2).
2. Coleta: lançamento pelo Técnico, por avaliado e indicador.
3. Apuração: cálculo, homologação com alerta de zerados e médias da unidade e do distrito.
4. Publicação automática e consulta pelo avaliado.
5. Recurso.
6. Pagamento (CSV).

## Pontos em aberto (não bloqueiam a apresentação)

- **Escopo do Técnico:** ele lança para todo o município ou só para o seu distrito ou unidade? Proposta: usar o escopo já cadastrado no usuário (`cadastro/escopo.py`).
- **Forma de avaliar a unidade:** provisoriamente, é a média dos avaliados (A1).

> Regras definidas para fins acadêmicos. Num uso real pela SESAU, precisariam ser validadas com a área de negócio e com a base normativa da gratificação.