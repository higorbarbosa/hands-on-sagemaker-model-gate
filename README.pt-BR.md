# Hands-on | Versionamento de modelos e eventos de aprovação com SageMaker Model Registry e Amazon EventBridge

[English](README.md) · **ModelGate** · AIP-C01 · Skill 1.2.4

Quando alguém pede um reembolso pelo chat, a equipe de atendimento precisa encaminhar o chamado a quem pode resolver o problema. Um classificador consegue fazer essa triagem em uma fração de segundo. À medida que a equipe melhora o modelo, também precisa saber qual versão está pronta para atender clientes de verdade.

Imagine que a versão mais recente acerte mais chamados, mas demore quase dois segundos para responder. O chat reserva meio segundo para a triagem. Você colocaria essa versão em produção? Onde a pessoa do próximo turno encontraria a sua decisão?

O **SageMaker Model Registry** reúne versões de um modelo e permite registrar uma decisão para cada uma. Vamos avaliar três candidatas e acompanhar o caminho de uma decisão até a notificação. Esse mesmo processo serve para revisar uma nova versão de um modelo de linguagem ou de um adaptador.

## Conhecendo o ModelGate

O ModelGate é o fluxo que a equipe de atendimento usa para revisar versões antes de liberá-las. Você assume o papel de revisor. Neste exercício, a equipe exige **pelo menos 85% de acurácia**, **latência de até 500 ms** e **custo baixo**. Entre as versões que atendem aos três critérios, a equipe prefere a mais precisa. Duas versões podem ser aprovadas mesmo que apenas uma seja a primeira opção.

Os arquivos contêm pequenas regras de triagem por palavra-chave. As métricas são fictícias e já vêm preenchidas. Os registros, as decisões e os eventos da AWS são reais. Não precisamos de treinamento, GPU, domínio do Studio nem endpoint de inferência. Aprovar significa liberar uma candidata para a próxima etapa. O tráfego de produção continua como estava.

## Arquitetura | Do Model Registry à notificação pelo SNS

![O caminho de uma revisão, do artefato versionado à caixa de entrada da equipe.](architecture/1-pt.png)

*O caminho de uma revisão, do artefato versionado à caixa de entrada da equipe.*

1. O **Amazon S3** guarda um arquivo compactado por versão. Cada arquivo tem uma chave própria.
2. O **SageMaker Model Registry** guarda a referência ao S3 e as métricas de exemplo. Você decide se aprova cada versão.
3. O **Amazon EventBridge** filtra os pacotes concluídos do grupo ModelGate com status Approved ou Rejected.
4. A função **AWS Lambda** confere o evento e monta uma mensagem curta. Seu papel permite publicar no tópico do lab e gravar logs.
5. O **Amazon SNS** encaminha a mensagem aos assinantes do tópico.
6. O **Amazon SQS** guarda a notificação para você conferir o conteúdo sem usar um e-mail pessoal.

<details>
<summary>Flow / Fluxo</summary>

```mermaid
flowchart LR
 subgraph AWS[us-east-1]
 S3 -->|URI| Registry --> EventBridge --> Lambda --> SNS --> SQS
 Lambda --> CloudWatch
 end
 Reviewer -->|Manual| Registry
```
</details>

## Pré-requisitos

- [ ] Entre no [console AWS](https://console.aws.amazon.com/) com um usuário de laboratório e escolha **US East (N. Virginia)**. Use um ambiente de testes em que os nomes abaixo estejam livres.
- [ ] Confira o acesso ao CloudShell, S3, grupos e pacotes do SageMaker, Lambda, regras do EventBridge, SNS, SQS e CloudWatch Logs. Se você não puder criar papéis IAM, peça a um administrador para preparar o papel de execução. Seu usuário precisa poder passar esse papel ao Lambda.
- [ ] Reserve de 40 a 60 minutos. Use o CloudShell padrão do navegador com Python 3 e Boto3. Não é preciso instalar nada no computador nem criar chaves de acesso.

**Custo estimado** inferior a US$ 1 para uma execução curta em us-east-1 com três arquivos pequenos e limpeza imediata. Você não precisa de treinamento, domínio do Studio ou endpoint. Confira os preços na sua conta antes de começar.

## Conhecendo a estrutura do projeto

📂 **code/** — Abra os arquivos em outra aba. O primeiro script roda no CloudShell. Já a função só executa quando é chamada. Os arquivos JSON configuram permissões, filtram eventos e permitem testar um caso negativo.

- 📄 [registry.py](code/registry.py) — artefatos no S3, registro e revisão manual.
- 📄 [lambda_function.py](code/lambda_function.py) — código da função de notificação.
- 📄 [publish.json](code/publish.json) · [pattern.json](code/pattern.json) — permissão IAM e filtro de eventos.
- 📄 [pending.json](code/pending.json) — entrada de teste da Lambda.

## O que você vai criar?

| Recurso | Nome | Para que serve |
|---|---|---|
| Papel IAM | ModelGateExecution | Dá à Lambda acesso aos logs e ao tópico. |
| Bucket S3 | modelgate-… | Guarda os arquivos de cada versão em uma pasta própria. |
| Grupo de pacotes do SageMaker | ModelGate | Reúne os três registros para revisão. |
| Tópico SNS e fila SQS | ModelGate | O tópico distribui os avisos e a fila permite lê-los quando você quiser. |
| Função Lambda | ModelGate | Confere o evento e monta a notificação. |
| Regra do EventBridge | ModelGate | Encaminha as decisões à Lambda. |
| Grupo do CloudWatch Logs | /aws/lambda/ModelGate | Registra o que a função enviou. |

## Passo a passo

### 1. Dê à Lambda permissão para enviar os avisos

Em **IAM → Roles → Create role**, escolha **AWS service** e selecione **Lambda** no serviço e no caso de uso. Assim a função poderá assumir esse papel.

![O Lambda será o serviço autorizado a assumir o papel.](images/infra-console-01.png)

*O Lambda será o serviço autorizado a assumir o papel.*

Clique em **Next** e marque a política **AWSLambdaBasicExecutionRole**. Confira o nome completo. É ela que permite à função gravar logs no CloudWatch.

![Permissões básicas de registro de logs.](images/infra-console-02.png)

*Permissões básicas de registro de logs.*

Avance, digite `ModelGateExecution` e clique em **Create role**.

![Confira o nome antes de salvar.](images/infra-console-03.png)

*Confira o nome antes de salvar.*

Abra o papel e escolha **Add permissions → Create inline policy**. Ainda falta autorizar a publicação no SNS.

![A política ficará vinculada a esse papel.](images/infra-console-04.png)

*A política ficará vinculada a esse papel.*

Na aba **JSON**, substitua o conteúdo pelo [publish.json](code/publish.json). Troque `ACCOUNT_ID` pelos 12 dígitos da sua conta AWS. Já sabemos o nome e a região do tópico que vamos criar.

![A permissão de publicação vale apenas para o tópico ModelGate.](images/infra-console-05.png)

*A permissão de publicação vale apenas para o tópico ModelGate.*

Clique em **Next**, use o nome `ModelGatePublish` e confirme em **Create policy**.

![Revise a permissão do SNS.](images/infra-console-06.png)

*Revise a permissão do SNS.*

### 2. Prepare um bucket privado no S3

Em **S3 → Create bucket**, escolha **General purpose**. Comece com `modelgate-` e acrescente um sufixo exclusivo em minúsculas. Anote o nome para os próximos passos.

![Cada aluno precisa de um nome exclusivo.](images/infra-create-07.png)

*Cada aluno precisa de um nome exclusivo.*

Mantenha **ACLs disabled** e **Block all public access** marcado. Deixe o versionamento desativado. Usaremos três chaves diferentes para você enxergar cada versão separadamente.

![Os arquivos permanecem privados.](images/infra-create-08.png)

*Os arquivos permanecem privados.*

Escolha **SSE-S3** e clique em **Create bucket**. Se aparecer um aviso sobre criptografia, confira a configuração antes de enviar arquivos.

![O próprio S3 gerencia as chaves.](images/infra-create-09.png)

*O próprio S3 gerencia as chaves.*

### 3. Registre três versões pelo console

Abra o **CloudShell** na barra superior em `us-east-1`. Substitua o nome de exemplo abaixo. Procure `AES256` antes de continuar. Se a consulta falhar, confira o nome e suas permissões.

```bash
export B=modelgate-your-unique-suffix
aws s3api get-bucket-encryption --bucket "$B"
python3 -c 'import boto3; print(boto3.__version__)'
```

![Confira a criptografia e a versão do SDK para Python.](images/infra-create-10.png)

*Confira a criptografia e a versão do SDK para Python.*

Baixe e leia o script. Execute `register` uma única vez. Ele cria três arquivos compactados com um `rules.json` em cada um, envia os arquivos ao S3 e registra o endereço e as métricas de exemplo nos metadados de cada pacote.

```bash
mkdir modelgate124 && cd modelgate124
curl -fsSLO https://raw.githubusercontent.com/higorbarbosa/hands-on-sagemaker-model-gate/main/code/registry.py
cat registry.py
python3 registry.py register "$B"
```

![Completed indica que o registro terminou.](images/infra-create-11.png)

*Completed indica que o registro terminou.*

Mas alguém já aprovou essas versões? Compare o registro com o conteúdo do bucket.

```bash
python3 registry.py list
aws s3 ls "s3://$B/" --recursive
```

![Os três pacotes ainda aguardam aprovação manual.](images/infra-create-12.png)

*Os três pacotes ainda aguardam aprovação manual.*

Em **S3 → Buckets**, abra a aba **Objects** do seu bucket.

![Cada versão tem seu próprio prefixo.](images/infra-create-13.png)

*Cada versão tem seu próprio prefixo.*

Abra `v2/`. Mesmo que o nome do arquivo seja igual nas três pastas, o caminho identifica qual conjunto de regras você avaliou.

![O segundo arquivo está em v2/model.tar.gz.](images/infra-create-14.png)

*O segundo arquivo está em v2/model.tar.gz.*

### 4. Crie uma caixa de entrada para as decisões

Em **Amazon SNS → Topics → Create topic**, escolha **Standard**, digite `ModelGate` e clique em **Create topic**. Como cada aviso identifica a versão, a ordem de chegada não importa.

![O tópico Standard distribui as decisões.](images/infra-create-15.png)

*O tópico Standard distribui as decisões.*

Copie o **ARN** do tópico, o identificador completo que começa com `arn:aws:sns:`. Você vai usá-lo na fila e na função.

![O ARN identifica a região, a conta e o nome do tópico.](images/infra-create-16.png)

*O ARN identifica a região, a conta e o nome do tópico.*

Abra **Amazon SQS → Create queue**. Escolha **Standard** e digite `ModelGate`. Com a fila você consegue ler os avisos sem cadastrar um e-mail pessoal.

![A fila e o tópico têm o mesmo nome, mas são recursos distintos.](images/infra-create-17.png)

*A fila e o tópico têm o mesmo nome, mas são recursos distintos.*

Mantenha **SSE-SQS** e a política de acesso **Basic** padrão. Clique em **Create queue**.

![O SQS gerencia a criptografia.](images/infra-create-18.png)

*O SQS gerencia a criptografia.*

Abra a fila. Até aqui, o SNS ainda não sabe para onde enviar os avisos.

![Detalhes da fila antes da assinatura.](images/infra-create-19.png)

*Detalhes da fila antes da assinatura.*

Em **SNS subscriptions**, clique em **Subscribe to Amazon SNS topic**, selecione ou cole o ARN do tópico e salve.

![Use o ARN do SNS. A URL da fila é outro campo.](images/infra-create-20.png)

*Use o ARN do SNS. A URL da fila é outro campo.*

Confira se a assinatura apareceu e procure em **Access policy** a permissão para o SNS enviar mensagens desse tópico. Mantenha o formato padrão de entrega para consultar o identificador da mensagem do SNS.

![A assinatura conecta os dois serviços.](images/infra-create-21.png)

*A assinatura conecta os dois serviços.*

### 5. Configure a Lambda para ignorar eventos pendentes

Em **Lambda → Functions → Create function**, escolha **Event Function**, comece do zero, dê o nome `ModelGate` e selecione **Python 3.13**.

![Nome e ambiente de execução.](images/infra-create-22.png)

*Nome e ambiente de execução.*

Expanda **Additional settings** e ative **Custom execution role**. Sem essa opção, o assistente pode criar outro papel sem a permissão do SNS.

![Habilite a escolha do papel.](images/infra-create-23.png)

*Habilite a escolha do papel.*

Escolha **Use an existing role → ModelGateExecution** e crie a função.

![Reutilize o papel do passo 1.](images/infra-create-24.png)

*Reutilize o papel do passo 1.*

Abra **Configuration → Environment variables → Edit**. Guardar o destino aqui permite trocá-lo sem editar o Python.

![Onde configurar o destino.](images/infra-verify-25.png)

*Onde configurar o destino.*

Clique em **Add environment variable**, use `TOPIC_ARN` como chave, cole o ARN do SNS como valor e salve.

![Respeite as letras maiúsculas da chave.](images/infra-verify-26.png)

*Respeite as letras maiúsculas da chave.*

Em **Code**, abra `lambda_function.py`. Substitua todo o exemplo inicial pelo conteúdo [deste arquivo](code/lambda_function.py).

![A função recebe o evento e lê o campo detail.](images/infra-verify-27.png)

*A função recebe o evento e lê o campo detail.*

Localize o primeiro `if`. Mesmo que alguém invoque a função diretamente, um pacote pendente não deve gerar aviso.

![O código confere a origem, o grupo, o estado e a decisão.](images/infra-verify-28.png)

*O código confere a origem, o grupo, o estado e a decisão.*

Desça até `publish`. O SNS devolve um identificador que a função grava nos logs. Clique em **Deploy** para testar esse código.

![O log associa uma decisão à sua notificação.](images/infra-verify-29.png)

*O log associa uma decisão à sua notificação.*

Abra **Test → Create new event**, substitua **Event JSON** pelo [pending.json](code/pending.json) e clique em **Test**. Assim você simula uma revisão pendente sem mudar o registro.

![O evento pendente é o nosso teste negativo.](images/infra-verify-30.png)

*O evento pendente é o nosso teste negativo.*

Expanda **Details** e procure `{"published": false}`. A faixa verde confirma a execução. É o retorno que mostra se houve envio.

![A função executou com sucesso ao ignorar o evento.](images/infra-verify-31.png)

*A função executou com sucesso ao ignorar o evento.*

### 6. Conecte o SageMaker à Lambda

Em **EventBridge → Rules → Create rule**, escolha o modo passo a passo do **Advanced builder**. Use o nome `ModelGate`, selecione o barramento **default**, mantenha a regra habilitada e avance.

![Eventos dos serviços AWS chegam pelo barramento padrão.](images/infra-verify-32.png)

*Eventos dos serviços AWS chegam pelo barramento padrão.*

Em **Custom pattern (JSON editor)** cole [pattern.json](code/pattern.json). A regra seleciona pacotes concluídos do ModelGate com decisão Approved ou Rejected. Outra atualização que mantenha esse estado pode passar pelo filtro de novo.

![Revisões pendentes ficam fora do filtro.](images/infra-verify-33.png)

*Revisões pendentes ficam fora do filtro.*

Selecione **AWS service → Lambda function → ModelGate**. Desmarque **Use execution role** para esse destino. Permita que o console autorize o EventBridge pela política de recurso da função.

![Essa permissão controla quem pode invocar a Lambda.](images/infra-verify-34.png)

*Essa permissão controla quem pode invocar a Lambda.*

Mantenha o evento completo como entrada e escolha **Skip to Review and create**. A função precisa de `id` e `detail`.

![Confira o destino antes de criar a regra.](images/infra-verify-35.png)

*Confira o destino antes de criar a regra.*

Clique em **Create rule**, confirme **Enabled** e aguarde alguns instantes para a regra entrar em vigor.

![A regra está pronta para receber as decisões.](images/infra-verify-36.png)

*A regra está pronta para receber as decisões.*

### 7. Decida qual versão você recomendaria

Volte ao CloudShell. Se reabriu a sessão, use `cd ~/modelgate124` e exporte `B` novamente com o nome do bucket. Execute `python3 registry.py list`. Tente decidir antes de olhar o diagrama.

![Compare cada linha com os mesmos três critérios.](images/infra-verify-37.png)

*Compare cada linha com os mesmos três critérios.*

Comece pela latência. Com 1.850 ms, a v3 ultrapassa o limite de 500 ms em 1.350 ms. Entre as duas candidatas restantes, a v2 erra menos e responde mais rápido.

![Resultado da revisão de cada versão com as métricas simuladas.](architecture/2-pt.png)

*Resultado da revisão de cada versão com as métricas simuladas.*

**1.** Execute `python3 registry.py approve 1`. Com 87% de acurácia, 420 ms e custo baixo, a v1 atende aos critérios e pode servir de alternativa.

![Só a primeira linha muda para Approved.](images/infra-verify-38.png)

*Só a primeira linha muda para Approved.*

**2.** Execute `python3 registry.py approve 2`. Com 94%, 380 ms e custo baixo, a v2 é a nossa preferida. Aprovar essa versão mantém a aprovação da v1.

![Duas versões podem atender aos critérios ao mesmo tempo.](images/infra-verify-39.png)

*Duas versões podem atender aos critérios ao mesmo tempo.*

**3.** Execute `python3 registry.py reject 3`. Mesmo com 96% de acurácia, a v3 falha nos critérios de latência e custo. Você tomou as três decisões. A Lambda apenas comunica o resultado.

![A versão mais recente continua disponível para consulta como Rejected.](images/infra-verify-40.png)

*A versão mais recente continua disponível para consulta como Rejected.*

### 8. Acompanhe uma decisão até a fila

Abra **SQS → ModelGate → Send and receive messages**. Na nossa execução chegaram três avisos. A contagem pode demorar um pouco para atualizar.

![Nesta execução havia três mensagens disponíveis.](images/infra-verify-41.png)

*Nesta execução havia três mensagens disponíveis.*

Clique em **Poll for messages**, interrompa a consulta e abra o ID de uma mensagem. Em **Body**, leia o conteúdo enviado pelo SNS. Confira `Subject` e o JSON dentro de `Message`. Procure `READY_FOR_REVIEWED_RELEASE` nas versões 1 e 2 e `HOLD` na 3.

![Confira a versão porque filas Standard podem entregar fora de ordem ou repetir mensagens.](images/infra-verify-42.png)

*Confira a versão porque filas Standard podem entregar fora de ordem ou repetir mensagens.*

Copie o **MessageId do SNS dentro de Body**. O ID externo pertence ao SQS. Execute a consulta abaixo no CloudShell e localize o mesmo valor em `messageId`.

```bash
aws logs filter-log-events --log-group-name /aws/lambda/ModelGate \
  --filter-pattern '{ $.group = "ModelGate" }' --query 'events[].message' --output text
```

![Os logs associam a versão, a decisão e o ID da mensagem do SNS.](images/infra-verify-43.png)

*Os logs associam a versão, a decisão e o ID da mensagem do SNS.*

**Faltou uma mensagem?** A consulta oculta temporariamente as mensagens recebidas até vencer o prazo de visibilidade. Se não houver registro nos logs, confira os eventos correspondentes no EventBridge e os erros da Lambda. Se o ID estiver nos logs, revise a assinatura e a política da fila antes de repetir a decisão.

### 9. Remova os recursos do laboratório

Só prossiga se esses nomes pertencerem à sua execução. Confira primeiro o destino e as três versões.

```bash
aws events list-targets-by-rule --rule ModelGate --query 'Targets[].[Id,Arn]' --output table
python3 registry.py list
```

Substitua `TARGET_ID` pelo ID da primeira coluna. Pare se `FailedEntryCount` for diferente de zero.

```bash
aws events remove-targets --rule ModelGate --ids TARGET_ID
```

```bash
aws events delete-rule --name ModelGate
python3 registry.py delete ModelGate
```

![Remova a regra antes de apagar as versões e o grupo.](images/infra-cleanup-44.png)

*Remova a regra antes de apagar as versões e o grupo.*

Confira se `echo "$B"` mostra o bucket exclusivo do exercício. Apague a função, os logs, o tópico, a fila e apenas os três objetos do lab. O último comando exige que o bucket esteja vazio.

```bash
aws lambda delete-function --function-name ModelGate
aws logs delete-log-group --log-group-name /aws/lambda/ModelGate
Q=$(aws sqs get-queue-url --queue-name ModelGate --query QueueUrl --output text)
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
aws sns delete-topic --topic-arn "arn:aws:sns:us-east-1:$ACCOUNT:ModelGate"
aws sqs delete-queue --queue-url "$Q"
for v in v1 v2 v3; do aws s3 rm "s3://$B/$v/model.tar.gz"; done
aws s3 rb "s3://$B"
```

![A remoção dos registros exige uma etapa separada para limpar o S3.](images/infra-cleanup-45.png)

*A remoção dos registros exige uma etapa separada para limpar o S3.*

Atualize as listas de grupos do registro, regras, funções, grupos de logs, tópicos, filas e buckets. Busque os nomes da tabela de recursos. Se algum ainda aparecer, aguarde o fim da exclusão e confira novamente.

![Nosso inventário encontrou zero recursos correspondentes nas sete consultas.](images/infra-cleanup-46.png)

*Nosso inventário encontrou zero recursos correspondentes nas sete consultas.*

Para consultar o histórico, abra **CloudTrail → Event history**, selecione **Event name** e procure `UpdateModelPackage`. Confira o pacote e o status de aprovação em `requestParameters`. Os eventos podem levar alguns minutos para aparecer.

![Mesmo após a limpeza, o CloudTrail preservou as três decisões, consultadas aqui pelo CloudShell.](images/infra-cleanup-47.png)

*Mesmo após a limpeza, o CloudTrail preservou as três decisões, consultadas aqui pelo CloudShell.*

Remova o arquivo baixado no CloudShell. Em **IAM → Roles**, exclua `ModelGateExecution` se você o criou para este lab. Digite o nome para confirmar. A política inline será excluída junto com o papel.

```bash
test "$PWD" = "$HOME/modelgate124" && rm registry.py && cd .. && rmdir modelgate124
```

![Confirme a exclusão e confira se o papel desapareceu da lista.](images/infra-cleanup-48.png)

*Confirme a exclusão e confira se o papel desapareceu da lista.*

## O que mudaria em produção?

![Arquitetura opcional de entrega, fora do laboratório.](architecture/3-pt.png)

*Arquitetura opcional de entrega, fora do laboratório.*

1. Registre um pacote implantável no SageMaker com imagem de inferência e artefatos reais. Selecione explicitamente a versão aprovada.
2. Filtre aprovações no EventBridge. Evite processar eventos repetidos do mesmo pacote e da mesma entrega.
3. Configure o CodePipeline para conferir o estado atual, executar testes e autorizar a entrega.
4. Use uma implantação canário para encaminhar uma pequena parcela do tráfego do endpoint à nova frota.
5. Configure a reversão para a frota anterior se alarmes do CloudWatch indicarem erros ou latência excessiva durante a janela de observação.

## Dicas para o exame · AIP-C01

- Para saber se a versão está aprovada agora, consulte o Model Registry. Para descobrir quem mudou a decisão e quando, consulte o CloudTrail.
- O EventBridge filtra eventos. O SNS distribui notificações. O SQS permite que o consumidor leia os avisos depois.

## Resumo e conclusão

A equipe de suporte consegue justificar a escolha da v2. Em relação à v1, ela ganha sete pontos percentuais de acurácia e economiza 40 ms na mesma faixa de custo. Os dois pontos extras da v3 fariam o chat ultrapassar o limite de resposta.

Agora você consegue acompanhar a decisão do registro até a fila. Nenhum endpoint mudou. Antes de colocar a v2 em produção, a equipe ainda precisa validar as métricas simuladas com tráfego representativo.

[AWS · Model package events](https://docs.aws.amazon.com/sagemaker/latest/dg/automating-sagemaker-with-eventbridge.html) · [CreateModelPackage](https://docs.aws.amazon.com/sagemaker/latest/APIReference/API_CreateModelPackage.html) · [SageMaker pricing](https://aws.amazon.com/sagemaker/pricing/)

