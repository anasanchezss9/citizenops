# BricksStore · Métricas criadas pelo negócio que podem ser usadas com segurança

> **Português.** Versão principal em inglês: [README.md](README.md). O app abre em inglês; o seletor
> no topo da barra lateral oferece português. Os detalhes técnicos estão em inglês, em
> [docs/technical-details.md](docs/technical-details.md).

A BricksStore (varejista fictícia) deixa as equipes de negócio criarem as próprias metric views, Genie
spaces e dashboards. O problema vem depois: um rascunho e a versão oficial ficam lado a lado, uma cópia
envelhece, e ninguém sabe em qual confiar. Isso pesa mais quando o Genie One responde a partir de todos os
ativos que a pessoa pode acessar, então um rascunho pode virar a fonte de uma resposta. A saída usual é um
engenheiro que versiona, testa e publica cada mudança, e o autor espera na fila.

O CitizenOps põe esse caminho de engenharia atrás de um botão, "Enviar para produção". Ele versiona o ativo
no Git com o nome do autor, publica no staging com bundles padrão do Databricks, roda as regras de
governança, pede aprovação do tech lead no app e, então, publica, certifica e marca o ativo no Unity Catalog.
O autor nunca mexe em Git nem em YAML. Cada envio é um commit, então o tech lead revisa as regras e a
definição, não uma pasta de cópias.

Tudo roda em dados sintéticos: a empresa, os ativos, os dados e as pessoas são fictícios.

> **Idioma.** O app abre em inglês; o seletor no topo da barra lateral oferece português (e espanhol nos
> catálogos). Os resultados do gate, os comentários do pull request e as respostas do LLM (correções por IA e
> regras em linguagem natural) seguem a configuração `language` de `src/citizenops.yml` (`en`, `pt` ou `es`),
> não o seletor.

Um minuto e meio do app ([vídeo, MP4](docs/media/citizenops-90s.mp4), narrado em inglês): uma metric view que
falha em cinco regras, uma delas uma coluna marcada como dado pessoal, recebe uma correção por IA, passa nas
11 regras e segue para a aprovação e a certificação no Unity Catalog.

## Resultados

Números da página Deploys do app de demo, no workspace sintético na data da captura (29/12/2026), e da
execução da metric view na demo:

| Medida | Resultado |
|---|---|
| Regras na metric view com erro | 6 de 11 passam; cinco falham, uma delas por dado pessoal |
| Regras depois da correção por IA | 11 de 11 passam, com o diff para o analista aplicar |
| Tempo mediano do envio até a certificação | 2 min |
| Versões certificadas em produção | 9 (4 ativos listados: 2 metric views, 1 Genie space, 1 dashboard) |
| Execuções de stage registradas | 19; 100% passaram no staging na primeira tentativa |

São medidas das execuções de teste da demo, não da operação de uma empresa.

## Arquitetura

![Arquitetura: os ativos do analista em dev, o app CitizenOps com checagem, correção por IA, envio e aprovação, o endpoint do LLM, o repositório de ativos no GitHub, o stage runner em staging e produção, e os consumidores](docs/img/arquitetura.svg)

1. **Checar em dev.** O app lê a definição de dev com a identidade do analista e roda as regras de staging
   sem publicar nem fazer commit.
2. **Corrigir com IA.** O LLM propõe um YAML corrigido; o app mantém a origem e as medidas, roda as regras de
   novo numa cópia de trabalho e mostra o diff. O analista aplica em dev.
3. **Git e staging.** Enviar para produção faz o commit do ativo com o analista como autor. O stage runner
   publica em staging com bundles e roda o gate.
4. **Aprovação.** O tech lead lê os resultados do gate e a definição, e aprova ou recusa no app.
5. **Certificado em produção.** O stage runner publica o commit aprovado, compartilha com o grupo de
   consumidores e define a tag `system.certification_status`, com dono, aprovador e versão. O app adiciona
   uma tag no Git.
6. **Pronto para o Genie One.** Só a versão certificada é compartilhada, então o Genie One pode priorizá-la. A
   demo para na certificação.

O stage runner é, por padrão, um job serverless do Databricks (`CitizenOps · promote`); o mesmo comando roda no
GitHub Actions, e há exemplos para Azure DevOps e Jenkins. As opções de pipeline, os módulos e rotas do app e
como adaptar a instalação estão em [docs/technical-details.md](docs/technical-details.md).

## O app

**Meus ativos.** As metric views, Genie spaces e dashboards do analista em dev, com o status de cada ativo em
dev, staging e produção, e as ações Checar em dev, Enviar para produção e Abrir.

![Meus ativos: as metric views em dev com o status em staging e produção](docs/img/app-assets.png)

**Deploys.** Versões certificadas, tempo mediano do envio até a certificação, taxa de aprovação no staging na
primeira tentativa e as regras que mais bloqueiam. As mesmas visões alimentam um dashboard AI/BI.

![Página Deploys: 9 versões certificadas, tempo mediano do envio até a certificação de 2 min, 100% aprovados no staging na primeira tentativa](docs/img/app-deploys-en.png)

**Ativos certificados.** O que está em produção: o objeto, o dono de negócio, o aprovador, a versão e um link
para o Catalog Explorer.

![Ativos certificados: duas metric views, um Genie space e um dashboard em produção](docs/img/app-certified-assets.png)

## Como rodar

Precisa de um workspace com Unity Catalog, serverless, Databricks Apps e um endpoint de Model Serving para o LLM,
a [CLI do Databricks](https://docs.databricks.com/dev-tools/cli/install.html) e um repositório no GitHub para os
ativos, com um token que possa fazer push nele.

```bash
# 1. Clone e descreva a empresa em src/citizenops.yml: catalog, warehouse_id, ambientes,
#    schemas de origem, papéis, personas (demo_personas: true deixa uma pessoa fazer o papel de analista e
#    de tech lead) e git.repo.
git clone https://github.com/anasanchezss9/citizenops.git && cd citizenops

# 2. O token do GitHub vai para um secret scope que o app lê
databricks secrets create-scope citizenops -p <perfil>
databricks secrets put-secret citizenops github-token -p <perfil>

# 3. App, job de promoção e dashboard de Deploys (cerca de 2 minutos)
V="--var catalog=<catalogo> --var warehouse_id=<warehouse_id>"
databricks bundle deploy -p <perfil> $V
databricks bundle run citizenops -p <perfil> $V

# 4. Repositório de ativos com os workflows e exemplos de CI, depois os dados e ativos de dev fictícios
python3 -m venv .venv && .venv/bin/pip install -r src/requirements.txt requests pytest
scripts/seed_repo.sh <owner/repo> https://<workspace>.cloud.databricks.com
DATABRICKS_CONFIG_PROFILE=<perfil> .venv/bin/python scripts/demo_data.py
DATABRICKS_CONFIG_PROFILE=<perfil> .venv/bin/python scripts/demo_assets.py

# 5. Antes de apresentar: volta a metric view com erro ao início e roda a jornada pela API
DATABRICKS_CONFIG_PROFILE=<perfil> .venv/bin/python scripts/demo_reset.py
CITIZENOPS_APP=<url-do-app> .venv/bin/python scripts/e2e.py jobs
.venv/bin/python -m pytest tests
```

Dê à service principal do app leitura nos schemas de dev e de origem e direitos completos no schema de estado. A
identidade que roda a produção (o dono do job ou a service principal do CI) precisa da permissão ASSIGN na tag
governada `system.certification_status`. Para rodar os stages no GitHub Actions, Azure DevOps ou Jenkins, veja
[docs/technical-details.md](docs/technical-details.md#pipeline-options-databricks-jobs-github-actions-or-any-ci).

## Como foi construído

O Cursor com o Claude foi o agente de código, e operou o workspace pela CLI do Databricks. O ciclo foi o mesmo em
cada passo: definir a história e o critério de aceite, deixar o agente construir e rodar, e manter o passo só
quando a execução no workspace o sustentava. `scripts/e2e.py` faz as mesmas chamadas de API que a interface, então
cada mudança foi testada de ponta a ponta no Databricks Jobs e no GitHub Actions. O vídeo da demo foi gravado com
Playwright no app publicado e montado com ffmpeg, com as cenas cortadas no ritmo da narração.

As decisões que moldaram o resultado:

- **Bundles padrão por ativo.** Cada Genie space e dashboard vive na própria pasta, com um `databricks.yml`, então
  qualquer engenheiro ou CI pode publicar a mesma pasta à mão. Metric views são publicadas com SQL até os bundles
  as suportarem.
- **O orquestrador é uma escolha, não o produto.** Todo orquestrador grava o mesmo resultado de stage nas tabelas
  de estado, e o app só espera por ele.
- **Estado em Delta, não em outro banco.** Promoções, aprovações, execuções de stage e o registro de certificados
  ficam no Unity Catalog, então ganham permissões, linhagem e histórico sem outro sistema para provisionar. O custo
  é velocidade: cada gravação é um statement no warehouse, que leva segundos, e gravações simultâneas podem entrar
  em conflito, o que o app repete. Para muitas promoções ao mesmo tempo, o próximo passo seria um backend no
  Lakebase, que o CitizenOps ainda não tem.
- **Identidade do autor em dev, service principal em produção.** Exportações e correções por IA rodam como o
  analista; staging e produção rodam como a service principal do job ou do CI.
- **A IA propõe, as regras decidem.** Uma correção por IA só é oferecida depois de passar nas regras numa cópia de
  trabalho, e o próprio analista a aplica.
- **Reuso em vez de reconstrução.** O IQ Scan em `src/citizenops/iq_scan/` é copiado sem mudança de lógica do
  [Genie Workbench](https://github.com/databricks-solutions/databricks-genie-workbench), então a nota é a mesma que
  as pessoas veem lá.

## Ressalvas

- Protótipo de hackathon (hackathon Databricks Q4 2026), não rodado em ambiente de produção.
- Um workspace por instalação; os ambientes são catálogos, schemas e pastas nesse workspace.
- Os dashboards são exportados com a service principal do app, então o app precisa de acesso de edição à pasta de dev.
- A correção por IA cobre metric views; os benchmarks do Genie levam minutos, então a regra de precisão vem
  desligada por padrão.
- Os pipelines de Azure DevOps e Jenkins são exemplos não testados.
- `src/citizenops/iq_scan/` está sob a DB License do repositório de origem
  ([`LICENSE.md`](src/citizenops/iq_scan/LICENSE.md)).
