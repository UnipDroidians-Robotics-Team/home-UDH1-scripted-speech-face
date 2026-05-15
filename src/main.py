#!/usr/bin/env python3

# -*- coding: utf-8 -*-

"""

UNIP Face Integrado — Rosto Reativo com QA Offline e Escuta Contínua



- Contexto: Baseado no TDP da equipe UNIDroid@Home (RoboCup Brazil).

- ASR: Escuta contínua (sem wake-word).

- QA: Transformers offline.

"""



import os

import sys

import time

import threading

import queue

import pygame

from pygame import gfxdraw

import speech_recognition as sr

import pyttsx3



# --- Dependências para o QA Offline ---

try:

    from transformers import pipeline, AutoTokenizer, AutoModelForQuestionAnswering

    TRANSFORMERS_OK = True

except ImportError:

    print("[AVISO] Biblioteca 'transformers' não encontrada. QA desativado.")

    TRANSFORMERS_OK = False



# =================================================================================

# ===== PARTE 1: CONFIGURAÇÃO DO MODELO E CONTEXTO (TDP UNIDROIDS) ================

# =================================================================================



qa_pipeline = None

if TRANSFORMERS_OK:

    # Certifique-se de que esta pasta existe ou aponte para um modelo do HuggingFace

    # Exemplo: "deepset/roberta-base-squad2" se tiver internet, ou caminho local.

    PASTA_MODELO = "deepset/roberta-base-squad2"

   

    print("[SETUP QA] Carregando modelo de IA...")

    try:

        tokenizer = AutoTokenizer.from_pretrained(PASTA_MODELO)

        model = AutoModelForQuestionAnswering.from_pretrained(PASTA_MODELO)

        qa_pipeline = pipeline("question-answering", model=model, tokenizer=tokenizer)

        print(" -> Modelo QA carregado!")

    except Exception as e:

        print(f"[ERRO QA] Falha ao carregar modelo: {e}")

        qa_pipeline = None



# --- Contextos Baseados no TDP (Em Inglês para funcionar com ASR en-US) ---

# Informações extraídas do documento 'Robocup_Brazil_UNIDRoiD.docx'



context_team = """

The team name is UNIDroids, from Universidade Paulista (UNIP) in Sao Jose dos Campos, Brazil.

This is the team's first year in the RoboCup At Home competition.

The members are Ramon, William and Igor.

"""



context_robot_specs = """

The robot is a service robot designed for domestic tasks.

It uses a differential drive system based on hoverboard brushless motors (36V).

For perception, it uses an RPLIDAR C1 for SLAM and a RealSense D457 camera for object recognition.

The main processing unit is a Dell Notebook combined with an NVIDIA Jetson Xavier.

It has two 6-DOF robotic arms for manipulation.

The software architecture is based on ROS 2 Humble and Python.

"""



context_identity = "My name is UDH-11. I am a service robot built to help with household chores. The members are Ramon, William and Igor."



# Concatena tudo para o modelo buscar a resposta

contextos_gerais = [context_team, context_robot_specs, context_identity]



def responder_com_base_no_contexto(pergunta: str):

    if not qa_pipeline:

        return "My AI brain is currently offline."



    print(f"\n[QA] Processando pergunta: '{pergunta}'")

    contexto_completo = " ".join(contextos_gerais)

   

    # O modelo busca a resposta no texto do TDP

    resultado = qa_pipeline(question=pergunta, context=contexto_completo)

    resposta = resultado['answer']

    confianca = resultado['score']

   

    print(f"[QA] Resposta: '{resposta}' (Score: {confianca:.2f})")

   

    if confianca > 0.15: # Filtro de confiança leve

        return resposta

    else:

        return "I am not sure based on my current data."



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

        self.engine = pyttsx3.init()

        self.is_speaking = False



    def say(self, text):

        if not self.is_speaking and text:

            self.is_speaking = True

            def run():

                try:

                    self.engine.say(text)

                    self.engine.runAndWait()

                finally:

                    self.is_speaking = False

            threading.Thread(target=run, daemon=True).start()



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

                    text = r.recognize_google(audio, language="en-US")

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

    pygame.display.set_caption("UNIDroid Interface - Escuta Contínua")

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