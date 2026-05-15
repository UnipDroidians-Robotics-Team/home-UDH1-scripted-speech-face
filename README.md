# UnipDroidians Speech Face

Sistema de comunicação e expressão facial para robôs da equipe **UnipDroidians Robotics Team**.

Este repositório reúne os códigos responsáveis por permitir que o robô reconheça comandos de voz, responda com frases pré-definidas, reproduza fala sintetizada e exiba um rosto animado sincronizado com a comunicação.

---

## Sobre o projeto

O **UnipDroidians Speech Face** tem como objetivo desenvolver uma interface de comunicação mais natural entre humanos e robôs, combinando:

- reconhecimento de fala;
- respostas programadas;
- síntese de voz;
- animação facial;
- sincronização entre fala e expressões do rosto.

Este módulo faz parte do desenvolvimento dos sistemas de interação humano-robô da equipe.

---

## Objetivos

- Criar um sistema simples de escuta e resposta para o robô.
- Permitir que o robô responda a frases pré-definidas.
- Exibir um rosto animado em tela.
- Sincronizar expressões faciais com a fala do robô.
- Organizar o código de forma clara para facilitar manutenção e evolução.
- Servir como base para futuros módulos de comunicação da equipe.

---

## Funcionalidades previstas

- [ ] Reconhecimento de fala por microfone.
- [ ] Banco de perguntas e respostas pré-definidas.
- [ ] Resposta por síntese de voz.
- [ ] Rosto animado utilizando interface gráfica.
- [ ] Sincronização da boca com a fala.
- [ ] Expressões faciais básicas.
- [ ] Organização modular do código.
- [ ] Documentação de instalação e uso.

---

## Tecnologias utilizadas

As principais tecnologias previstas para este projeto são:

- **Python**
- **Pygame**
- **SpeechRecognition**
- **pyttsx3**
- Bibliotecas auxiliares para áudio, interface gráfica e controle de fluxo

As tecnologias podem ser alteradas conforme a evolução do projeto.

---

## Estrutura inicial do repositório

A estrutura recomendada para este projeto é:

```text
unipdroidians-speech-face/
│
├── README.md
├── .gitignore
├── requirements.txt
│
├── src/
│   ├── main.py
│   ├── speech_recognition_module.py
│   ├── text_to_speech_module.py
│   ├── face_animation.py
│   └── responses.py
│
├── assets/
│   ├── images/
│   ├── sounds/
│   └── fonts/
│
├── docs/
│   ├── installation.md
│   ├── usage.md
│   └── development_notes.md
│
└── tests/
    └── test_basic.py