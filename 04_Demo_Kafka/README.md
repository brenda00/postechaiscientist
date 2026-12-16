# Demo: Streaming na AWS com Kinesis, Firehose, S3 e Athena

Roteiro passo a passo para montar e rodar a demo da aula **Streaming na AWS**. Um script Python gera pedidos de e-commerce falsos, envia tudo para um Kinesis Data Stream, o Amazon Data Firehose entrega os eventos em arquivos no S3 e o Athena consulta esses arquivos com SQL.

```
Produtor Python  →  Kinesis Data Streams  →  Amazon Data Firehose  →  Amazon S3  →  Amazon Athena
 (gera pedidos)      (guarda e ordena)        (buffer e entrega)       (data lake)    (SQL nos arquivos)
```

Tempo de montagem: uns 15 minutos. Tempo de execução: 5 minutos de eventos, mais as consultas.

---

## Sumário

1. [Pré-requisitos](#1-pré-requisitos)
2. [Custo](#2-custo)
3. [Criar o bucket S3](#3-criar-o-bucket-s3)
4. [Criar o Kinesis Data Stream](#4-criar-o-kinesis-data-stream)
5. [Criar o Firehose](#5-criar-o-firehose)
6. [Rodar o produtor](#6-rodar-o-produtor)
7. [Acompanhar os eventos chegando](#7-acompanhar-os-eventos-chegando)
8. [Consultar no Athena](#8-consultar-no-athena)
9. [Checagens de qualidade de dados](#9-checagens-de-qualidade-de-dados)
10. [Problemas comuns](#10-problemas-comuns)
11. [Limpeza (não pule!)](#11-limpeza-não-pule)
12. [Extras e desafio para casa](#13-extras-e-desafio-para-casa)

---

## 1. Pré-requisitos

- Uma conta AWS com permissão para usar Kinesis, Firehose, S3, Athena e IAM. Também funciona no **AWS Academy Learner Lab**, com os ajustes indicados ao longo do roteiro.
- Região **us-east-1 (N. Virginia)**. O script está fixo nessa região, então crie tudo nela.
- O arquivo `produtor_pedidos.py`.
- Um lugar para rodar Python com `boto3`. O mais fácil é o **AWS CloudShell**, que já vem pronto (passo 6).

> **Dica:** antes de começar, confira no canto superior direito do console se a região selecionada é **N. Virginia**. Criar o stream numa região e rodar o script em outra é o erro mais comum.

Nomes usados neste roteiro (troque se quiser, mas mantenha consistente):

| Recurso | Nome |
|---|---|
| Bucket S3 | `demo-streaming-fiap` |
| Kinesis Data Stream | `demo-pedidos` |
| Firehose | `firehose-demo-streaming-fiap` |
| Database no Athena | `demo_streaming` |

---

## 2. Custo

Para uma aula de 1 ou 2 horas o custo fica em **centavos de dólar**. O ponto de atenção é o shard do Kinesis no modo provisionado: **ele cobra por hora enquanto existir, mesmo sem nenhum evento passando**. Por isso a [limpeza](#12-limpeza-não-pule) no final é obrigatória.

Preços atualizados: [Kinesis Data Streams](https://aws.amazon.com/kinesis/data-streams/pricing/) · [Data Firehose](https://aws.amazon.com/firehose/pricing/) · [Athena](https://aws.amazon.com/athena/pricing/).

---

## 3. Criar o bucket S3

1. Abra o console do **S3** e clique em **Create bucket**.
2. **Bucket name:** `demo-streaming-fiap` (ou com sufixo, se o nome já existir).
3. **Region:** US East (N. Virginia) us-east-1.
4. Deixe o resto no padrão (Block Public Access ligado) e clique em **Create bucket**.

Não precisa criar pastas. O Firehose cria `pedidos/` e `erros/` sozinho quando grava o primeiro arquivo.

---

## 4. Criar o Kinesis Data Stream

1. Abra o console do **Kinesis** e clique em **Create data stream**.
2. **Data stream name:** `demo-pedidos`
3. **Capacity mode:** **Provisioned**
4. **Provisioned shards:** `1`
5. Clique em **Create data stream** e espere o status mudar para **Active** (uns 30 segundos).

> **Por que provisionado com 1 shard?** Um shard aguenta até 1.000 registros ou 1 MB por segundo de escrita, muito mais do que os 5 eventos por segundo da demo. Para tráfego pequeno, o modo provisionado sai mais barato que o on-demand.

---

## 5. Criar o Firehose

1. Abra o console do **Amazon Data Firehose** e clique em **Create Firehose stream**.
2. **Source:** `Amazon Kinesis Data Streams`
3. **Destination:** `Amazon S3`
4. **Firehose stream name:** `firehose-demo-streaming-fiap`

### Source settings

- **Kinesis data stream:** clique em **Browse** e selecione `demo-pedidos`. Se preferir colar o ARN, o formato é `arn:aws:kinesis:us-east-1:<ID_DA_SUA_CONTA>:stream/demo-pedidos`.
- Antes, confira se o stream está **Active** no console do Kinesis. Se ele não aparecer no Browse, provavelmente foi apagado e precisa ser recriado (passo 4).

### Transform and convert records

- Deixe tudo **desligado** (transformação com Lambda, conversão de formato e descompressão). A versão com Lambda fica para o [desafio](#13-extras-e-desafio-para-casa).

### Destination settings

| Campo | Valor | Por quê |
|---|---|---|
| S3 bucket | `s3://demo-streaming-fiap` | o bucket do passo 3 |
| New line delimiter | **Not enabled** | o script já coloca `\n` no fim de cada evento. Se ativar aqui também, aparecem linhas em branco e o Athena devolve linhas nulas |
| Dynamic partitioning | **Not enabled** | evita custo extra |
| S3 bucket prefix | `pedidos/` | separa os dados do resto do bucket. **Sem esse prefixo, a tabela do Athena volta vazia** |
| S3 bucket error output prefix | `erros/` | as falhas de entrega não se misturam com os dados |
| Time zone | `UTC` | é o padrão. Trocar para `America/Sao_Paulo` faz a pasta da hora bater com o relógio da sala |

> **Atenção à barra no prefixo:** escreva `pedidos/` com a barra no final. Sem ela, as pastas viram `pedidos2026/...` e a tabela do Athena, que aponta para `s3://demo-streaming-fiap/pedidos/`, não encontra os arquivos.

### Buffer hints, compression and encryption

| Campo | Valor | Por quê |
|---|---|---|
| Buffer size | `5` MiB | padrão |
| Buffer interval | `60` segundos | o padrão é 300. Com 60, o primeiro arquivo aparece em 1 ou 2 minutos em vez de 5 |
| Compression | **Not enabled** | assim dá para abrir o arquivo no S3 e ler o JSON puro |
| Encryption | Use the encryption setting of the S3 bucket | padrão |

---

## 6. Rodar o produtor

### O que o script faz

O `produtor_pedidos.py` gera pedidos de e-commerce falsos e envia **5 eventos por segundo durante 5 minutos** (cerca de 1.500 eventos) para o stream `demo-pedidos`. Cada evento tem este formato:

```json
{
  "pedido_id": "7f3c9a1e-...",
  "event_time": "2026-10-28T14:05:12.123456+00:00",
  "cidade": "Recife",
  "produto": "monitor",
  "quantidade": 2,
  "valor_total": 2600,
  "pagamento": "pix"
}
```

| Campo | Papel na aula |
|---|---|
| `pedido_id` | ID único (UUID), usado para deduplicar e falar de idempotência |
| `event_time` | o "relógio do evento", em UTC |
| `cidade` | a **partition key**, que decide em qual shard o evento cai |
| `valor_total` | **cerca de 5% dos eventos chegam com `-1` de propósito**, para a parte de qualidade de dados |

As configurações ficam no topo do script:

```python
STREAM = "demo-pedidos"
REGION = "us-east-1"
EVENTOS_POR_SEGUNDO = 5
DURACAO_SEGUNDOS = 300  # 5 minutos
```

### Onde executar

O script é só um gerador de eventos, então ele roda em qualquer lugar com Python, `boto3` e acesso à sua conta AWS. Ele **não vai no Glue** nem precisa de servidor.

### Como obter o script no CloudShell

Com a região **N. Virginia** selecionada, clique no ícone **`>_`** (CloudShell) na barra superior do console. Depois escolha **uma** das opções:

**Opção 1: clonar o repositório do GitHub (recomendado)**

```bash
git clone https://github.com/SEU_USUARIO/SEU_REPO.git
cd SEU_REPO
```

Se o script for atualizado no repositório, basta rodar `git pull` dentro da pasta.

**Opção 2: baixar só o arquivo do GitHub**

```bash
curl -O https://raw.githubusercontent.com/SEU_USUARIO/SEU_REPO/main/produtor_pedidos.py
```

**Opção 4: upload manual**

No CloudShell, use o menu **Actions → Upload file** e envie o `produtor_pedidos.py` do seu computador.

### Executar no CloudShell

```bash
python3 produtor_pedidos.py
```

Você vai ver o contador subindo:

```
305 eventos enviados
```

Para **parar** antes dos 5 minutos, aperte **Ctrl + C**: o script mostra o total enviado e encerra. Para rodar de novo, é só repetir o comando.

> O CloudShell encerra a sessão depois de um tempo sem uso, mas os arquivos da sua pasta pessoal ficam salvos. Na próxima vez, entre na pasta (`cd SEU_REPO`) e rode de novo.

> **Importante:** rode o produtor **depois** que o Firehose estiver **Active**. Eventos enviados antes disso podem não chegar ao S3.

---

## 7. Acompanhar os eventos chegando

### 7.1 No Kinesis (praticamente em tempo real)

1. Console do Kinesis → `demo-pedidos` → aba **Data viewer**.
2. **Shard:** abra o menu e selecione `shardId-000000000000` (com 1 shard, é a única opção).
   > **Não pule esse passo.** Se o resultado mostrar `Shard: -` e `Starting position: -`, a consulta foi feita sem shard selecionado e a lista volta vazia, mesmo com o produtor enviando eventos.
3. **Starting position:** escolha uma das opções:

   | Opção | O que mostra | Quando usar na aula |
   |---|---|---|
   | **Trim horizon** | tudo que está guardado no stream, desde o mais antigo (dentro da retenção) | para mostrar logo de cara os eventos que já chegaram |
   | **Latest** | só o que chegar depois do clique | para mostrar os eventos chegando ao vivo |
   | **At timestamp** | a partir de um horário escolhido | para falar de replay: reler a partir de um momento |

4. Clique em **Get records**. Cada linha mostra a **Partition key** (a cidade), o **Data** (o JSON do pedido), o **Approximate arrival timestamp** (quando chegou ao Kinesis) e o **Sequence number** (a posição do evento no shard).
5. Com **Latest**, a primeira consulta costuma voltar vazia. Clique em **Get records** de novo para ver os próximos eventos.

> **Dica para a aula:** compare o `event_time` dentro do JSON com o **Approximate arrival timestamp**. Esse é o event time x processing time na prática. E o **Sequence number** é o "offset", a posição de leitura que o consumidor guarda.

A aba **Monitoring** do stream mostra o gráfico de **Incoming data** subindo (os gráficos do CloudWatch têm alguns minutos de atraso).

### 7.2 No S3 (depois do buffer)

1. Console do S3 → bucket → `pedidos/`
2. Navegue por `2026/` → `mês/` → `dia/` → `hora/` (hora em UTC, se você manteve o padrão).
3. Cada arquivo é um lote que o buffer fechou. Selecione um e use **Open** (ou **Download**) para ver o JSON, um evento por linha.

> **O S3 está vazio no primeiro minuto? Isso é esperado.** O Firehose só grava quando o buffer fecha (60 segundos ou 5 MiB, o que vier primeiro), e a primeira entrega depois de criar o stream pode levar de 2 a 3 minutos. O console do S3 **não atualiza sozinho**, então clique no botão de refresh.

---

## 8. Consultar no Athena

### 8.1 Configuração inicial (só na primeira vez)

Se o Athena pedir um local para os resultados das consultas:

1. Console do Athena → **Query editor** → **Settings** → **Manage**.
2. Em **Location of query result**, informe `s3://demo-streaming-fiap/athena-results/` e salve.

### 8.2 Criar o database e a tabela

```sql
CREATE DATABASE IF NOT EXISTS demo_streaming;
```

Selecione o database `demo_streaming` no painel da esquerda e rode:

```sql
CREATE EXTERNAL TABLE IF NOT EXISTS demo_streaming.pedidos (
  pedido_id   string,
  event_time  string,
  cidade      string,
  produto     string,
  quantidade  int,
  valor_total double,
  pagamento   string
)
ROW FORMAT SERDE 'org.openx.data.jsonserde.JsonSerDe'
LOCATION 's3://demo-streaming-fiap/pedidos/';
```

> Troque `demo-streaming-fiap` pelo nome real do seu bucket. Se você deixou o prefixo do Firehose vazio, use `LOCATION 's3://demo-streaming-fiap/'`. O Athena lê os arquivos de todas as subpastas abaixo desse caminho.

### 8.3 Consultas para a aula

**Quantos eventos já chegaram** (rode algumas vezes enquanto o produtor está ligado para ver o número crescer):

```sql
SELECT COUNT(*) AS total_eventos
FROM demo_streaming.pedidos;
```

**Vendas por cidade** (ignorando os pedidos inválidos):

```sql
SELECT cidade,
       COUNT(*)         AS pedidos,
       SUM(valor_total) AS receita
FROM demo_streaming.pedidos
WHERE valor_total > 0
GROUP BY cidade
ORDER BY receita DESC;
```

**Vendas por minuto, usando o event time:**

```sql
SELECT date_trunc('minute', from_iso8601_timestamp(event_time)) AS minuto,
       COUNT(*)                                                AS pedidos,
       SUM(valor_total)                                        AS receita
FROM demo_streaming.pedidos
WHERE valor_total > 0
GROUP BY 1
ORDER BY 1;
```

Essa última é uma **janela fixa (tumbling) de 1 minuto** feita em SQL, um bom gancho para a parte de janelas.

---

## 9. Checagens de qualidade de dados

São as mesmas regras do slide "Como medir na nossa demo".

**Validade:** pedidos com valor inválido

```sql
SELECT COUNT(*) AS pedidos_invalidos
FROM demo_streaming.pedidos
WHERE valor_total <= 0;
```

**Unicidade:** pedidos duplicados (deve dar zero, a não ser que você reenvie eventos)

```sql
SELECT COUNT(*) - COUNT(DISTINCT pedido_id) AS duplicados
FROM demo_streaming.pedidos;
```

**Completude:** campos obrigatórios vazios

```sql
SELECT COUNT(*) AS sem_cidade
FROM demo_streaming.pedidos
WHERE cidade IS NULL OR cidade = '';
```

**Pontualidade:** há quanto tempo chegou o evento mais recente

```sql
SELECT now() - max(from_iso8601_timestamp(event_time)) AS atraso
FROM demo_streaming.pedidos;
```

Com o produtor ligado, o atraso deve ficar perto de 1 a 2 minutos, que é o tempo do buffer. Se crescer sem parar, alguma coisa travou no caminho.

**Resumo da qualidade em uma consulta só:**

```sql
SELECT COUNT(*)                                          AS total,
       SUM(CASE WHEN valor_total <= 0 THEN 1 ELSE 0 END) AS invalidos,
       ROUND(100.0 * SUM(CASE WHEN valor_total <= 0 THEN 1 ELSE 0 END) / COUNT(*), 1) AS pct_invalidos,
       COUNT(*) - COUNT(DISTINCT pedido_id)              AS duplicados
FROM demo_streaming.pedidos;
```

O percentual de inválidos deve girar em torno de 5%.

---

## 10. Problemas comuns

| Sintoma | Causa provável | Como resolver |
|---|---|---|
| `Firehose is unable to assume role ...` ao criar o Firehose | a role do IAM ainda não propagou | espere 2 minutos e crie de novo, escolhendo **Choose existing IAM role** com a role já criada. No Learner Lab, use `LabRole` |
| Firehose com status **Inoperable** | a criação falhou (por exemplo, pela role) ou o stream de origem foi apagado | não dá para reativar: apague o Firehose e crie de novo com a mesma configuração. A tabela do Athena continua valendo se o prefixo for o mesmo |
| O Data viewer não mostra nada, mas o produtor está enviando | nenhum shard selecionado (`Shard: -`) ou posição **Latest** na primeira consulta | selecione `shardId-000000000000`, use **Trim horizon** e clique em **Get records** |
| A página do stream mostra **S3 Delivery (0)** | nenhum Firehose está ligado a esse stream (por exemplo, o stream foi recriado e o Firehose antigo apontava para o anterior) | crie o Firehose apontando para o stream atual (passo 5), espere ficar **Active** e rode o produtor de novo |
| O script dá `ResourceNotFoundException` | stream com outro nome ou em outra região | confira o nome `demo-pedidos` e se o stream está em **us-east-1** |
| O script dá erro de credencial | sessão expirada ou `aws configure` não feito | no CloudShell, reabra a sessão. Na máquina, refaça o `aws configure` ou atualize as credenciais do Learner Lab |
| O S3 continua vazio depois de 3 minutos | Firehose ainda em **Creating**, sem permissão no bucket ou lendo outro stream | 1) confira se o Firehose está **Active**. 2) veja a aba **Monitoring** do Firehose: se **Records read from Kinesis Data Streams** estiver zerado, o problema está na leitura; se tiver leitura mas **Delivery to Amazon S3 success** estiver zerado, o problema está na escrita. 3) abra o log group `/aws/kinesisfirehose/firehose-demo-streaming-fiap` no CloudWatch Logs, que mostra o motivo exato |
| O Athena volta vazio, mas há arquivos no S3 | o `LOCATION` não bate com o prefixo | se o prefixo for `pedidos/`, o LOCATION tem que terminar em `/pedidos/` |
| O Athena devolve linhas com tudo nulo | delimitador de linha duplicado | desative o **New line delimiter** no Firehose (o script já coloca `\n`) |
| A pasta da hora está "3 horas na frente" | o Firehose usa UTC por padrão | é esperado. Dá para trocar o fuso para `America/Sao_Paulo`, ou aproveitar para explicar por que pipelines costumam trabalhar em UTC |
| Arquivos aparecem na pasta `erros/` | falha de entrega | abra o arquivo de erro, que traz a mensagem, e confira os logs do CloudWatch |

---

## 11. Limpeza (não pule!)

O shard provisionado **cobra por hora enquanto existir**. Ao terminar:

1. **Pare o produtor** (Ctrl + C), se ainda estiver rodando.
2. **Firehose:** console do Data Firehose → `firehose-demo-streaming-fiap` → **Delete**.
3. **Kinesis:** console do Kinesis → `demo-pedidos` → **Actions → Delete**.
4. **Athena** (opcional):
   ```sql
   DROP TABLE IF EXISTS demo_streaming.pedidos;
   DROP DATABASE IF EXISTS demo_streaming;
   ```
5. **S3** (opcional): esvazie o bucket com **Empty** e depois apague com **Delete**.
6. **IAM** (opcional): apague a role


---

## 12. Extras e desafio para casa

### Partition pruning no Athena (ler só a pasta que interessa)

Essa tabela usa **partition projection** para que o Athena entenda as pastas `ano/mês/dia/hora` criadas pelo Firehose, sem precisar rodar crawler nem `MSCK REPAIR`:

```sql
CREATE EXTERNAL TABLE IF NOT EXISTS demo_streaming.pedidos_part (
  pedido_id   string,
  event_time  string,
  cidade      string,
  produto     string,
  quantidade  int,
  valor_total double,
  pagamento   string
)
PARTITIONED BY (ano string, mes string, dia string, hora string)
ROW FORMAT SERDE 'org.openx.data.jsonserde.JsonSerDe'
LOCATION 's3://demo-streaming-fiap/pedidos/'
TBLPROPERTIES (
  'projection.enabled'          = 'true',
  'projection.ano.type'         = 'integer',
  'projection.ano.range'        = '2025,2030',
  'projection.mes.type'         = 'integer',
  'projection.mes.range'        = '1,12',
  'projection.mes.digits'       = '2',
  'projection.dia.type'         = 'integer',
  'projection.dia.range'        = '1,31',
  'projection.dia.digits'       = '2',
  'projection.hora.type'        = 'integer',
  'projection.hora.range'       = '0,23',
  'projection.hora.digits'      = '2',
  'storage.location.template'   = 's3://demo-streaming-fiap/pedidos/${ano}/${mes}/${dia}/${hora}/'
);
```

Compare o **Data scanned** (volume escaneado) que o Athena mostra abaixo do resultado destas duas consultas (ajuste a data e a hora para quando você rodou a demo):

```sql
-- lê o bucket inteiro
SELECT COUNT(*) FROM demo_streaming.pedidos;

-- lê só uma pasta
SELECT COUNT(*) FROM demo_streaming.pedidos_part
WHERE ano = '2026' AND mes = '10' AND dia = '28' AND hora = '14';
```

### Provocar throttling (shard sobrecarregado)

O script envia **um evento por vez**, então mesmo aumentando `EVENTOS_POR_SEGUNDO` ele não chega perto do limite de 1.000 registros por segundo do shard. Para forçar o erro `ProvisionedThroughputExceededException` e mostrar a métrica `WriteProvisionedThroughputExceeded` no CloudWatch, envie em lotes com `put_records`:

```python
# trecho para substituir o laço de envio em main()
lote = [{
    "Data": (json.dumps(gerar_evento(), ensure_ascii=False) + "\n").encode("utf-8"),
    "PartitionKey": "loja",          # chave fixa = hot shard de propósito
} for _ in range(500)]               # 500 é o máximo por chamada

resp = kinesis.put_records(StreamName=STREAM, Records=lote)
print("falharam:", resp["FailedRecordCount"])
```

Rodando isso várias vezes seguidas, sem `sleep`, o `FailedRecordCount` começa a aparecer. É um bom gancho para falar de **retry com backoff** e de **escolha da partition key**.

### Desafio para casa

1. **Quarentena com Lambda:** ative **Transform source records with AWS Lambda** no Firehose com uma função que marque como `ProcessingFailed` os pedidos com `valor_total <= 0`. O Firehose manda esses registros para o prefixo de erro, e os válidos seguem para `pedidos/`.
2. **Conversão para Parquet:** crie um segundo Firehose com **Convert record format** para Apache Parquet, usando a tabela do Glue Data Catalog como schema. Rode a mesma consulta nas duas tabelas e compare o **Data scanned**.
3. **E não esqueça:** apague tudo ao terminar.

---

### Referências

- [Amazon Kinesis Data Streams Developer Guide](https://docs.aws.amazon.com/streams/latest/dev/introduction.html)
- [Amazon Data Firehose Developer Guide](https://docs.aws.amazon.com/firehose/latest/dev/what-is-this-service.html)
- [Athena: Partition projection](https://docs.aws.amazon.com/athena/latest/ug/partition-projection.html)
- [Athena: JSON SerDe](https://docs.aws.amazon.com/athena/latest/ug/json-serde.html)