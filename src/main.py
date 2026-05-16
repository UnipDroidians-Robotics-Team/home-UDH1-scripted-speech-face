#!/usr/bin/env python3

# -*- coding: utf-8 -*-

"""

UNIP Face Integrado — Rosto Reativo com QA Offline e Escuta Contínua

- Contexto: Baseado no TDP da equipe UNIDroid@Home (RoboCup Brazil).

- ASR: Escuta contínua (sem wake-word).

"""

import sys

import time

import threading

import queue

import pygame

from pygame import gfxdraw

import speech_recognition as sr

import pyttsx3

# =================================================================================

# ===== PARTE 1: FRASES SCRIPTADAS ================================================

# =================================================================================

RESPOSTAS_PRE_DEFINIDAS = {
    "olá": "Olá! Eu sou o UDH-1, robô da equipe UNIP Droidians.",
    "qual é o seu nome": "Meu nome é UDH-1.",
    "quem criou você": "Eu fui criado pela equipe UNIP Droidians.",
    "o que você faz": "Eu sou um robô de serviço desenvolvido para auxiliar em tarefas domésticas.",
    "qual é a sua equipe": "Minha equipe é a UNIP Droidians, da Universidade Paulista.",
    "se apresente": "E aí, galerinha! Eu sou o UD-H1, o primeiro protótipo de robô de serviços desenvolvido pela UNIP! Já representei a universidade na RoboCup, na categoria Home... e sobrevivi a humanos derrubando objetos no chão o tempo todo... hahaha"
}


def responder_com_base_no_contexto(pergunta: str):
    pergunta = pergunta.lower().strip()

    for frase_chave, resposta in RESPOSTAS_PRE_DEFINIDAS.items():
        if frase_chave in pergunta:
            return resposta

    return "Desculpe, ainda não sei responder isso."


# =================================================================================

# ===== PARTE 2: VISUAL (ROSTO) ===================================================

# =================================================================================


BG = (30, 39, 52)

CYAN = (46, 235, 215)

RED = (248, 82, 82)

WHITE = (255, 255, 255)

VW, VH = 800.0, 600.0

VCX, VCY = VW / 2, VH / 2

FACE_SCALE = 1.3


def to_screen(surface, x, y):

    W, H = surface.get_size()

    s = min(W / VW, H / VH) * FACE_SCALE

    return (W/2 + (x - VCX)*s), (H/2 + (y - VCY)*s), s


def aa_filled_circle(surf, x, y, r, color):

    if r < 1: r = 1

    gfxdraw.filled_circle(surf, int(x), int(y), int(r), color)

    gfxdraw.aacircle(surf, int(x), int(y), int(r), color)


def stroke_quad_bezier(surf, p0, p1, p2, width, color, steps=20):

    points = []

    for i in range(steps + 1):

        t = i / steps

        x = (1-t)**2 * p0[0] + 2*(1-t)*t * p1[0] + t**2 * p2[0]

        y = (1-t)**2 * p0[1] + 2*(1-t)*t * p1[1] + t**2 * p2[1]

        points.append((x, y))

    if len(points) > 1:

        pygame.draw.lines(surf, color, False, points, int(width))


# --- Expressões ---

def eyes_std(s, sc):

    aa_filled_circle(s, *to_screen(s, 240, 250)[:2], 60*sc, CYAN)

    aa_filled_circle(s, *to_screen(s, 560, 250)[:2], 60*sc, CYAN)


def mouth_smile(s, sc):

    p0, p1, p2 = to_screen(s, 310, 400)[:2], to_screen(s, 400, 470)[:2], to_screen(s, 490, 400)[:2]

    stroke_quad_bezier(s, p0, p1, p2, 30*sc, CYAN)


def mouth_talking(s, sc):

    cx, cy = to_screen(s, 400, 450)[:2]

    rect = pygame.Rect(cx - 100*sc, cy - 60*sc, 200*sc, 120*sc)

    pygame.draw.ellipse(s, CYAN, rect)


def mouth_think(s, sc): # Boca reta para quando estiver pensando

    x1, y1 = to_screen(s, 330, 420)[:2]

    x2, y2 = to_screen(s, 470, 420)[:2]

    pygame.draw.line(s, CYAN, (x1, y1), (x2, y2), int(20*sc))


EXPRESSIONS = {

    "default": lambda s, sc: (eyes_std(s, sc), mouth_smile(s, sc)),

    "talking": lambda s, sc: (eyes_std(s, sc), mouth_talking(s, sc)),

    "thinking": lambda s, sc: (eyes_std(s, sc), mouth_think(s, sc)),

}


# =================================================================================

# ===== PARTE 3: AUDIO E THREADS ==================================================

# =================================================================================


class TTSEngine:
    def __init__(self):
        self.is_speaking = False
        self.lock = threading.Lock()

    def say(self, text):
        if not text:
            return

        threading.Thread(target=self._speak, args=(text,), daemon=True).start()

    def _speak(self, text):
        with self.lock:
            try:
                self.is_speaking = True
                print(f"[TTS] Falando: {text}")

                engine = pyttsx3.init()

                voices = engine.getProperty("voices")
                engine.setProperty("voice", voices[1].id)
                engine.setProperty("rate", 160)
                engine.setProperty("volume", 1.0)

                print("\nVOZES DISPONÍVEIS:")
                for i, voice in enumerate(voices):
                    print(f"{i}: {voice.name}")
                    print(f"   ID: {voice.id}")
                    print()

                engine.say(text)
                engine.runAndWait()
                engine.stop()

                print("[TTS] Fala finalizada")

            except Exception as e:
                print(f"[Erro TTS] {e}")

            finally:
                self.is_speaking = False



class ASRThread(threading.Thread):

    def __init__(self, out_queue):

        super().__init__(daemon=True)

        self.out_q = out_queue

        self.running = True


    def run(self):

        r = sr.Recognizer()

        # Ajuste fino para ambiente ruidoso

        r.energy_threshold = 1000

        r.dynamic_energy_threshold = True


        with sr.Microphone() as source:

            print(">> Calibrando microfone... (silêncio)")

            r.adjust_for_ambient_noise(source, duration=1.5)

            print(">> Escuta contínua ATIVADA. Pode falar.")


            while self.running:

                try:

                    # phrase_time_limit evita que ele fique ouvindo para sempre

                    audio = r.listen(source, timeout=None, phrase_time_limit=5)

                    text = r.recognize_google(audio, language="pt-BR")

                    if text:

                        self.out_q.put(text)

                except (sr.WaitTimeoutError, sr.UnknownValueError):

                    continue # Ignora silêncio ou voz ininteligível

                except Exception as e:

                    print(f"[Erro ASR] {e}")

                    time.sleep(0.5)


# =================================================================================

# ===== MAIN LOOP =================================================================

# =================================================================================


def main():

    pygame.init()

    screen = pygame.display.set_mode((800, 600), pygame.RESIZABLE)

    pygame.display.set_caption("UNIP Droidians - Escuta Contínua")

    clock = pygame.time.Clock()

    font = pygame.font.SysFont("Arial", 20)


    tts = TTSEngine()

    asr_queue = queue.Queue()

    asr = ASRThread(asr_queue)

    asr.start()


    # Estado inicial

    current_mood = "default"

    status_msg = "Ouvindo..."


    running = True

    while running:

        # 1. Eventos Pygame

        for event in pygame.event.get():

            if event.type == pygame.QUIT:

                running = False


        # 2. Lógica de Voz (SEM WAKE WORD)

        # Se algo chegar na fila, processamos imediatamente como pergunta

        try:

            if not asr_queue.empty():

                user_text = asr_queue.get_nowait()

                print(f"User: {user_text}")


                # Muda rosto para "pensando"

                current_mood = "thinking"

                status_msg = f"Processando: {user_text}"


                # Força atualização da tela imediata para feedback visual

                screen.fill(BG)

                _, _, s = to_screen(screen, 0, 0)

                EXPRESSIONS["thinking"](screen, s)

                pygame.display.flip()


                # Processa resposta (Bloqueia levemente a thread principal, ideal seria outra thread)

                resposta = responder_com_base_no_contexto(user_text)


                # Responde

                tts.say(resposta)

                status_msg = f"R: {resposta}"


        except Exception:

            pass


        # 3. Atualização do Estado Visual

        if tts.is_speaking:

            current_mood = "talking"

        else:

            current_mood = "default"


        # 4. Renderização

        screen.fill(BG)

        _, _, scale = to_screen(screen, 0, 0)


        if current_mood in EXPRESSIONS:

            EXPRESSIONS[current_mood](screen, scale)


        # Info na tela

        text_surf = font.render(f"Status: {status_msg}", True, WHITE)

        screen.blit(text_surf, (10, 10))


        pygame.display.flip()

        clock.tick(30)


    pygame.quit()

    sys.exit()


if __name__ == "__main__":

    main()
