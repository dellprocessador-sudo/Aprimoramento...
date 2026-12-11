# -*- coding: utf-8 -*-
"""
QMS NEXT TARGET RADAR V3 MARKET STATE PRO
Python + IQ Option API | candles de 30 segundos
Somente leitura: NAO envia ordens.
"""

import time
import sys
import traceback
from datetime import datetime

try:
    from iqoptionapi.stable_api import IQ_Option
except ImportError:
    print("ERRO: biblioteca iqoptionapi nao encontrada.")
    print("No Pydroid 3, tente instalar no Pip:")
    print("pip install git+https://github.com/iqoptionapi/iqoptionapi.git")
    sys.exit(1)


# =========================================================
# 1. CONFIGURACAO DA CONTA E DO ATIVO
# =========================================================

EMAIL = "SEU_EMAIL_IQ_OPTION"
SENHA = "SUA_SENHA_IQ_OPTION"

CONTA = "PRACTICE"       # PRACTICE ou REAL
ATIVO = "EURUSD"         # Exemplo: EURUSD (normal, sem OTC)
TIMEFRAME = 30           # 30 segundos
QUANTIDADE_CANDLES = 160
INTERVALO_ATUALIZACAO = 2

# Para nao exibir sua senha no codigo, tambem pode preencher
# EMAIL e SENHA por variaveis de ambiente, se preferir.
# Este script nao realiza compras nem vendas.


# =========================================================
# 2. PARAMETROS DO RADAR (ADAPTADOS DO LUA V3)
# =========================================================

PERIODO_CURTO = 8
PERIODO_MEDIO = 30
PERIODO_MICRO = 3

PERIODO_ALVO = 20
PERIODO_ESTRUTURA = 30
SENSIBILIDADE_PIVOS = 3
MAX_CANDLES_ALVO = 12

QUALIDADE_MINIMA = 70
REJEICAO_MINIMA = 0.15
REJEICAO_BLOQUEIO = 0.45
LIMITE_CORPO = 0.80

LIMITE_LATERAL = 65
CONFIANCA_MINIMA = 60
DIFERENCA_MINIMA = 10

MOSTRAR_HISTORICO = True
MAX_HISTORICO_TELA = 12


# =========================================================
# 3. FUNCOES AUXILIARES
# =========================================================

def media(valores):
    return sum(valores) / len(valores) if valores else 0.0


def maior(valores):
    return max(valores) if valores else 0.0


def menor(valores):
    return min(valores) if valores else 0.0


def candle_valido(c):
    try:
        return (
            float(c["open"]) >= 0 and
            float(c["close"]) >= 0 and
            float(c["min"]) >= 0 and
            float(c["max"]) >= 0 and
            int(c["from"]) > 0 and
            int(c["to"]) > 0 and
            float(c["max"]) >= float(c["min"])
        )
    except (KeyError, TypeError, ValueError):
        return False


def normalizar_candles(raw):
    """Ordena, valida e elimina candles duplicados pelo horario inicial."""
    por_horario = {}
    for c in raw:
        if not candle_valido(c):
            continue
        item = {
            "from": int(c["from"]),
            "to": int(c["to"]),
            "open": float(c["open"]),
            "close": float(c["close"]),
            "min": float(c["min"]),
            "max": float(c["max"]),
            "volume": float(c.get("volume", 0) or 0),
        }
        por_horario[item["from"]] = item

    return [por_horario[k] for k in sorted(por_horario)]


def candle_fechado(c, agora=None):
    """Considera fechado quando o horario final ja passou."""
    agora = time.time() if agora is None else agora
    return c["to"] <= agora


def fmt_preco(valor):
    if valor is None:
        return "--"
    return f"{valor:.6f}"


def horario(ts):
    try:
        return datetime.fromtimestamp(ts).strftime("%H:%M:%S")
    except Exception:
        return "--:--:--"


# =========================================================
# 4. MOTOR DE ANALISE - LOGICA V3
# =========================================================

def analisar_no_indice(candles, i):
    """
    Calcula o estado e os sinais no candle i.
    Os alvos e medias estruturais usam candles anteriores,
    evitando incluir o proprio candle na formacao dos niveis.
    """
    minimo_historico = max(PERIODO_MEDIO + 3,
                           PERIODO_ESTRUTURA + 2,
                           PERIODO_ALVO + 2, 40)
    if i < minimo_historico:
        return None

    c = candles[i]
    anterior = candles[i - 1]
    c2 = candles[i - 2]
    c3 = candles[i - 3]

    closes = [x["close"] for x in candles]
    highs = [x["max"] for x in candles]
    lows = [x["min"] for x in candles]

    # 1. Gradiente linear e microtendencia
    grad_curto = (closes[i] - closes[i - PERIODO_CURTO]) / PERIODO_CURTO
    grad_medio = (closes[i] - closes[i - PERIODO_MEDIO]) / PERIODO_MEDIO

    grad_anterior = (
        closes[i - 1] - closes[i - 1 - PERIODO_CURTO]
    ) / PERIODO_CURTO
    grad_dois_atras = (
        closes[i - 2] - closes[i - 2 - PERIODO_CURTO]
    ) / PERIODO_CURTO

    micro_alta = closes[i] > closes[i - PERIODO_MICRO]
    micro_baixa = closes[i] < closes[i - PERIODO_MICRO]
    grad_subindo = grad_curto > grad_anterior
    grad_caindo = grad_curto < grad_anterior

    tendencia_alta = grad_curto > 0 and grad_medio > 0
    tendencia_baixa = grad_curto < 0 and grad_medio < 0

    # 2. Canal micro: janela que inclui o candle analisado
    canal_topo = maior(highs[i - 7:i + 1])
    canal_fundo = menor(lows[i - 7:i + 1])
    canal_centro = (canal_topo + canal_fundo) / 2

    # 3. Alvos proximos: exclui candle atual
    alvo_superior = maior(highs[i - PERIODO_ALVO:i])
    alvo_inferior = menor(lows[i - PERIODO_ALVO:i])

    distancia_alta = alvo_superior - c["close"]
    distancia_baixa = c["close"] - alvo_inferior

    amplitude_estrutura = (
        maior(highs[i - PERIODO_ESTRUTURA:i]) -
        menor(lows[i - PERIODO_ESTRUTURA:i])
    )

    # 4. Amplitude e velocidade
    ranges_anteriores = [
        candles[j]["max"] - candles[j]["min"]
        for j in range(i - 5, i)
    ]
    media_range = media(ranges_anteriores)

    corpo_atual = abs(c["close"] - c["open"])
    corpos_anteriores = [
        abs(candles[j]["close"] - candles[j]["open"])
        for j in range(i - 3, i)
    ]
    media_corpo = media(corpos_anteriores)

    # 5. Lateralizacao
    amplitude_anterior = (
        maior(highs[i - 5:i]) - menor(lows[i - 5:i])
    )
    movimento = abs(c["close"] - closes[i - 5])
    mercado_lateral = (
        amplitude_anterior > 0 and
        movimento < amplitude_anterior * (LIMITE_LATERAL / 100.0)
    )

    # 6. Estado do mercado
    estado_alta = (
        not mercado_lateral and tendencia_alta and grad_subindo
    )
    estado_baixa = (
        not mercado_lateral and tendencia_baixa and grad_caindo
    )
    if mercado_lateral:
        estado = "LATERAL"
    elif estado_alta:
        estado = "TENDENCIA DE ALTA"
    elif estado_baixa:
        estado = "TENDENCIA DE BAIXA"
    else:
        estado = "TRANSICAO"

    # 7. Rejeicao do candle atual
    amplitude_candle = c["max"] - c["min"]
    pavio_sup = c["max"] - max(c["open"], c["close"])
    pavio_inf = min(c["open"], c["close"]) - c["min"]

    rejeicao_atual_alta = (
        amplitude_candle > 0 and
        pavio_sup / amplitude_candle >= REJEICAO_BLOQUEIO
    )
    rejeicao_atual_baixa = (
        amplitude_candle > 0 and
        pavio_inf / amplitude_candle >= REJEICAO_BLOQUEIO
    )

    rejeicao_favoravel_alta = (
        amplitude_candle > 0 and
        pavio_sup / amplitude_candle < REJEICAO_BLOQUEIO
    )
    rejeicao_favoravel_baixa = (
        amplitude_candle > 0 and
        pavio_inf / amplitude_candle < REJEICAO_BLOQUEIO
    )

    # 8. Progressao
    progressao_alta = 0
    progressao_baixa = 0

    if closes[i] > closes[i - 1]:
        progressao_alta += 7
    if closes[i - 1] > closes[i - 2]:
        progressao_alta += 7
    if closes[i - 2] > closes[i - 3]:
        progressao_alta += 6

    if closes[i] < closes[i - 1]:
        progressao_baixa += 7
    if closes[i - 1] < closes[i - 2]:
        progressao_baixa += 7
    if closes[i - 2] < closes[i - 3]:
        progressao_baixa += 6

    # 9. Aceleracao
    aceleracao_alta = 0
    aceleracao_baixa = 0
    if grad_curto > 0:
        aceleracao_alta += 10
    if grad_subindo:
        aceleracao_alta += 10
    if grad_curto < 0:
        aceleracao_baixa += 10
    if grad_caindo:
        aceleracao_baixa += 10

    # 10. Corpos
    qualidade_corpo_alta = 10 if c["close"] > c["open"] else 0
    qualidade_corpo_baixa = 10 if c["close"] < c["open"] else 0

    if media_corpo > 0 and corpo_atual >= media_corpo * LIMITE_CORPO:
        if c["close"] > c["open"]:
            qualidade_corpo_alta += 10
        elif c["close"] < c["open"]:
            qualidade_corpo_baixa += 10

    # 11. Rejeicao favoravel
    qualidade_rejeicao_alta = 20 if rejeicao_favoravel_alta else 0
    qualidade_rejeicao_baixa = 20 if rejeicao_favoravel_baixa else 0

    # 12. Memoria de continuidade
    memoria_alta = 0
    memoria_baixa = 0
    for j in range(i - 3, i + 1):
        if closes[j] > closes[j - 1]:
            memoria_alta += 1
        if closes[j] < closes[j - 1]:
            memoria_baixa += 1

    memoria_qualidade_alta = (
        20 if memoria_alta >= 3 else 10 if memoria_alta >= 2 else 0
    )
    memoria_qualidade_baixa = (
        20 if memoria_baixa >= 3 else 10 if memoria_baixa >= 2 else 0
    )

    micro_qualidade_alta = (
        progressao_alta + aceleracao_alta + qualidade_corpo_alta +
        qualidade_rejeicao_alta + memoria_qualidade_alta
    )
    micro_qualidade_baixa = (
        progressao_baixa + aceleracao_baixa + qualidade_corpo_baixa +
        qualidade_rejeicao_baixa + memoria_qualidade_baixa
    )

    # 13. Capacidade de alcancar os alvos
    capacidade_alta = (
        media_range > 0 and distancia_alta > 0 and
        distancia_alta <= media_range * MAX_CANDLES_ALVO and
        distancia_alta <= amplitude_estrutura
    )
    capacidade_baixa = (
        media_range > 0 and distancia_baixa > 0 and
        distancia_baixa <= media_range * MAX_CANDLES_ALVO and
        distancia_baixa <= amplitude_estrutura
    )

    # 14. Pontuacao direcional
    pontuacao_alta = 0
    pontuacao_baixa = 0

    if tendencia_alta:
        pontuacao_alta += 25
    if tendencia_baixa:
        pontuacao_baixa += 25
    if micro_alta:
        pontuacao_alta += 15
    if micro_baixa:
        pontuacao_baixa += 15
    if grad_subindo:
        pontuacao_alta += 15
    if grad_caindo:
        pontuacao_baixa += 15
    if c["close"] > canal_centro:
        pontuacao_alta += 10
    if c["close"] < canal_centro:
        pontuacao_baixa += 10
    if c["close"] > c["open"] and c["close"] > closes[i - 1]:
        pontuacao_alta += 10
    elif c["close"] > closes[i - 1]:
        pontuacao_alta += 10
    if c["close"] < closes[i - 1]:
        pontuacao_baixa += 10
    if capacidade_alta:
        pontuacao_alta += 15
    if capacidade_baixa:
        pontuacao_baixa += 15
    if not mercado_lateral:
        pontuacao_alta += 10
        pontuacao_baixa += 10

    diferenca_alta = pontuacao_alta - pontuacao_baixa
    diferenca_baixa = pontuacao_baixa - pontuacao_alta

    alvo_alta_favorecido = (
        pontuacao_alta >= CONFIANCA_MINIMA and
        diferenca_alta >= DIFERENCA_MINIMA and capacidade_alta
    )
    alvo_baixa_favorecido = (
        pontuacao_baixa >= CONFIANCA_MINIMA and
        diferenca_baixa >= DIFERENCA_MINIMA and capacidade_baixa
    )

    # 15. Protecao de continuidade
    continuidade_alta = (
        micro_qualidade_alta >= QUALIDADE_MINIMA and
        memoria_alta >= 2 and not rejeicao_atual_alta
    )
    continuidade_baixa = (
        micro_qualidade_baixa >= QUALIDADE_MINIMA and
        memoria_baixa >= 2 and not rejeicao_atual_baixa
    )

    movimento_aprovado_alta = (
        alvo_alta_favorecido and continuidade_alta and
        tendencia_alta and micro_alta and not mercado_lateral
    )
    movimento_aprovado_baixa = (
        alvo_baixa_favorecido and continuidade_baixa and
        tendencia_baixa and micro_baixa and not mercado_lateral
    )

    # 16. Topos e fundos locais, usando candle anterior
    amp_ant = anterior["max"] - anterior["min"]
    pavio_sup_ant = anterior["max"] - max(
        anterior["open"], anterior["close"]
    )
    pavio_inf_ant = min(
        anterior["open"], anterior["close"]
    ) - anterior["min"]

    rejeicao_topo = (
        amp_ant > 0 and pavio_sup_ant / amp_ant >= REJEICAO_MINIMA
    )
    rejeicao_fundo = (
        amp_ant > 0 and pavio_inf_ant / amp_ant >= REJEICAO_MINIMA
    )

    topo_local = (
        anterior["max"] >= maior(highs[i - 1 - SENSIBILIDADE_PIVOS:i - 1])
        and anterior["max"] > c["max"]
    )
    fundo_local = (
        anterior["min"] <= menor(lows[i - 1 - SENSIBILIDADE_PIVOS:i - 1])
        and anterior["min"] < c["min"]
    )

    reversao_baixa = (
        topo_local and rejeicao_topo and alvo_baixa_favorecido and
        memoria_baixa >= 1
    )
    reversao_alta = (
        fundo_local and rejeicao_fundo and alvo_alta_favorecido and
        memoria_alta >= 1
    )

    # 17. Entradas confirmadas (apenas sinal visual/terminal)
    entrada_alta = (
        movimento_aprovado_alta and
        c["close"] > anterior["max"] and
        c["close"] > c["open"]
    )
    entrada_baixa = (
        movimento_aprovado_baixa and
        c["close"] < anterior["min"] and
        c["close"] < c["open"]
    )

    if alvo_alta_favorecido:
        favorecido = "ALTA / PROXIMO TOPO"
    elif alvo_baixa_favorecido:
        favorecido = "BAIXA / PROXIMO FUNDO"
    else:
        favorecido = "SEM DIRECAO DOMINANTE"

    return {
        "timestamp": c["from"],
        "close": c["close"],
        "estado": estado,
        "canal_topo": canal_topo,
        "canal_fundo": canal_fundo,
        "canal_centro": canal_centro,
        "alvo_superior": alvo_superior,
        "alvo_inferior": alvo_inferior,
        "distancia_alta": distancia_alta,
        "distancia_baixa": distancia_baixa,
        "pontuacao_alta": pontuacao_alta,
        "pontuacao_baixa": pontuacao_baixa,
        "qualidade_alta": micro_qualidade_alta,
        "qualidade_baixa": micro_qualidade_baixa,
        "favorecido": favorecido,
        "alvo_alta_favorecido": alvo_alta_favorecido,
        "alvo_baixa_favorecido": alvo_baixa_favorecido,
        "entrada_alta": entrada_alta,
        "entrada_baixa": entrada_baixa,
        "reversao_alta": reversao_alta,
        "reversao_baixa": reversao_baixa,
        "mercado_lateral": mercado_lateral,
    }


# =========================================================
# 5. HISTORICO DE SINAIS
# =========================================================

def montar_historico(candles):
    eventos = []
    inicio = max(40, len(candles) - 80)

    for i in range(inicio, len(candles)):
        r = analisar_no_indice(candles, i)
        if not r:
            continue

        sinais = []
        if r["entrada_alta"]:
            sinais.append("ENTRADA CALL")
        if r["entrada_baixa"]:
            sinais.append("ENTRADA PUT")
        if r["reversao_alta"]:
            sinais.append("REVERSAO FUNDO")
        if r["reversao_baixa"]:
            sinais.append("REVERSAO TOPO")
        if r["alvo_alta_favorecido"]:
            sinais.append("ALVO TOPO FAVORECIDO")
        if r["alvo_baixa_favorecido"]:
            sinais.append("ALVO FUNDO FAVORECIDO")

        if sinais:
            eventos.append((r["timestamp"], " | ".join(sinais)))

    return eventos[-MAX_HISTORICO_TELA:]


# =========================================================
# 6. PAINEL
# =========================================================

def exibir_painel(resultado, candles, total_recebidos):
    if not resultado:
        print("Aguardando historico suficiente...")
        return

    print("\n" + "=" * 64)
    print(" QMS NEXT TARGET RADAR V3 MARKET STATE PRO | IQ OPTION")
    print("=" * 64)
    print(
        f"Ativo: {ATIVO} | Periodo: 30s | Conta: {CONTA} | "
        f"Candles validos: {len(candles)}"
    )
    print(
        f"Horario do candle: {horario(resultado['timestamp'])} | "
        f"Preco fechado: {fmt_preco(resultado['close'])}"
    )
    print("-" * 64)
    print(f"ESTADO DO MERCADO : {resultado['estado']}")
    print(f"ALVO FAVORECIDO   : {resultado['favorecido']}")
    print(
        f"PONTUACAO         : Alta {resultado['pontuacao_alta']}/100+"
        f" | Baixa {resultado['pontuacao_baixa']}/100+"
    )
    print(
        f"QUALIDADE MICRO   : Alta {resultado['qualidade_alta']}/100"
        f" | Baixa {resultado['qualidade_baixa']}/100"
    )
    print("-" * 64)
    print(
        f"PROXIMO TOPO      : {fmt_preco(resultado['alvo_superior'])} "
        f"(dist. {fmt_preco(abs(resultado['distancia_alta']))})"
    )
    print(
        f"PROXIMO FUNDO     : {fmt_preco(resultado['alvo_inferior'])} "
        f"(dist. {fmt_preco(abs(resultado['distancia_baixa']))})"
    )
    print(
        f"CANAL             : topo {fmt_preco(resultado['canal_topo'])} "
        f"| centro {fmt_preco(resultado['canal_centro'])} "
        f"| fundo {fmt_preco(resultado['canal_fundo'])}"
    )
    print("-" * 64)

    sinais_atuais = []
    if resultado["entrada_alta"]:
        sinais_atuais.append("CALL CONFIRMADO")
    if resultado["entrada_baixa"]:
        sinais_atuais.append("PUT CONFIRMADO")
    if resultado["reversao_alta"]:
        sinais_atuais.append("REVERSAO NO FUNDO")
    if resultado["reversao_baixa"]:
        sinais_atuais.append("REVERSAO NO TOPO")
    if not sinais_atuais:
        sinais_atuais.append("Nenhuma entrada confirmada neste candle")

    print("SINAIS: " + " | ".join(sinais_atuais))
    print("-" * 64)

    if MOSTRAR_HISTORICO:
        print("HISTORICO RECENTE:")
        hist = montar_historico(candles)
        if not hist:
            print("  Ainda sem sinais historicos com os filtros atuais.")
        else:
            for ts, evento in hist:
                print(f"  {horario(ts)}  {evento}")

    print("-" * 64)
    print("Modo SOMENTE LEITURA: nenhuma ordem sera enviada.")
    print("CTRL+C para encerrar.")
    print("=" * 64)


# =========================================================
# 7. CONEXAO E CICLO PRINCIPAL
# =========================================================

def conectar():
    if EMAIL == "SEU_EMAIL_IQ_OPTION" or SENHA == "SUA_SENHA_IQ_OPTION":
        raise ValueError(
            "Preencha EMAIL e SENHA no inicio do arquivo antes de executar."
        )

    print("Conectando a IQ Option...")
    api = IQ_Option(EMAIL, SENHA)
    status, motivo = api.connect()

    if not status:
        raise ConnectionError(f"Nao foi possivel conectar: {motivo}")

    try:
        api.change_balance(CONTA)
    except Exception:
        pass

    print("Conectado. Conta selecionada:", CONTA)
    return api


def obter_candles(api):
    raw = api.get_candles(
        ATIVO,
        TIMEFRAME,
        QUANTIDADE_CANDLES,
        time.time()
    )
    return normalizar_candles(raw or [])


def executar():
    api = conectar()
    ultimo_candle_processado = None

    while True:
        try:
            if not api.check_connect():
                print("Conexao perdida. Tentando reconectar...")
                status, motivo = api.connect()
                if not status:
                    print("Falha na reconexao:", motivo)
                    time.sleep(5)
                    continue
                try:
                    api.change_balance(CONTA)
                except Exception:
                    pass

            todos = obter_candles(api)
            agora = time.time()
            fechados = [c for c in todos if candle_fechado(c, agora)]

            # Remove candles repetidos e exige historico suficiente.
            fechados = normalizar_candles(fechados)

            if len(fechados) < 45:
                print(
                    f"Aguardando candles fechados: {len(fechados)}/45",
                    end="\r"
                )
                time.sleep(INTERVALO_ATUALIZACAO)
                continue

            ultimo = fechados[-1]
            if ultimo["from"] != ultimo_candle_processado:
                resultado = analisar_no_indice(fechados, len(fechados) - 1)
                if resultado:
                    print("\n" * 2)
                    exibir_painel(resultado, fechados, len(todos))
                    ultimo_candle_processado = ultimo["from"]

            time.sleep(INTERVALO_ATUALIZACAO)

        except KeyboardInterrupt:
            print("\nRadar encerrado pelo usuario.")
            break
        except Exception as erro:
            print("\nErro no ciclo:", erro)
            traceback.print_exc()
            time.sleep(5)

    try:
        api.close()
    except Exception:
        pass


if __name__ == "__main__":
    try:
        executar()
    except KeyboardInterrupt:
        print("\nEncerrado.")
    except Exception as erro:
        print("\nNao foi possivel iniciar:", erro)
        traceback.print_exc()
