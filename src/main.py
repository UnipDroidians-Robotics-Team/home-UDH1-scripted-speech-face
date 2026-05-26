#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
UNIP Droidians — UDH-1
Vosk ASR + Ollama Phi3:mini + Piper TTS + Pygame — 100% offline

Estados visuais:
- VERDE: modo voz + teclado, ouvindo e aguardando UDH-1/Dragão/comando
- BRANCO: modo somente teclado, microfone ignorado
- AZUL: robô falando/respondendo
- VERMELHO: erro ou resposta não encontrada

Fluxo:
1. O microfone fica ouvindo sempre.
2. Diga: "UDH um", "o dragão", "dragão" ou "UDH um + comando".
3. Se disser só o nome, ele abre uma janela de comando por 12 segundos.
4. Se disser o nome + comando, ele responde direto.
5. Depois da resposta, volta para VERDE.
"""

import sys
import os
import re
import time
import json
import queue
import threading
import subprocess
import tempfile
from difflib import SequenceMatcher

import requests
import pygame
from pygame import gfxdraw
import sounddevice as sd
from vosk import Model, KaldiRecognizer

# ==============================================================================
# CONFIGURAÇÕES
# ==============================================================================

HOME = os.path.expanduser("~")

MODEL_PATH = os.path.join(HOME, "vosk-models/vosk-model-small-pt-0.3")

PIPER_BIN = os.path.join(HOME, "piper-voices/piper/piper")
PIPER_MODEL = os.path.join(HOME, "piper-voices/pt_BR-faber-medium.onnx")

OLLAMA_URL = "http://localhost:11434/api/chat"
OLLAMA_MODEL = "phi3:mini"
OLLAMA_TIMEOUT = 60

# Para apresentação, deixe False para evitar respostas aleatórias ou em outro idioma.
# Se quiser reativar a IA local, mude para True.
USE_OLLAMA = False

SAMPLE_RATE = 16000
BLOCK_SIZE = 8000

WAKE_WINDOW = 12.0
TTS_COOLDOWN = 4.0
ERROR_FACE_SECONDS = 2.5

MAX_HISTORY = 4
LLM_CONTEXT = 4
NUM_PREDICT = 180
NUM_CTX = 2048

# Se quiser forçar um microfone específico, coloque o número aqui.
# Pela sua lista, geralmente deixe None.
INPUT_DEVICE = None

# ==============================================================================
# WAKE WORDS E COMANDOS
# ==============================================================================

WAKE_WORDS = [
    # Nome principal, evitando termos muito curtos como "udh" sozinho
    "udh um",
    "u d h um",
    "u de h um",
    "udeh um",

    # Nome alternativo mais fácil para ativação por voz
    "dragao",
    "dragão",
    "o dragao",
    "o dragão",

    # Variações comuns que o Vosk pode reconhecer
    "degao",
    "degão",
    "o degao",
    "o degão",
    "dedao",
    "dedão",
    "o dedao",
    "o dedão",
    "didao",
    "didão",
    "o didao",
    "o didão",
]

FRASES_DE_ENGENHARIA = [
    "engenharia", "o que e engenharia", "o que é engenharia",
    "o que engenharia", "que e engenharia", "que é engenharia",
    "defina engenharia", "explique engenharia",
]

PALAVRAS_DE_COMANDO = {
    "qual", "quem", "onde", "quando", "como", "porque", "por", "que",
    "fale", "diga", "conte", "explique", "apresente", "apresenta",
    "nome", "equipe", "voce", "você", "robo", "robô", "obr", "robocup",
    "piada", "estamos", "esta", "está", "funcao", "função", "faz", "serve",
    "criou", "criado", "se", "sou", "somos"
}

# ==============================================================================
# RESPOSTAS FIXAS
# ==============================================================================

RESP_APRESENTE = (
    "E aí galerinha! Eu sou o U D H um, o primeiro protótipo de robô de serviços "
    "desenvolvido pela UNIP Droidians. Já representei a universidade na RoboCup na categoria Home."
)

RESP_ROSIE = (
    "Muito Boua Rouusie! Apesar de eu achar que só metade dos professores entendeu a referência… e a outra metade dos alunos vai pesquisar depois!"
)

RESP_NOME = "Meu nome é U D H um. Sou o robô de serviços domésticos da equipe UNIP Droidians."
RESP_CRIACAO = "Fui criado pela equipe UNIP Droidians da Universidade Paulista para auxiliar em tarefas domésticas."
RESP_FUNCAO = "Sou um robô de serviços domésticos. Posso ajudar com limpeza, organização e outras tarefas em casa."
RESP_EQUIPE = "Minha equipe é a UNIP Droidians, da Universidade Paulista."
RESP_OBR = "Estamos na OBR, a Olimpíada Brasileira de Robótica, uma das maiores do mundo. É aqui que o futuro da robótica brasileira acontece."
RESP_OBR_DEF = "A OBR é a Olimpíada Brasileira de Robótica, uma das maiores competições de robótica do mundo."
RESP_ROBOCUP = "A RoboCup é uma competição internacional de robótica. Na categoria Home, robôs como eu realizam tarefas domésticas em ambientes reais."
RESP_PIADA = "Por que o robô foi ao médico? Porque estava com um parafuso solto!"

RESPOSTAS_FIXAS = {
    "se apresente": RESP_APRESENTE,
    "apresente": RESP_APRESENTE,
    "apresenta": RESP_APRESENTE,
    "quem e voce": RESP_ROSIE,
    "quem é você": RESP_ROSIE,
    "quem voce e": RESP_ROSIE,
    "o que voce e": RESP_ROSIE,
    "o que você é": RESP_ROSIE,
    "voce e um robo": RESP_ROSIE,
    "você é um robô": RESP_ROSIE,
    "qual seu nome": RESP_NOME,
    "qual e seu nome": RESP_NOME,
    "qual é seu nome": RESP_NOME,
    "seu nome": RESP_NOME,
    "quem criou voce": RESP_CRIACAO,
    "quem criou você": RESP_CRIACAO,
    "quem te criou": RESP_CRIACAO,
    "o que voce faz": RESP_FUNCAO,
    "o que você faz": RESP_FUNCAO,
    "para que serve": RESP_FUNCAO,
    "o que voce pode fazer": RESP_FUNCAO,
    "qual sua equipe": RESP_EQUIPE,
    "qual e sua equipe": RESP_EQUIPE,
    "qual é sua equipe": RESP_EQUIPE,
    "onde estamos": RESP_OBR,
    "onde estamos agora": RESP_OBR,
    "o que e o b r": RESP_OBR_DEF,
    "o que é o b r": RESP_OBR_DEF,
    "o que é obr": RESP_OBR_DEF,
    "o que e obr": RESP_OBR_DEF,
    "robocup": RESP_ROBOCUP,
    "robo cup": RESP_ROBOCUP,
    "robocop": RESP_ROBOCUP,
    "conte uma piada": RESP_PIADA,
    "conta uma piada": RESP_PIADA,
    "tudo bem": "Tudo ótimo! Pronto para ajudar.",
    "como vai": "Funcionando perfeitamente! Como posso ajudar?",
    "ola": "Olá! Eu sou o U D H um. Como posso ajudar?",
    "olá": "Olá! Eu sou o U D H um. Como posso ajudar?",
    "oi": "Oi! Como posso ajudar?",
    "tchau": "Até logo! Foi um prazer.",
    "obrigado": "De nada! Fico feliz em ajudar.",
    "obrigada": "De nada! Fico feliz em ajudar.",
}

RESPOSTAS_TECLADO = {
    pygame.K_1: RESP_APRESENTE,
    pygame.K_2: RESP_ROSIE,
    pygame.K_3: RESP_FUNCAO,
    pygame.K_4: RESP_EQUIPE,
    pygame.K_5: RESP_OBR,
    pygame.K_6: RESP_OBR_DEF,
    pygame.K_7: RESP_ROBOCUP,
    pygame.K_8: RESP_PIADA,

    # Teclado numérico
    pygame.K_KP1: RESP_APRESENTE,
    pygame.K_KP2: RESP_ROSIE,
    pygame.K_KP3: RESP_FUNCAO,
    pygame.K_KP4: RESP_EQUIPE,
    pygame.K_KP5: RESP_OBR,
    pygame.K_KP6: RESP_OBR_DEF,
    pygame.K_KP7: RESP_ROBOCUP,
    pygame.K_KP8: RESP_PIADA,
}

SYSTEM_PROMPT = (
    "Voce e o UDH-1, robo de servicos domesticos da equipe UNIP Droidians, da Universidade Paulista. "
    "Responda sempre em portugues brasileiro. "
    "Nunca responda em ingles, chines, mandarim, espanhol ou qualquer outro idioma. "
    "Voce e sempre um robo de servicos domesticos, nunca assistente virtual, digital ou IA. "
    "Responda com no maximo 2 frases curtas. "
    "Nao use markdown, listas, emojis ou caracteres chineses. "
    "Se nao entender a pergunta, responda exatamente: Desculpe, pode repetir?"
)

# ==============================================================================
# FUNÇÕES DE TEXTO
# ==============================================================================

def limpar_texto(texto: str) -> str:
    texto = texto.lower().strip()
    trocas = {
        "á": "a", "à": "a", "ã": "a", "â": "a",
        "é": "e", "ê": "e",
        "í": "i",
        "ó": "o", "ô": "o", "õ": "o",
        "ú": "u",
        "ç": "c",
        "agá": "h",
        "aga": "h",
    }
    for a, b in trocas.items():
        texto = texto.replace(a, b)
    texto = texto.replace("-", " ")
    texto = re.sub(r"[^a-z0-9\s]", " ", texto)
    texto = re.sub(r"\s+", " ", texto).strip()
    return texto


def similaridade(a: str, b: str) -> float:
    return SequenceMatcher(None, limpar_texto(a), limpar_texto(b)).ratio()


def remover_wake(texto: str):
    texto_limpo = limpar_texto(texto)

    # 1) Primeiro tenta encontrar uma wake word exata dentro da frase.
    # Exemplo: "o dedao se apresente" -> wake = "o dedao", pergunta = "se apresente"
    for wake in WAKE_WORDS:
        wake_limpo = limpar_texto(wake)

        if wake_limpo in texto_limpo:
            pergunta = texto_limpo.replace(wake_limpo, " ", 1)
            pergunta = re.sub(r"\s+", " ", pergunta).strip()
            return True, pergunta, wake_limpo, 1.0

    palavras = texto_limpo.split()

    # 2) Depois tenta reconhecer a wake word aproximada no começo da frase.
    # Isso resolve quando o Vosk entende "dragao" como "dedao", "degao", "didao", etc.
    candidatos_inicio = []

    for n in range(1, min(4, len(palavras)) + 1):
        trecho = " ".join(palavras[:n])
        candidatos_inicio.append((n, trecho))

    melhor_score = 0.0
    melhor_n = 0
    melhor_wake = ""

    for n, trecho in candidatos_inicio:
        for wake in WAKE_WORDS:
            wake_limpo = limpar_texto(wake)
            score = similaridade(trecho, wake_limpo)

            if score > melhor_score:
                melhor_score = score
                melhor_n = n
                melhor_wake = wake_limpo

    if melhor_score >= 0.72:
        pergunta = " ".join(palavras[melhor_n:]).strip()
        print(f"[Wake Fuzzy Inicio] wake='{melhor_wake}' score={melhor_score:.2f} pergunta='{pergunta}'")
        return True, pergunta, melhor_wake, melhor_score

    # 3) Se a pessoa disser só o nome do robô, também aceita.
    melhor_score_frase = 0.0
    melhor_wake_frase = ""

    for wake in WAKE_WORDS:
        wake_limpo = limpar_texto(wake)
        score = similaridade(texto_limpo, wake_limpo)

        if score > melhor_score_frase:
            melhor_score_frase = score
            melhor_wake_frase = wake_limpo

    if melhor_score_frase >= 0.70:
        return True, "", melhor_wake_frase, melhor_score_frase

    return False, texto_limpo, "", 0.0


def detectar_resposta_fixa(pergunta: str):
    pergunta_limpa = limpar_texto(pergunta)

    for frase in FRASES_DE_ENGENHARIA:
        if limpar_texto(frase) in pergunta_limpa or similaridade(pergunta_limpa, frase) >= 0.78:
            return (
                "Engenharia é a área que aplica conhecimentos científicos, matemáticos e técnicos "
                "para criar soluções práticas, como máquinas, sistemas, estruturas, circuitos e tecnologias."
            )

    for chave, resposta in RESPOSTAS_FIXAS.items():
        chave_limpa = limpar_texto(chave)
        if chave_limpa in pergunta_limpa:
            print(f"[Fixo] '{chave}' -> resposta garantida")
            return resposta

    # Tolerância para erros do Vosk
    melhor_chave = None
    melhor_score = 0.0
    for chave in RESPOSTAS_FIXAS.keys():
        score = similaridade(pergunta_limpa, chave)
        if score > melhor_score:
            melhor_score = score
            melhor_chave = chave

    if melhor_chave and melhor_score >= 0.78:
        print(f"[Fixo Fuzzy] '{melhor_chave}' score={melhor_score:.2f}")
        return RESPOSTAS_FIXAS[melhor_chave]

    return None


def contem_caracteres_asiaticos(texto: str) -> bool:
    # Bloqueia respostas com caracteres chineses, japoneses ou coreanos.
    return bool(re.search(r"[\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]", texto))


def limpar_resposta_ollama(texto: str) -> str:
    for c in ["**", "*", "#", "_", "`", "•", "→"]:
        texto = texto.replace(c, "")
    linhas = [l.strip() for l in texto.splitlines() if l.strip()]
    resultado = " ".join(linhas).strip()
    frases = re.split(r"(?<=[.!?])\s+", resultado)
    return " ".join(frases[:2]).strip()


def resposta_ruim(texto: str) -> bool:
    if not texto:
        return True
    t = limpar_texto(texto)
    ruins = {
        "desculpe nao posso ajudar com isso",
        "desculpe pode repetir",
        "ocorreu um erro interno",
        "nao entendi",
    }
    return t in {limpar_texto(x) for x in ruins}

# ==============================================================================
# NORMALIZAÇÃO PARA FALA
# ==============================================================================

_NUMS = {
    "0": "zero", "1": "um", "2": "dois", "3": "três", "4": "quatro", "5": "cinco",
    "6": "seis", "7": "sete", "8": "oito", "9": "nove", "10": "dez", "11": "onze",
    "12": "doze", "13": "treze", "14": "quatorze", "15": "quinze", "16": "dezesseis",
    "17": "dezessete", "18": "dezoito", "19": "dezenove", "20": "vinte", "30": "trinta",
    "40": "quarenta", "50": "cinquenta", "60": "sessenta", "70": "setenta",
    "80": "oitenta", "90": "noventa",
}


def _ext(n: int) -> str:
    if n < 0:
        return "menos " + _ext(-n)
    if str(n) in _NUMS:
        return _NUMS[str(n)]
    if n < 100:
        d = (n // 10) * 10
        u = n % 10
        return _NUMS[str(d)] + " e " + _NUMS[str(u)]
    centenas = {
        100: "cem", 200: "duzentos", 300: "trezentos", 400: "quatrocentos",
        500: "quinhentos", 600: "seiscentos", 700: "setecentos",
        800: "oitocentos", 900: "novecentos",
    }
    c = (n // 100) * 100
    r = n % 100
    if r == 0:
        return centenas.get(c, str(n))
    base = "cento" if c == 100 else centenas.get(c, str(c))
    return base + " e " + _ext(r)


def normalizar_para_fala(texto: str) -> str:
    texto = re.sub(r"\b1/2\b", "meio", texto)
    texto = re.sub(r"\b1/4\b", "um quarto", texto)
    texto = re.sub(r"\b3/4\b", "três quartos", texto)
    texto = re.sub(r"(\d+)\s*km/h", r"\1 quilômetros por hora", texto)
    texto = re.sub(r"(\d+)\s*kg", r"\1 quilos", texto)
    texto = re.sub(r"(\d+)\s*%", r"\1 por cento", texto)
    texto = re.sub(r"R\$\s*(\d+)", r"\1 reais", texto)
    texto = re.sub(r"(\d+)\s*GB", r"\1 gigabytes", texto)
    texto = re.sub(r"\b\d{1,3}\b", lambda m: _ext(int(m.group())), texto)
    return re.sub(r"\s{2,}", " ", texto).strip()

# ==============================================================================
# ESTADOS
# ==============================================================================

class ConversationHistory:
    def __init__(self, max_turns: int = MAX_HISTORY):
        self.max_turns = max_turns
        self.messages = []
        self.lock = threading.Lock()

    def add(self, role: str, content: str):
        with self.lock:
            self.messages.append({"role": role, "content": content})
            limite = self.max_turns * 2
            if len(self.messages) > limite:
                self.messages = self.messages[-limite:]

    def get_recent(self, n: int):
        with self.lock:
            return list(self.messages[-n:])

    def clear(self):
        with self.lock:
            self.messages.clear()
        print("[Memória] Histórico limpo.")

    def summary(self) -> str:
        with self.lock:
            return f"{len(self.messages)} msgs"


class WakeState:
    def __init__(self):
        self.lock = threading.Lock()
        self.active = False
        self.activated_at = 0.0

    def activate(self):
        with self.lock:
            self.active = True
            self.activated_at = time.monotonic()

    def deactivate(self):
        with self.lock:
            self.active = False

    def is_active(self):
        with self.lock:
            if not self.active:
                return False
            if time.monotonic() - self.activated_at > WAKE_WINDOW:
                self.active = False
                return False
            return True

    def status(self):
        with self.lock:
            if not self.active:
                return "idle"
            restante = WAKE_WINDOW - (time.monotonic() - self.activated_at)
            if restante <= 0:
                self.active = False
                return "idle"
            return f"active:{restante:.1f}"


class TTSGuard:
    def __init__(self):
        self.lock = threading.Lock()
        self.speaking = False
        self.ended_at = 0.0

    def start(self):
        with self.lock:
            self.speaking = True
            self.ended_at = 0.0

    def stop(self):
        with self.lock:
            self.speaking = False
            self.ended_at = time.monotonic()

    def is_speaking(self):
        with self.lock:
            return self.speaking

    def should_ignore_audio(self):
        with self.lock:
            if self.speaking:
                return True
            if self.ended_at > 0 and time.monotonic() - self.ended_at < TTS_COOLDOWN:
                return True
            return False

    def status(self):
        with self.lock:
            if self.speaking:
                return "speaking"
            if self.ended_at > 0:
                elapsed = time.monotonic() - self.ended_at
                if elapsed < TTS_COOLDOWN:
                    return f"cooldown:{TTS_COOLDOWN - elapsed:.1f}"
            return "ready"


class ErrorState:
    def __init__(self):
        self.lock = threading.Lock()
        self.until = 0.0

    def trigger(self, seconds=ERROR_FACE_SECONDS):
        with self.lock:
            self.until = time.monotonic() + seconds

    def active(self):
        with self.lock:
            return time.monotonic() < self.until


class VoiceMode:
    def __init__(self):
        self.lock = threading.Lock()
        self.enabled = True  # Inicia no modo F1: voz + teclado

    def enable(self):
        with self.lock:
            self.enabled = True
        print("[Modo] F1 ativado: voz + teclado.")

    def disable(self):
        with self.lock:
            self.enabled = False
        wake_state.deactivate()
        print("[Modo] F2 ativado: somente teclado.")

    def is_enabled(self):
        with self.lock:
            return self.enabled

    def status(self):
        with self.lock:
            return "voz+teclado" if self.enabled else "somente teclado"


wake_state = WakeState()
tts_guard = TTSGuard()
error_state = ErrorState()
voice_mode = VoiceMode()

# Bloqueia o microfone por alguns segundos após o robô falar.
# Isso evita que ele escute a própria voz e entre em loop.
MIC_BLOCK_UNTIL = 0.0

# ==============================================================================
# OLLAMA E PIPER
# ==============================================================================

def checar_ollama() -> bool:
    try:
        r = requests.get("http://localhost:11434/api/tags", timeout=3)
        return r.status_code == 200
    except Exception:
        return False


def responder(pergunta: str, historico: ConversationHistory) -> str:
    resposta_fixa = detectar_resposta_fixa(pergunta)

    if resposta_fixa:
        historico.add("user", pergunta)
        historico.add("assistant", resposta_fixa)
        return resposta_fixa

    historico.add("user", pergunta)

    # Modo seguro para apresentação:
    # se não encontrar resposta fixa, não chama o Ollama.
    # Isso evita resposta em mandarim, resposta inventada ou travamento por áudio ruim.
    if not USE_OLLAMA:
        resposta = "Desculpe, pode repetir?"
        historico.add("assistant", resposta)
        print("[Seguro] Pergunta fora das respostas fixas. Ollama desativado.")
        return resposta

    try:
        messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        messages += historico.get_recent(LLM_CONTEXT)

        payload = {
            "model": OLLAMA_MODEL,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": 0.2,
                "num_predict": 80,
                "top_p": 0.8,
                "num_ctx": NUM_CTX,
            },
        }

        print(f"[Ollama] Pergunta: '{pergunta}'")
        resp = requests.post(OLLAMA_URL, json=payload, timeout=OLLAMA_TIMEOUT)
        data = resp.json()
        resposta = data.get("message", {}).get("content", "").strip()
        resposta = limpar_resposta_ollama(resposta)

        if not resposta:
            resposta = "Desculpe, pode repetir?"

        if contem_caracteres_asiaticos(resposta):
            print("[Ollama] Resposta descartada por idioma inválido.")
            resposta = "Desculpe, pode repetir?"

        proibidos = [
            "assistente digital", "assistente virtual", "assistente de ia",
            "inteligência artificial", "inteligencia artificial",
        ]

        for termo in proibidos:
            resposta = re.sub(termo, "robô de serviços", resposta, flags=re.IGNORECASE)

        historico.add("assistant", resposta)
        print(f"[Ollama] Resposta: {resposta}")
        return resposta

    except requests.exceptions.Timeout:
        return "Desculpe, pode repetir?"
    except Exception as e:
        print(f"[Erro Ollama] {e}")
        return "Desculpe, pode repetir?"


class PiperTTS:
    def __init__(self):
        self.lock = threading.Lock()
        self.ok = os.path.isfile(PIPER_BIN) and os.path.isfile(PIPER_MODEL)
        if self.ok:
            print(f"[Piper] OK — {os.path.basename(PIPER_MODEL)}")
        else:
            print("[Piper] ERRO: binário ou modelo não encontrado.")

    def say(self, text: str):
        if not text:
            return
        threading.Thread(target=self._speak, args=(text,), daemon=True).start()

    def _speak(self, text: str):
        text_norm = normalizar_para_fala(text)

        with self.lock:
            wav_path = None
            tts_guard.start()

            try:
                with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
                    wav_path = f.name

                proc = subprocess.run(
                    [PIPER_BIN, "--model", PIPER_MODEL, "--output_file", wav_path],
                    input=text_norm.encode("utf-8"),
                    capture_output=True,
                    timeout=30,
                )

                if proc.returncode != 0:
                    print(f"[Piper] Erro: {proc.stderr.decode(errors='ignore')}")
                    return

                if not pygame.mixer.get_init():
                    pygame.mixer.init(frequency=22050, size=-16, channels=1, buffer=512)

                pygame.mixer.music.load(wav_path)
                pygame.mixer.music.play()

                while pygame.mixer.music.get_busy():
                    time.sleep(0.05)

                pygame.mixer.music.unload()
                print("[Piper] Fala finalizada.")

            except Exception as e:
                print(f"[Piper] Erro: {e}")

            finally:
                global MIC_BLOCK_UNTIL

                tts_guard.stop()

                # Depois que o robô termina de falar, o Vosk ainda pode entregar texto atrasado.
                # Por isso bloqueamos o microfone por alguns segundos e desativamos o wake.
                MIC_BLOCK_UNTIL = time.monotonic() + TTS_COOLDOWN
                wake_state.deactivate()

                if wav_path:
                    try:
                        os.unlink(wav_path)
                    except Exception:
                        pass

# ==============================================================================
# VOSK ASR
# ==============================================================================

class VoskASR(threading.Thread):
    def __init__(self, out_q: queue.Queue):
        super().__init__(daemon=True)
        self.out_q = out_q
        self.audio_q = queue.Queue()
        self.running = True

        if not os.path.exists(MODEL_PATH):
            raise FileNotFoundError(f"Modelo Vosk não encontrado: {MODEL_PATH}")

        print("[Vosk] Carregando modelo...")
        self.model = Model(MODEL_PATH)
        self.rec = KaldiRecognizer(self.model, SAMPLE_RATE)
        self.rec.SetWords(True)
        print("[Vosk] OK — modelo carregado.")

    def callback(self, indata, frames, time_info, status):
        if status:
            print(f"[Audio] Status: {status}")
        self.audio_q.put(bytes(indata))

    def process_text(self, text: str):
        text = limpar_texto(text)
        if not text:
            return

        if time.monotonic() < MIC_BLOCK_UNTIL:
            print(f"[ASR] Ignorado por bloqueio pós-fala: '{text}'")
            return

        # Modo F2: ignora completamente comandos vindos do microfone.
        if not voice_mode.is_enabled():
            print(f"[ASR] Ignorado, modo somente teclado: '{text}'")
            return

        if tts_guard.should_ignore_audio():
            print(f"[ASR] Ignorado por TTS/cooldown: '{text}'")
            return

        print(f"[Vosk] Ouvido: '{text}'")

        wake_found, pergunta, wake, score = remover_wake(text)

        if wake_found:
            if pergunta:
                print(f"[Wake] Direto com comando | wake='{wake}' | pergunta='{pergunta}'")
                wake_state.deactivate()
                self.out_q.put(("pergunta", pergunta))
            else:
                print(f"[Wake] Nome detectado | wake='{wake}' | score={score:.2f}")
                wake_state.activate()
            return

        if wake_state.is_active():
            print(f"[Wake] Comando após wake: '{text}'")
            wake_state.deactivate()
            self.out_q.put(("pergunta", text))
        else:
            print(f"[ASR] Ignorado, aguardando UDH-1/Dragão: '{text}'")

    def run(self):
        print(">> Vosk ASR iniciado. Microfone ativo.")

        try:
            with sd.RawInputStream(
                samplerate=SAMPLE_RATE,
                blocksize=BLOCK_SIZE,
                dtype="int16",
                channels=1,
                device=INPUT_DEVICE,
                callback=self.callback,
            ):
                while self.running:
                    data = self.audio_q.get()

                    if self.rec.AcceptWaveform(data):
                        result = json.loads(self.rec.Result())
                        text = result.get("text", "").strip()
                        if text:
                            self.process_text(text)
                    else:
                        # Parcial fica desligado para não poluir o terminal.
                        pass

        except Exception as e:
            print(f"[Erro Vosk] {e}")
            error_state.trigger()

    def stop(self):
        self.running = False

# ==============================================================================
# LLM THREAD
# ==============================================================================

class LLMThread(threading.Thread):
    def __init__(self, in_q: queue.Queue, out_q: queue.Queue, historico: ConversationHistory):
        super().__init__(daemon=True)
        self.in_q = in_q
        self.out_q = out_q
        self.historico = historico
        self.running = True

    def run(self):
        while self.running:
            try:
                tipo, conteudo = self.in_q.get(timeout=0.5)

                if tipo != "pergunta":
                    continue

                resposta = responder(conteudo, self.historico)
                ok = not resposta_ruim(resposta)
                self.out_q.put(("resposta", resposta, ok))

            except queue.Empty:
                continue
            except Exception as e:
                print(f"[Erro LLM] {e}")
                self.out_q.put(("resposta", "Ocorreu um erro interno.", False))

    def stop(self):
        self.running = False

# ==============================================================================
# VISUAL
# ==============================================================================

BG = (18, 24, 38)
GREEN = (56, 214, 97)
BLUE = (57, 136, 235)
RED = (220, 60, 60)
GRAY = (100, 120, 140)
WHITE = (245, 245, 245)

VW, VH = 800.0, 600.0
VCX, VCY = VW / 2, VH / 2
FACE_SCALE = 1.30


def to_screen(surface, x, y):
    W, H = surface.get_size()
    s = min(W / VW, H / VH) * FACE_SCALE
    sx = W / 2 + (x - VCX) * s
    sy = H / 2 + (y - VCY) * s
    return sx, sy, s


def aa_filled_circle(surf, x, y, r, color):
    r = max(1, int(r))
    gfxdraw.filled_circle(surf, int(x), int(y), r, color)
    gfxdraw.aacircle(surf, int(x), int(y), r, color)


def stroke_quad_bezier(surf, p0, p1, p2, width, color, steps=20):
    pts = []
    for i in range(steps + 1):
        t = i / steps
        x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t ** 2 * p2[0]
        y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t ** 2 * p2[1]
        pts.append((x, y))
    if len(pts) > 1:
        pygame.draw.lines(surf, color, False, pts, max(1, int(width)))


def eyes_round(surf, sc, color):
    x1, y1, _ = to_screen(surf, 240, 250)
    x2, y2, _ = to_screen(surf, 560, 250)
    aa_filled_circle(surf, x1, y1, 60 * sc, color)
    aa_filled_circle(surf, x2, y2, 60 * sc, color)


def eyes_half(surf, sc, color):
    for cx, cy in [(240, 250), (560, 250)]:
        sx, sy, _ = to_screen(surf, cx, cy)
        r = int(60 * sc)
        aa_filled_circle(surf, sx, sy, r, color)
        pygame.draw.rect(surf, BG, (int(sx-r), int(sy-r), int(r*2)+2, int(r*0.55)))


def mouth_smile(surf, sc, color):
    p0 = to_screen(surf, 310, 400)[:2]
    p1 = to_screen(surf, 400, 470)[:2]
    p2 = to_screen(surf, 490, 400)[:2]
    stroke_quad_bezier(surf, p0, p1, p2, 30 * sc, color)


def mouth_flat(surf, sc, color):
    x1, y1, _ = to_screen(surf, 330, 430)
    x2, y2, _ = to_screen(surf, 470, 430)
    pygame.draw.line(surf, color, (int(x1), int(y1)), (int(x2), int(y2)), max(1, int(16 * sc)))


def mouth_talking(surf, sc, frame, color):
    cx, cy, _ = to_screen(surf, 400, 450)
    phase = abs((frame % 24) / 12.0 - 1.0)
    h = (40 + 60 * phase) * sc
    pygame.draw.ellipse(surf, color, pygame.Rect(cx - 90 * sc, cy - h / 2, 180 * sc, h))


def draw_green(surf, sc, frame):
    eyes_round(surf, sc, GREEN)
    mouth_smile(surf, sc, GREEN)


def draw_blue(surf, sc, frame):
    eyes_round(surf, sc, BLUE)
    mouth_talking(surf, sc, frame, BLUE)


def draw_red(surf, sc, frame):
    eyes_half(surf, sc, RED)
    mouth_flat(surf, sc, RED)


def draw_white(surf, sc, frame):
    eyes_round(surf, sc, WHITE)
    mouth_smile(surf, sc, WHITE)

EXPRESSIONS = {
    "green": draw_green,
    "blue": draw_blue,
    "red": draw_red,
    "white": draw_white,
}

# ==============================================================================
# MAIN
# ==============================================================================

def main():
    pygame.init()

    screen = pygame.display.set_mode((800, 600), pygame.RESIZABLE)
    pygame.display.set_caption("UNIP Droidians — UDH-1 Vosk")

    clock = pygame.time.Clock()
    font_info = pygame.font.SysFont("DejaVu Sans", 13)

    ollama_ok = checar_ollama()
    print(f"[Ollama] {'OK — ' + OLLAMA_MODEL if ollama_ok else 'OFFLINE'}")

    tts = PiperTTS()
    historico = ConversationHistory(max_turns=MAX_HISTORY)

    asr_queue = queue.Queue()
    llm_queue = queue.Queue()

    asr = VoskASR(asr_queue)
    llm = LLMThread(asr_queue, llm_queue, historico)

    asr.start()
    llm.start()

    print("[Sistema] VERDE=voz+teclado | BRANCO=somente teclado | AZUL=falando | VERMELHO=erro")

    frame = 0
    current_mood = "green"
    running = True

    while running:
        frame += 1

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False

            elif event.type == pygame.KEYDOWN:

                # Atalhos numéricos: funcionam tanto no modo F1 quanto no modo F2.
                if event.key in RESPOSTAS_TECLADO:
                    resposta = RESPOSTAS_TECLADO[event.key]
                    print(f"[Teclado] Atalho pressionado: {pygame.key.name(event.key)}")
                    tts.say(resposta)

                # F1 = modo voz + teclado.
                elif event.key == pygame.K_F1:
                    voice_mode.enable()

                # F2 = modo somente teclado.
                elif event.key == pygame.K_F2:
                    voice_mode.disable()

                # F3 = antigo F1, ativa wake manual.
                elif event.key == pygame.K_F3:
                    if voice_mode.is_enabled():
                        wake_state.activate()
                        print("[Teste] Wake ativado por F3.")
                    else:
                        print("[Teste] F3 ignorado porque está no modo somente teclado.")

                # F4 = antigo F2, envia pergunta de teste.
                elif event.key == pygame.K_F4:
                    if voice_mode.is_enabled():
                        asr_queue.put(("pergunta", "qual seu nome"))
                        print("[Teste] Pergunta por F4: qual seu nome")
                    else:
                        print("[Teste] F4 ignorado porque está no modo somente teclado.")

                elif event.key == pygame.K_ESCAPE:
                    running = False

                elif event.key == pygame.K_SPACE:
                    if voice_mode.is_enabled():
                        wake_state.activate()
                        print("[Sistema] Janela de comando ativada manualmente.")
                    else:
                        print("[Sistema] Espaço ignorado porque está no modo somente teclado.")

                elif event.key == pygame.K_c and pygame.key.get_mods() & pygame.KMOD_CTRL:
                    historico.clear()

        try:
            while not llm_queue.empty():
                tipo, conteudo, ok = llm_queue.get_nowait()

                if tipo == "resposta":
                    if not ok:
                        error_state.trigger()
                    tts.say(conteudo)

        except Exception as e:
            print(f"[Erro fila principal] {e}")
            error_state.trigger()

        if tts_guard.is_speaking():
            current_mood = "blue"
        elif error_state.active():
            current_mood = "red"
        elif not voice_mode.is_enabled():
            current_mood = "white"
        else:
            current_mood = "green"

        screen.fill(BG)
        _, _, sc = to_screen(screen, 0, 0)
        EXPRESSIONS[current_mood](screen, sc, frame)

        W, H = screen.get_size()
        info = (
            f"Modo: {voice_mode.status()} | "
            f"Vosk: OK | "
            f"Ollama: {'OFF seguro' if not USE_OLLAMA else ('OK ' + OLLAMA_MODEL if ollama_ok else 'offline')} | "
            f"Piper: {'OK' if tts.ok else 'ERRO'} | "
            f"Mem: {historico.summary()} | "
            f"Mic: {tts_guard.status()} | "
            f"Wake: {wake_state.status()} | "
            f"[F1] voz+teclado | [F2] teclado | [F3] wake | [F4] teste | [1-8] falas | [ESC] sair"
        )

        screen.blit(font_info.render(info, True, GRAY), (10, H - 22))

        pygame.display.flip()
        clock.tick(30)

    print("[Sistema] Encerrando...")
    asr.stop()
    llm.stop()
    pygame.quit()
    sys.exit()


if __name__ == "__main__":
    main()
