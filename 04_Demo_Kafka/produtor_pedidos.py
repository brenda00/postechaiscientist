"""
produtor_pedidos.py
===================

Produtor de eventos falsos para a demo de streaming na AWS.

O script simula um e-commerce: gera pedidos aleatórios e envia cada um,
como um evento JSON, para um Kinesis Data Stream. A partir dali, o
Amazon Data Firehose lê o stream, junta os eventos num buffer e grava
arquivos no S3, que depois são consultados com o Athena.

"""

# ---------------------------------------------------------------------------
# 1. IMPORTAÇÕES
# ---------------------------------------------------------------------------
# Bibliotecas padrão do Python:
#   json     -> transforma o dicionário do pedido em texto JSON
#   random   -> sorteia cidade, produto, quantidade e forma de pagamento
#   time     -> controla o ritmo de envio (eventos por segundo) e a duração
#   uuid     -> gera um identificador único para cada pedido
#   datetime -> registra o horário em que o pedido "aconteceu" (event time)

import json
import random
import time
import uuid
from datetime import datetime, timezone

# boto3 é o SDK oficial da AWS para Python. É por ele que o script
# conversa com o Kinesis.
import boto3


# ---------------------------------------------------------------------------
# 2. CONFIGURAÇÕES
# ---------------------------------------------------------------------------
# Mude aqui se você usou outro nome de stream, outra região ou quer
# outro volume de eventos.

STREAM = "demo-pedidos"      # nome do Kinesis Data Stream que vai receber os eventos
REGION = "us-east-1"         # região onde o stream foi criado (precisa ser a mesma!)
EVENTOS_POR_SEGUNDO = 5      # quantos pedidos o script envia a cada segundo
DURACAO_SEGUNDOS = 300       # por quanto tempo o script roda (300 s = 5 minutos)

# Com os valores acima, o script envia cerca de 5 x 300 = 1.500 eventos.

# ---------------------------------------------------------------------------
# 3. CLIENTE DO KINESIS
# ---------------------------------------------------------------------------
# Cria a "conexão" com o serviço Kinesis na região escolhida.
kinesis = boto3.client("kinesis", region_name=REGION)


# ---------------------------------------------------------------------------
# 4. DADOS DE REFERÊNCIA
# ---------------------------------------------------------------------------
# Listas de onde o script sorteia os valores de cada pedido.

# As cidades também viram a PARTITION KEY (chave de partição) do evento.
# O Kinesis calcula um hash dessa chave para decidir em qual shard o
# evento cai. Todos os pedidos da mesma cidade vão sempre para o mesmo
# shard, e por isso ficam em ordem entre si.
CIDADES = ["Sao Paulo", "Rio de Janeiro", "Belo Horizonte", "Curitiba", "Recife"]

# Produto -> preço unitário em reais.
PRODUTOS = {"notebook": 4500, "mouse": 120, "teclado": 250, "monitor": 1300, "headset": 380}

PAGAMENTOS = ["pix", "cartao", "boleto"]


# ---------------------------------------------------------------------------
# 5. GERAÇÃO DE UM EVENTO
# ---------------------------------------------------------------------------
def gerar_evento():
    """Monta um pedido aleatório e devolve como dicionário Python."""

    # Sorteia o produto e a quantidade (de 1 a 3 unidades).
    produto = random.choice(list(PRODUTOS))
    quantidade = random.randint(1, 3)

    evento = {
        # ID único do pedido (UUID). É ele que permite DEDUPLICAR mais tarde:
        # como o Kinesis e o Firehose trabalham com entrega "at-least-once"
        # (pelo menos uma vez), um mesmo evento pode chegar duas vezes, e o
        # pedido_id deixa o processamento IDEMPOTENTE.
        "pedido_id": str(uuid.uuid4()),

        # EVENT TIME (tempo do evento): o momento em que o pedido aconteceu,
        # em UTC e no formato ISO 8601 (ex.: 2026-10-28T14:05:12.123456+00:00).
        # É diferente do PROCESSING TIME, que é quando o pipeline recebe o
        # evento. No Data viewer do Kinesis dá para comparar os dois.
        "event_time": datetime.now(timezone.utc).isoformat(),

        "cidade": random.choice(CIDADES),
        "produto": produto,
        "quantidade": quantidade,
        "valor_total": PRODUTOS[produto] * quantidade,
        "pagamento": random.choice(PAGAMENTOS),
    }

    # QUALIDADE DE DADOS:
    # cerca de 5% dos pedidos saem com valor_total = -1, simulando um bug . 
    # Esses eventos "sujos" passam pelo pipeline inteiro e
    # aparecem no Athena, servindo de exemplo para as checagens de validade
    # e para a discussão sobre quarentena (DLQ).
    if random.random() < 0.05:
        evento["valor_total"] = -1

    return evento


# ---------------------------------------------------------------------------
# 6. LAÇO PRINCIPAL: ENVIO CONTÍNUO PARA O KINESIS
# ---------------------------------------------------------------------------
def main():
    # Calcula o horário em que o script deve parar.
    fim = time.time() + DURACAO_SEGUNDOS
    enviados = 0

    try:
        # Repete até atingir a duração configurada.
        while time.time() < fim:

            # A cada "rodada", envia EVENTOS_POR_SEGUNDO pedidos.
            for _ in range(EVENTOS_POR_SEGUNDO):
                evento = gerar_evento()

                # put_record envia UM evento para o stream.
                kinesis.put_record(
                    # Para qual stream o evento vai.
                    StreamName=STREAM,

                    # O conteúdo do evento, em bytes.
                    # 1) json.dumps transforma o dicionário em texto JSON
                    #    (ensure_ascii=False mantém acentos legíveis);
                    # 2) o "\n" no final deixa um evento por linha no arquivo
                    #    que o Firehose grava no S3, que é o formato que o
                    #    Athena precisa (JSON Lines). Por isso o
                    #    "New line delimiter" do Firehose fica DESLIGADO:
                    #    se os dois colocarem quebra de linha, aparecem linhas
                    #    em branco e o Athena devolve linhas nulas;
                    # 3) .encode("utf-8") converte o texto em bytes.
                    Data=(json.dumps(evento, ensure_ascii=False) + "\n").encode("utf-8"),

                    # A partition key decide o shard (veja a seção 4).
                    PartitionKey=evento["cidade"],
                )
                enviados += 1

            # Mostra o contador na mesma linha do terminal (o "\r" volta
            # para o início da linha em vez de criar uma linha nova).
            print(f"{enviados} eventos enviados", end="\r")

            # Espera 1 segundo antes da próxima rodada. É isso que mantém o
            # ritmo de aproximadamente EVENTOS_POR_SEGUNDO.
            time.sleep(1)

    except KeyboardInterrupt:
        # Ctrl + C interrompe o envio sem mostrar erro.
        # Os eventos já enviados continuam no stream e o Firehose ainda vai
        # gravar no S3 os que estavam no buffer.
        print(f"\nInterrompido. Total enviado: {enviados} eventos.")
        return

    print(f"\nFim. Total: {enviados} eventos.")


# ---------------------------------------------------------------------------
# 7. PONTO DE ENTRADA
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    main()