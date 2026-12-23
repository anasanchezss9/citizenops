# CitizenOps · CI/CD para produtos de dados criados pelo negócio

[Read in English](README.md)

**Um botão, "Enviar para produção", para as metric views, os Genie spaces e os dashboards de AI/BI que as equipes de
negócio criam sozinhas.** O CitizenOps versiona o asset no Git com o nome do autor, publica no staging com bundles
padrão do Databricks, roda as regras de governança, pede a aprovação de um tech lead no app e, então, publica, certifica
e marca a versão em produção. O autor nunca mexe em Git nem em YAML. Na demo, uma metric view que falha em cinco regras,
entre elas uma de dado pessoal, recebe uma correção por IA, passa em 11 de 11 regras e é certificada no Unity Catalog
3 min 48 s depois da primeira checagem.

## O problema de negócio

As equipes de negócio conseguem criar um Genie space ou um dashboard em minutos, mas a maioria das empresas precisa que
esses assets sejam versionados, testados e aprovados antes de todo mundo usar. Bundles, pastas Git e pipelines de CI
resolvem isso para engenheiros, não para o autor de negócio. Sem um caminho até a produção, o autor espera um engenheiro,
edita a produção diretamente ou deixa o asset onde está: rascunhos, cópias e versões de teste se acumulam ao lado da
versão oficial, e ninguém sabe em qual confiar.

O Genie One torna esse custo visível. Ele responde perguntas de negócio a partir dos Genie spaces, dashboards e metric
views que cada pessoa pode acessar, então um rascunho ou uma cópia desatualizada pode virar a fonte de uma resposta. A
documentação do Databricks recomenda certificar os assets em que a organização confia e restringir o acesso aos
experimentais para mantê-los fora das respostas ([Genie Ontology](https://docs.databricks.com/aws/en/genie/genie-ontology/),
[Flag data as certified or deprecated](https://docs.databricks.com/aws/en/data-governance/unity-catalog/certify-deprecate-data)).
Os autores de negócio precisam de um caminho governado do rascunho até essa versão oficial.

O CitizenOps coloca o caminho de engenharia atrás de um botão e mantém a TI no controle do que chega à produção. Cada
asset passa por seis etapas: checagem em dev, correção com IA, Git e staging, aprovação do tech lead, certificado em
produção e pronto para o Genie One.

- **Para o autor de negócio.** Checa o asset em dev com as mesmas regras do staging, corrige com IA uma metric view que
  falha (revalidada numa cópia de trabalho antes de tocar o dev) e envia para produção.
- **Para o tech lead e a TI.** Cada versão é um commit com o nome do autor, cada etapa roda no
  [CI que a empresa já usa](#opções-de-pipeline-databricks-jobs-github-actions-ou-qualquer-ci) (Databricks Jobs,
  GitHub Actions, Azure DevOps ou Jenkins), a aprovação acontece no app e a produção recebe as tags de certificação,
  dono, aprovador e versão.
- **Para o Genie One.** "Pronto para o Genie One" significa que só a versão aprovada, em produção, é compartilhada com
  os consumidores. As regras verificam se as metric views e os Genie spaces têm descrição, se cada campo da metric view
  tem sinônimos e se cada fonte está certificada ou já em produção. A metric view, o Genie space ou o dashboard de
  produção também recebe a tag `system.certification_status`, que o Genie One usa para priorizar os assets que a
  organização avaliza. A demo para na certificação; ela não mostra o Genie One.

Tudo na demo é fictício: BricksStore é um varejista inventado e os dados são sintéticos.

![Checar em dev, corrigir com IA e enviar para produção](docs/media/citizenops-demo.gif)

[![Assista ao pitch de 90 segundos](docs/media/citizenops-90s-poster.png)](docs/media/citizenops-90s.mp4)

[Assista ao pitch de 90 segundos](docs/media/citizenops-90s.mp4) (narrado, 1 min 24 s): da checagem em dev à versão
certificada em produção. O vídeo está em inglês.

## O que a demo mostra

| Momento | O que acontece |
|---|---|
| Meus assets | as metric views, Genie spaces e dashboards da analista em dev, com o status da última promoção |
| Checar em dev | `mv_returns` roda as regras do staging sem publicar nem fazer commit: 6 de 11, cinco regras para corrigir, uma delas uma coluna marcada como dado pessoal |
| Corrigir com IA | o LLM propõe um YAML corrigido; o CitizenOps mantém a fonte e as medidas, cria uma cópia de trabalho e roda as regras de novo: 6 → 11 de 11, com o diff |
| Enviar para produção | a analista aplica a correção no dev com a própria identidade, checa de novo e envia |
| Git e staging | o commit entra no repositório do asset com ela como autora; o job de staging publica e o gate passa em 11 de 11 |
| Aprovação | o tech lead revisa as regras e a definição e aprova no app |
| Certificação | a produção recebe o commit aprovado, a tag `system.certification_status`, as tags de dono, aprovador e versão, e uma tag Git |
| Deploys | versões certificadas, tempo do envio até a certificação, taxa de aprovação na primeira tentativa no staging e as regras que mais bloqueiam |

## Arquitetura

![Arquitetura: os assets da analista em dev, o app CitizenOps (checar, corrigir com IA, enviar, aprovação do tech lead), o repositório de assets, as etapas de staging e produção no Databricks Jobs ou no GitHub Actions, a versão certificada que o Genie One e os consumidores usam, o GenieOps ao lado e os schemas no Unity Catalog](docs/img/architecture.svg)

Os números do diagrama são as seis etapas do cartão de encerramento do vídeo da demo:

| Etapa | Onde roda | O que acontece |
|---|---|---|
| 1 Checar em dev | o app, com a identidade da analista | as regras do staging rodam na definição de dev, sem publicar nem fazer commit |
| 2 Corrigir com IA | o app e o endpoint do LLM | o LLM propõe uma metric view corrigida, revalidada numa cópia de trabalho; a analista aplica no dev |
| 3 Git e staging | o repositório do asset, depois o executor da etapa | Enviar para produção faz o commit do asset com a analista como autora (na `main`, ou numa branch com pull request no GitHub Actions); o staging publica com bundles (SQL para as metric views) e roda as regras do tipo do asset, as regras em linguagem natural e, para os Genie spaces, o IQ Scan |
| 4 O tech lead aprova | o app | o tech lead lê os resultados do gate e a definição, e aprova ou recusa |
| 5 Certificado em produção | o executor da etapa, depois o app | a produção publica o commit aprovado, compartilha com os consumidores e define `system.certification_status` e as tags de dono, aprovador e versão; o app adiciona uma tag Git |
| 6 Pronto para o Genie One | Unity Catalog | só a versão certificada é compartilhada, e ela leva a tag que o Genie One usa para priorizar os assets confiáveis (a demo para na certificação) |

O executor da etapa é o Databricks Jobs ou o GitHub Actions, escolhido no app, e cada execução grava o resultado na tabela
`stage_runs`, que o app espera ([Opções de pipeline](#opções-de-pipeline-databricks-jobs-github-actions-ou-qualquer-ci)).
Os nomes dos schemas no diagrama vêm do `citizenops.yml` da demo. O GenieOps está desenhado tracejado porque é um projeto
separado: o CitizenOps não o chama nem usa o MLflow.

| Peça | Onde fica | O que faz |
|---|---|---|
| Núcleo | `src/citizenops/` | um adaptador por tipo de asset (listar no dev, exportar, adaptar ao alvo, publicar, gate, certificar), as regras, as tabelas de estado e o comando `python -m citizenops promote` que todo orquestrador chama |
| App | `src/app/` | servidor com a biblioteca padrão do Python e React com htm, sem etapa de build: Meus assets, checagem, correção com IA, página da promoção, aprovações, catálogo certificado, regras e deploys ([Arquitetura do app](#arquitetura-do-app)) |
| Job | `src/jobs/promote_job.py` | uma etapa (staging ou produção) de um asset em um commit, em serverless |
| Template do repositório de assets | `repo_template/` | o layout que o CitizenOps escreve, os workflows do GitHub Actions e os exemplos de Azure DevOps e Jenkins ([Opções de pipeline](#opções-de-pipeline-databricks-jobs-github-actions-ou-qualquer-ci)) |
| Dashboard de deploys | `dashboards/` | dashboard de AI/BI sobre as views de estado, publicado pelo bundle |
| Configuração | `src/citizenops.yml` | empresa, catálogos, schemas e pastas por ambiente, schemas de origem, papéis, áreas, LLM, idioma e repositório Git |
| Setup da demo | `scripts/` | os dados fictícios do BricksStore e os assets de dev, a carga do repositório de assets, um reset para o início da demo e uma execução ponta a ponta pela API |
| Deploy | `databricks.yml` | bundle com o app, o job de promoção e o dashboard |

## Opções de pipeline (Databricks Jobs, GitHub Actions ou qualquer CI)

O autor de negócio e o tech lead veem as mesmas telas, qualquer que seja a opção que roda o pipeline. O que muda é onde
as etapas de staging e produção rodam e onde a engenharia acompanha. Todas as opções rodam o mesmo comando,
`python -m citizenops promote`, publicam as mesmas pastas de bundle e gravam o mesmo resultado de etapa na tabela
`stage_runs`, que é o que o app espera. A demo rodou no Databricks Jobs e no GitHub Actions, e a página Deploys mostra
qual deles rodou cada etapa.

**Como a opção é escolhida.** É uma configuração para a instalação inteira, não uma por asset, e não fica no
`citizenops.yml`. A variável de bundle `orchestrator` (`jobs` ou `github_actions`, `jobs` por padrão) define o valor
inicial. Um tech lead ou um admin troca na página Pipeline do app; a escolha é salva na tabela de estado `kv` e, a partir
daí, substitui a variável do bundle. Cada promoção mantém a opção com que foi enviada, então uma troca só vale para as
promoções enviadas depois dela. Azure DevOps e Jenkins rodam com o app configurado em GitHub Actions, como descrito
abaixo.

| Opção | Staging e gate | Aprovação | Produção e certificação | Arquivos |
|---|---|---|---|---|
| Databricks Jobs | o job `CitizenOps · promote`, no commit que o app enviou para a `main` | no app | o mesmo job com `stage=prod`, no mesmo commit | `src/jobs/promote_job.py` e o job no `databricks.yml` |
| GitHub Actions | um workflow no pull request que o app abre | no app, que faz o merge do pull request | um workflow no merge para a `main` | `repo_template/.github/workflows/` |
| Azure DevOps ou Jenkins | um pipeline no pull request que o app abre | no app, que faz o merge do pull request | um pipeline no commit de merge | `repo_template/ci-examples/` (não testado) |

**Databricks Jobs.** Tudo fica no workspace. O app faz o commit do asset na `main`, com a analista como autora, e roda o
job serverless `CitizenOps · promote`, publicado pelo mesmo bundle do app, com a promoção, o asset, a etapa e o sha do
commit como parâmetros. O job lê a pasta do asset nesse commit pela API do GitHub, com o token do secret scope, publica
no staging, roda as regras e grava o resultado; a página da promoção aponta para a execução do job. Depois da aprovação,
o app roda o mesmo job com `stage=prod` no mesmo commit; o job publica e certifica o asset, e o app adiciona a tag Git.
As duas etapas rodam com a identidade de execução do job (por padrão, quem publicou o bundle). Não é preciso nenhum
runner, e nada fora do workspace precisa alcançá-lo, então uma lista de acesso por IP não atrapalha.

**GitHub Actions.** O CI da empresa roda as etapas, e o histórico de releases fica no GitHub. O app envia uma branch
`citizenops/<asset>-<promoção>` com a analista como autora e abre um pull request; um marcador oculto na descrição do
pull request diz ao workflow qual asset e qual promoção ele carrega. O `citizenops-staging.yml` roda nesse pull request
no ambiente `staging`: publica o checkout no staging, roda as regras, grava o resultado e comenta no pull request. Se o
gate falhar, o app comenta e fecha o pull request, e a próxima tentativa abre um novo. Na aprovação, o app faz o merge do
pull request com os trailers `CitizenOps-Promotion` e `CitizenOps-Asset` no commit de merge. O
`citizenops-production.yml` roda nesse push para a `main` no ambiente `production`, publica e certifica o asset e comenta
o resultado no pull request mergeado. Uma recusa fecha o pull request e apaga a branch. Cada ambiente do GitHub pode ter
o próprio service principal, então só o workflow na `main` tem credenciais de produção. Os runners hospedados pelo GitHub
não alcançam um workspace com lista de acesso por IP; a variável de repositório `CITIZENOPS_RUNNER` aponta os workflows
para um runner próprio. As variáveis e os secrets estão listados em
[`repo_template/README.md`](repo_template/README.md).

**Azure DevOps e Jenkins.** `repo_template/ci-examples/` tem um `azure-pipelines.yml` e um `Jenkinsfile` com as mesmas
duas etapas. O app continua no GitHub Actions, porque ainda abre e faz o merge dos pull requests, e os workflows em
`.github/` ficam desativados para que as etapas não rodem duas vezes. Cada pipeline roda
`python -m citizenops promote --from-commit HEAD`, que lê o asset, a promoção e a etapa dos trailers do CitizenOps no
commit (ou no segundo pai, quando o CI monta um commit de merge para o pull request), e registra a execução com o nome do
CI e um link para o build. O resultado vai para o resumo do build no Azure DevOps e para um artefato de build no Jenkins,
em vez de um comentário no pull request.

**Outros sistemas de CI.** Não há exemplos para outros sistemas de CI. O comando precisa de um checkout Git do repositório
de assets, de Python 3.10 ou mais novo e de credenciais do Databricks, e cada pasta de asset é um bundle padrão, então
outro CI que construa o repositório pode chamar o mesmo comando. Em todas as opções, o repositório de assets fica no
GitHub, porque o cliente Git do app usa a API do GitHub.

**O que muda para quem adotar.**

- Autores de negócio: nada. Com o GitHub Actions, a página da promoção também aponta para o pull request.
- Tech leads aprovam no app em todas as opções. Com o GitHub Actions, o pull request também traz os resultados do gate
  como comentários, e a aprovação aparece como o merge dele.
- A equipe de plataforma define onde as etapas rodam. O Databricks Jobs não precisa de nada além de [Como rodar](#como-rodar),
  porque o job vem com o app. O GitHub Actions precisa das variáveis do repositório, dos secrets de cada ambiente, de um
  runner que alcance o workspace e de regras de proteção no ambiente `production`; o `scripts/seed_repo.sh` já define
  `DATABRICKS_HOST` e cria os dois ambientes. Azure DevOps ou Jenkins precisam de um pipeline de `ci-examples/` com as
  credenciais, e dos workflows de `.github/` desativados.
- A identidade que roda a produção, a identidade de execução do job ou o service principal do CI, precisa das permissões
  listadas em [Como rodar](#como-rodar).
- O job do Databricks lê o `citizenops.yml` do bundle. O CI lê a cópia na raiz do repositório de assets, ao lado do
  núcleo em `.citizenops/`, ambos gravados pelo `scripts/seed_repo.sh`: rode o script de novo depois de mudar qualquer um dos dois.

**Quando escolher cada uma.**

- **Databricks Jobs**, quando a equipe de dados trabalha no Databricks e não tem uma plataforma de CI/CD própria, ou quando o
  workspace só aceita IPs conhecidos e não há runner próprio. Também é a configuração mais curta.
- **GitHub Actions**, quando a engenharia já governa as releases no GitHub (revisões, ambientes protegidos, auditoria) e
  quer um pull request para cada promoção.
- **Azure DevOps ou Jenkins**, quando essa é a ferramenta de CI da empresa. Comece pelos exemplos e teste no seu ambiente.

## O app

**Checar em dev.** As regras do staging rodam na definição de dev, lida com a identidade da analista, sem publicar nem
fazer commit. Os Genie spaces também recebem a nota do IQ Scan do Genie Workbench, e uma regra de "IQ mínimo" entra no gate.

![Checar em dev: 6 de 11, cinco regras para corrigir](docs/img/app-check-in-dev.jpg)

**Corrigir com IA.** Para uma metric view que falha, o LLM da instalação propõe um YAML corrigido. O CitizenOps confere
se a fonte e as medidas foram mantidas, cria uma cópia de trabalho no schema de estado e roda as regras de novo nela. A
analista vê o resumo, as regras antes e depois e o diff; ela aplica no dev e pode desfazer.

![Proposta de correção por IA com as regras antes e depois e o diff do YAML](docs/img/app-fix-with-ai.jpg)

**Git, staging e aprovação.** A página da promoção acompanha o asset pela exportação, pelo Git, pelo gate do staging, pela
aprovação do tech lead e pela produção. O tech lead aprova no app; o comentário vai para o registro.

![O commit com a analista como autora e o gate do staging](docs/img/app-git-and-staging.jpg)

![O tech lead aprova no app](docs/img/app-approval.jpg)

**Certificado em produção.** O objeto de produção, o dono de negócio, o aprovador, a versão e um link para o Catalog Explorer.

![Publicado e certificado em produção](docs/img/app-certified.jpg)

**Deploys.** As mesmas visões alimentam a página no app e o dashboard de AI/BI.

![Deploys: versões certificadas, mediana do tempo entre o envio e a certificação, taxa de aprovação na primeira tentativa](docs/img/app-deploys.jpg)

## Arquitetura do app

[Arquitetura](#arquitetura) mostra o caminho de um asset até a produção. Esta seção é para quem mantém ou adapta o app:
o que roda dentro do Databricks App, o que ele chama e com qual identidade.

![Arquitetura do app: o navegador, o login, os módulos do app, os serviços que ele chama e o executor da etapa](docs/img/app-architecture.svg)

**Frontend.** `src/app/web/` é React 18 com htm, carregado de `vendor/`, então não há etapa de build: um `app.js` com
rotas por hash, duas folhas de estilo e as fontes DM Sans e DM Mono. Os rótulos vêm de `/api/i18n/<lang>`; o seletor no
topo da barra lateral oferece inglês (o padrão) e português, e os catálogos em `src/citizenops/locales/` também têm espanhol.

| Tela | Rota | O que mostra |
|---|---|---|
| Meus assets | `#/assets` | os assets de dev de cada tipo, com a última promoção e a versão certificada; Checar em dev, Corrigir com IA e Enviar para produção. Uma caixa de busca filtra a lista no navegador por nome, descrição ou chave, sem diferenciar acentos nem maiúsculas, com as correspondências de nome primeiro e 20 assets por vez |
| Promoção | `#/promotions/<id>` | as cinco etapas, as regras de cada estágio, os commits, o pull request e o log; o tech lead aprova ou recusa aqui |
| Aprovações | `#/approvals` | as promoções esperando um tech lead, depois todas as promoções |
| Assets certificados | `#/catalog` | a versão certificada de cada asset, com dono, aprovador e um link para o objeto de produção |
| Deploys | `#/deploys` | os indicadores e as últimas execuções de etapa, com um link para o dashboard de AI/BI |
| Regras de governança | `#/rules` | as regras de cada tipo de asset; tech leads e admins ligam e desligam, mudam os parâmetros e adicionam regras em linguagem natural |
| Pipeline | `#/settings` | o orquestrador e os ambientes; tech leads e admins trocam o orquestrador |

**Backend.** `src/app/server/` usa o `ThreadingHTTPServer` da biblioteca padrão do Python, sem framework web, iniciado por
`python -m app.server.main`. Exportações, etapas, checagens e correções por IA rodam em threads de fundo, e o navegador
consulta o status deles.

| Módulo | O que faz |
|---|---|
| `main.py` | serve os arquivos web e as rotas JSON, confere o papel de cada requisição e devolve os erros em JSON |
| `pipeline.py` | o fluxo da promoção, Checar em dev, Corrigir com IA, a configuração do orquestrador e as leituras da página Deploys |
| `store.py` | as promoções em memória para a interface, gravadas na tabela `promotions` a cada 1,5 s, e caches curtos das listagens de dev, das regras e do registro |
| `gitclient.py` | cliente REST do GitHub: repositório, commits, branches, pull requests, comentários, merges, tags e execuções de workflow |
| `roles.py` | quem é tech lead ou admin |
| `config.py` | carrega o `citizenops.yml` e as variáveis de ambiente dos recursos do app |

| Rota | O que faz |
|---|---|
| `GET /api/me` | o usuário, o papel, a empresa, os ambientes e o orquestrador |
| `GET /api/assets?type=` | os assets de dev de um tipo, com a última promoção e a versão certificada |
| `POST` e `GET /api/check` | inicia Checar em dev e devolve o resultado |
| `POST` e `GET /api/fix`, `POST /api/fix/apply`, `POST /api/fix/undo` | Corrigir com IA: propor, ler, aplicar no dev, desfazer |
| `POST /api/promote` | Enviar para produção |
| `GET /api/promotions`, `GET /api/promotions/<id>` | as promoções, com as etapas e os logs |
| `POST /api/promotions/<id>/decide` | aprovar ou recusar (tech lead) |
| `GET /api/registry`, `GET /api/deploys`, `GET /api/overview` | os assets certificados, a página Deploys e os contadores de Aprovações |
| `GET` e `POST /api/rules`, `POST /api/rules/delete` | ler e mudar as regras (mudanças por um tech lead ou admin) |
| `POST /api/settings` | trocar o orquestrador (tech lead ou admin) |

O app importa o mesmo núcleo, `src/citizenops/`, que o job e o CI rodam.

**Autenticação.**

- O Databricks Apps faz o login do usuário e repassa o e-mail e um token on-behalf-of (`X-Forwarded-Email` e
  `X-Forwarded-Access-Token`), com os escopos `sql` e `dashboards.genie` que o `user_api_scopes` do `databricks.yml` pede.
- O token do usuário lista e exporta as metric views e os Genie spaces no dev, inclusive a exportação para Checar em dev,
  e aplica ou desfaz uma correção por IA. Se uma chamada com o token do usuário falhar, o app registra o erro e repete a
  chamada com o service principal. Os dashboards sempre usam o service principal (veja [Limitações](#limitações)).
- O service principal do app roda o resto: as tabelas de estado, as regras de Checar em dev, a chamada ao LLM e a cópia de
  trabalho da Correção com IA, e o disparo dos jobs. As chamadas ao Git usam o token do GitHub do secret scope, com a
  analista como autora do commit.
- Com `demo_personas: false`, o papel vem do login: o e-mail, ou um dos grupos de workspace da pessoa, precisa estar em
  `roles.tech_leads` ou `roles.admins`, e ninguém aprova a própria promoção. Com `demo_personas: true`, o seletor "Ver como"
  da barra lateral envia o papel em um header `X-Role` e o servidor aceita, então quem consegue abrir o app pode agir como
  tech lead. Use isso só em demos e workshops.

**Serviços.**

- **Warehouse SQL e tabelas de estado.** O recurso `sql-warehouse` (`DATABRICKS_WAREHOUSE_ID`) roda cada instrução pela
  Statement Execution API (`sql.py`), do mesmo jeito no app, no job e no CI. O estado fica em `<catalog>.<state_schema>` e
  é criado quando o app inicia: `promotions` (um documento JSON por promoção, gravado pelo app), `stage_runs` (uma linha por
  execução de etapa, gravada pelo job ou pelo CI), `deployments` (o objeto de cada asset em cada ambiente), `registry`
  (versões certificadas), `rules` (a configuração das regras e as regras em linguagem natural) e `kv` (o orquestrador e as
  correções por IA salvas). As views `vw_promotions`, `vw_stage_runs` e `vw_rule_failures` alimentam a página Deploys e o dashboard.
- **Endpoint do LLM.** O recurso `llm` (`CITIZENOPS_LLM`, variável de bundle `llm_endpoint`) é chamado pelo Model Serving
  para a Correção com IA, com as regras que falharam, as colunas marcadas como dado pessoal, as chaves estrangeiras
  declaradas e o YAML, com temperatura 0 e até três tentativas; as checagens sobre a proposta estão descritas em
  [O app](#o-app). As regras em linguagem natural chamam o mesmo endpoint com `ai_query` no warehouse.
- **Verificação de regras.** `rules.py` guarda as regras padrão de cada tipo de asset, e a tabela `rules` guarda o que os
  tech leads e admins mudaram. O `gate()` de cada adaptador verifica as regras fixas, o `ai_rules()` verifica as regras em
  linguagem natural, e os Genie spaces também recebem o IQ Scan. O mesmo código roda em três pontos: Checar em dev (sem as
  regras de referências de dev e de precisão em benchmark), staging (todas as regras ativas) e produção (só o que pode
  quebrar entre ambientes: dependências, fontes governadas, referências de dev, medidas e consultas que rodam, widgets ligados
  aos datasets).
- **Git.** O recurso `github-token` (`GIT_TOKEN`) e o `git.repo` dão ao `gitclient.py` o repositório de assets, que ele cria
  se não existir. Cada envio é um commit pela Git Data API, com autoria da analista e commit feito pela conta do token. O job
  do Databricks lê os arquivos de volta nesse commit com o `source.py`.
- **Jobs e bundles.** O recurso `job` (`CITIZENOPS_JOB_ID`, CAN MANAGE RUN) permite ao app disparar o
  `CitizenOps · promote` e ver quando uma execução terminou sem resultado. O executor da etapa publica Genie spaces e
  dashboards com o `bundle.py`: ele grava a pasta do asset em um diretório temporário e roda
  `databricks bundle deploy -t <env>` e `databricks bundle summary`, com a CLI no PATH ou uma cópia fixada, com a mesma
  identidade do cliente do SDK. O estado do bundle fica em `bundle_root`, compartilhado pelo job, pelo CI e pelas pessoas.
- **Tags.** O `certify()` de cada adaptador roda na etapa de produção, com a identidade do job ou do CI, e não no app. Uma
  metric view recebe `GRANT SELECT` para o `consumers_group` e um `SET TAG ON TABLE` por tag. Um Genie space ou dashboard
  recebe CAN RUN para o `consumers_workspace_group` pela Permissions API e suas tags pela Workspace Entity Tag Assignments
  (`/api/2.0/entity-tag-assignments`, tipos de entidade `geniespaces` e `dashboards`), o que atualiza uma tag que uma versão
  anterior deixou e tenta de novo quando a API informa uma mudança concorrente. As tags são
  `system.certification_status` = `certified`, `business_owner`, `business_area`, `approved_by` e `citizenops_version`. O app
  então adiciona a tag Git `<name>/v<version>`.

**Fluxo de uma promoção.**

1. `POST /api/promote` chega a `pipeline.new_promotion()`, que recusa uma segunda promoção de um asset já em andamento,
   numera a tentativa, registra o orquestrador e continua em uma thread de fundo.
2. **Exportação.** O `export()` do adaptador lê a definição de dev com o token do usuário e devolve o `asset.json` e a
   definição. Para os Genie spaces e dashboards, o `bundle.scaffold()` adiciona o `databricks.yml` e uma definição por
   alvo, que o `render.py` aponta de dev para staging e produção.
3. **Git.** O `gitclient.py` faz o commit da pasta do asset (por exemplo `assets/metric_views/mv_returns/`) na `main`
   (Databricks Jobs) ou numa branch nova com pull request (GitHub Actions).
4. **Staging.** O app dispara o job, ou espera o workflow. O executor chama `python -m citizenops promote`, que lê os
   arquivos no commit (`source.py`) e chama `promote.run_stage()`: o `deploy()` do adaptador, o `gate()` dele e o
   `state.record_run()`.
5. **Espera.** O app lê `stage_runs` a cada 4 segundos e confere a execução do job ou do workflow, então uma execução que
   terminou sem resultado falha a promoção em vez de deixá-la esperando. Ele desiste depois de 30 minutos para um job e de
   45 para um workflow.
6. **Resultado do gate.** Um gate reprovado rejeita a promoção; um gate aprovado espera um tech lead.
7. **Decisão.** `POST /api/promotions/<id>/decide`. Uma aprovação faz o merge do pull request (GitHub Actions) e dispara a
   etapa de produção, onde o `run_stage()` roda a checagem de novo, chama o `certify()` do adaptador e adiciona a versão ao
   `registry`. Depois, o app marca o commit com a tag Git e marca a promoção como certificada.
8. **Reinícios.** As promoções estão na tabela `promotions`, então, depois de um reinício, o `pipeline.resume()` volta a
   esperar qualquer etapa que estava rodando.

**Configuração por empresa.** O que vai no `src/citizenops.yml` está em [Como adaptar](#como-adaptar). O `config.py` lê o
arquivo quando o app inicia (ou o arquivo indicado em `CITIZENOPS_CONFIG_FILE`); o job lê o mesmo arquivo do bundle, e o
CI lê a cópia no repositório de assets. Os valores que pertencem à implantação vêm do `databricks.yml` como variáveis de
ambiente: o warehouse (`DATABRICKS_WAREHOUSE_ID`) e o endpoint do LLM (`CITIZENOPS_LLM`), que substituem os do arquivo, o
job (`CITIZENOPS_JOB_ID`), o token do GitHub (`GIT_TOKEN`), o orquestrador inicial (`CITIZENOPS_ORCHESTRATOR`) e o
dashboard de deploys (`CITIZENOPS_DEPLOYS_DASHBOARD_ID`). `CITIZENOPS_REPO`, `CITIZENOPS_TECH_LEADS`, `CITIZENOPS_ADMINS` e
`CITIZENOPS_DEMO_PERSONAS` substituem as chaves correspondentes sem editar o arquivo. O que tech leads e admins mudam no app,
as regras e o orquestrador, fica nas tabelas de estado, não no arquivo.

## Como rodar

É preciso um workspace com Unity Catalog, serverless, Databricks Apps e um endpoint do Model Serving para o LLM, a
[Databricks CLI](https://docs.databricks.com/dev-tools/cli/install.html) e um repositório GitHub para os assets, com um
token que possa fazer push nele.

```bash
git clone https://github.com/anasanchezss9/citizenops.git
cd citizenops

# 1. Descreva a empresa em src/citizenops.yml: catálogo, warehouse_id, ambientes, schemas de origem, papéis,
#    personas (demo_personas: true deixa uma pessoa fazer o papel de analista e de tech lead) e git.repo.

# 2. O token do GitHub vai para um secret scope que o app lê
databricks secrets create-scope citizenops -p <profile>
databricks secrets put-secret citizenops github-token -p <profile>

# 3. App, job de promoção e dashboard de deploys (~2 min)
V="--var catalog=<catalog> --var warehouse_id=<warehouse_id>"
databricks bundle deploy -p <profile> $V
databricks bundle run citizenops -p <profile> $V

# 4. Repositório de assets com os workflows e os exemplos de CI, e os dados fictícios do BricksStore e os assets de dev
python3 -m venv .venv && .venv/bin/pip install -r src/requirements.txt requests pytest
scripts/seed_repo.sh <owner/repo> https://<workspace>.cloud.databricks.com
DATABRICKS_CONFIG_PROFILE=<profile> .venv/bin/python scripts/demo_data.py
DATABRICKS_CONFIG_PROFILE=<profile> .venv/bin/python scripts/demo_assets.py
```

Conceda ao service principal do app leitura nos schemas de dev e de origem, e direitos completos no schema de estado. A
identidade que roda a produção (o dono do job ou o service principal do CI) precisa da permissão ASSIGN na tag governada
`system.certification_status`: as metric views são marcadas com `SET TAG`, e os Genie spaces e dashboards com a
[API de atribuição de tags de entidade do workspace](https://docs.databricks.com/api/workspace/workspaceentitytagassignments).

Antes de apresentar, o `scripts/demo_reset.py` devolve a `mv_returns` ao início (com falha no dev, nunca enviada), e
`CITIZENOPS_APP=<url do app> scripts/e2e.py jobs` roda a jornada inteira pela API: a metric view com falha, a correção por
IA, a aprovação, e depois o Genie space e o dashboard. `.venv/bin/python -m pytest tests` roda os testes unitários.

Para rodar as etapas no GitHub Actions, no Azure DevOps ou no Jenkins em vez do job do Databricks, veja
[Opções de pipeline](#opções-de-pipeline-databricks-jobs-github-actions-ou-qualquer-ci).

## Como adaptar

Nada sobre o BricksStore está no código: a empresa fica em `src/citizenops.yml`.

- **Ambientes.** Cada um de `dev`, `staging` e `prod` tem um schema e uma pasta no workspace, e pode ter o próprio catálogo.
  Os nomes de staging podem levar um sufixo (`[staging]`) para que ninguém os confunda com produção.
- **Papéis.** `tech_leads` e `admins` recebem usuários ou grupos do workspace. Com `demo_personas: false`, o papel vem do
  login e ninguém aprova a própria promoção.
- **Regras.** Cada tipo de asset tem regras padrão (nomes, descrições, sinônimos, formatos, nenhuma coluna com tag de dado
  pessoal, fontes certificadas, joins apoiados em chaves estrangeiras, medidas que rodam, cada dependência já em produção).
  Os administradores ligam e desligam, e adicionam regras em linguagem natural, verificadas pelo LLM, no app.
- **Orquestrador.** Databricks Jobs ou GitHub Actions, escolhido no app, ou Azure DevOps e Jenkins a partir dos exemplos:
  veja [Opções de pipeline](#opções-de-pipeline-databricks-jobs-github-actions-ou-qualquer-ci).
- **Idioma.** O app abre em inglês e o seletor oferece o português. Os resultados do gate, os comentários dos pull requests e as
  respostas do LLM (a correção por IA e as regras em linguagem natural) seguem o `language` do `citizenops.yml` (`en`, `pt` ou
  `es`), não o seletor.

## Como foi feito com IA

Cursor com Claude foi o agente de código, e operou o workspace pela Databricks CLI. O ciclo foi o mesmo em cada passo:
definir a história e o critério de aceite, deixar o agente construir e rodar, e manter o passo só quando a execução no
workspace comprovava. O `scripts/e2e.py` faz as mesmas chamadas de API da interface, então cada mudança foi verificada de
ponta a ponta no Databricks Jobs e no GitHub Actions. O vídeo da demo foi gravado com Playwright no app publicado e montado
com ffmpeg, com as cenas cortadas no ritmo da narração.

## Decisões e trade-offs

- **Bundles padrão por asset.** Cada Genie space e dashboard vive na própria pasta com um `databricks.yml`, então qualquer
  engenheiro ou CI pode publicar a mesma pasta na mão. As metric views são publicadas com SQL até que os bundles as suportem.
- **O orquestrador é uma escolha, não o produto.** Todo orquestrador grava o mesmo resultado de etapa nas tabelas de estado,
  e o app só espera por ele.
- **Estado em Delta, não em um banco separado.** As promoções com as aprovações, as execuções de etapa, as implantações, o
  registro certificado, as regras e as configurações do app ficam em tabelas Delta no schema de estado do Unity Catalog
  ([Arquitetura do app](#arquitetura-do-app) lista as tabelas). Elas são governadas como qualquer outra tabela, com
  permissões, linhagem e histórico para auditorias; o dashboard de deploys e o executor da etapa (o job do Databricks ou o
  GitHub Actions) as leem direto pelo warehouse SQL, sem sincronização; e não há um banco extra para provisionar. As regras
  mudam raramente, e o app as guarda em cache por 30 segundos. O custo é velocidade e concorrência: cada gravação de estado é
  uma instrução SQL no warehouse (um MERGE para uma promoção) que leva segundos, e gravações simultâneas podem conflitar, o
  que o app repete. Para instalações com muitas promoções ao mesmo tempo, o próximo passo natural é um backend Lakebase
  (Postgres gerenciado) para o estado das promoções, com gravações em milissegundos e controle de concorrência por linha,
  sincronizado de volta ao Unity Catalog para o dashboard. O CitizenOps ainda não tem esse backend.
- **A identidade do autor no dev, o service principal na produção.** Exportações e correções por IA rodam como a analista;
  staging e produção rodam como o service principal do job ou do CI.
- **A IA propõe, as regras decidem.** Uma correção por IA só é oferecida depois de passar nas regras numa cópia de trabalho,
  e a analista a aplica ela mesma.
- **Reusar em vez de reconstruir.** O IQ Scan em `src/citizenops/iq_scan/` é copiado, sem mudança de lógica, do
  [Genie Workbench](https://github.com/databricks-solutions/databricks-genie-workbench), então a nota é a mesma que as pessoas
  veem lá. Em produção, o [GenieOps](https://github.com/vivian-xie-db/GenieOps) pode monitorar o Genie space certificado, e as
  correções que ele recomenda voltam pelo CitizenOps.

## Limitações

- Protótipo de hackathon (hackathon Databricks Q4 2026), não usado em ambiente de produção.
- Um workspace por instalação; os ambientes são catálogos, schemas e pastas dentro desse workspace.
- Os dashboards são exportados com o service principal do app, então o app precisa de permissão de edição na pasta de dev.
- A correção por IA cobre as metric views; os benchmarks dos Genie spaces levam minutos, então a regra de precisão vem desligada por padrão.
- Os pipelines de Azure DevOps e Jenkins são exemplos não testados.
- `src/citizenops/iq_scan/` está sob a DB License do repositório de origem ([`LICENSE.md`](src/citizenops/iq_scan/LICENSE.md)).
