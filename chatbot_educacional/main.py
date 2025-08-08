import os
from dotenv import load_dotenv
import google.generativeai as genai
import wikipedia
from gtts import gTTS
import playsound
import sqlite3
import threading
import customtkinter as ctk
from tkinter import messagebox

load_dotenv()
api_key = os.getenv("GEMINI_API_KEY")
if not api_key:
    raise ValueError("Chave GEMINI_API_KEY não encontrada. Verifique seu arquivo .env")
genai.configure(api_key=api_key)
wikipedia.set_lang("pt")

# Banco de dados
def criar_banco():
    conn = sqlite3.connect('educacional.db')
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS quiz (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            area TEXT,
            pergunta TEXT,
            resposta TEXT
        )
    ''')
    conn.commit()
    conn.close()

def adicionar_pergunta(area, pergunta, resposta):
    conn = sqlite3.connect('educacional.db')
    c = conn.cursor()
    c.execute("INSERT INTO quiz (area, pergunta, resposta) VALUES (?, ?, ?)", (area, pergunta, resposta))
    conn.commit()
    conn.close()

def fazer_quiz(area, parent):
    conn = sqlite3.connect('educacional.db')
    c = conn.cursor()
    c.execute("SELECT pergunta, resposta FROM quiz WHERE area = ?", (area,))
    perguntas = c.fetchall()
    conn.close()
    if not perguntas:
        messagebox.showinfo("Quiz", f"Não há perguntas cadastradas para a área '{area}'.", parent=parent)
        return
    for pergunta, resposta in perguntas:
        resp = ctk.simpledialog.askstring("Quiz", pergunta, parent=parent)
        if resp is None:
            break
        if resp.strip().lower() == resposta.lower():
            messagebox.showinfo("Resultado", "✅ Correto!", parent=parent)
        else:
            messagebox.showinfo("Resultado", f"❌ Errado. A resposta certa é: {resposta}", parent=parent)

# Gemini AI responder
def resposta_ia(pergunta):
    try:
        model = genai.GenerativeModel("models/gemini-2.5-pro")
        response = model.generate_content(pergunta)
        return response.text
    except Exception as e:
        return f"[Erro Gemini]: {e}"

# Wikipedia resumo
def buscar_wikipedia(termo):
    try:
        return wikipedia.summary(termo, sentences=3)
    except Exception as e:
        return f"[Erro Wikipedia]: {e}"

# TTS
def falar_texto(texto):
    try:
        tts = gTTS(text=texto, lang='pt')
        filename = "fala.mp3"
        tts.save(filename)
        playsound.playsound(filename)
        os.remove(filename)
    except Exception as e:
        messagebox.showerror("Erro TTS", str(e))

# Interface de chat com CTkinter
class ChatBotGUI(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Chatbot Educacional")
        self.geometry("700x600")
        self.resizable(False, False)
        criar_banco()

        ctk.set_appearance_mode("light")  # ou "dark"
        ctk.set_default_color_theme("blue")  # temas: "blue", "dark-blue", "green"

        # Área de mensagens (texto com scrollbar)
        self.text_area = ctk.CTkTextbox(self, wrap="word", state='disabled',
                                       fg_color="#ffffff", text_color="#333333",
                                       font=("Helvetica", 12))
        self.text_area.pack(expand=True, fill='both', padx=10, pady=10)

        # Frame para input
        self.input_frame = ctk.CTkFrame(self)
        self.input_frame.pack(fill='x', padx=10, pady=(0,10))

        self.user_input = ctk.CTkEntry(self.input_frame, font=("Helvetica", 14))
        self.user_input.pack(side='left', fill='x', expand=True, padx=(10,5), pady=10)
        self.user_input.bind("<Return>", self.enviar_mensagem)

        self.send_button = ctk.CTkButton(self.input_frame, text="Enviar", command=self.enviar_mensagem,
                                        fg_color="#1da1f2", text_color="white",
                                        font=("Helvetica", 12, "bold"))
        self.send_button.pack(side='right', padx=(5,10), pady=10)

        # Estado do diálogo para controle do fluxo
        self.estado = "inicio"
        self.area = None

        # Mensagem inicial
        self.inserir_texto_bot("Olá! Eu sou seu chatbot educacional. Sobre qual área você gostaria de aprender? "
                              "Matemática, Ciências, História ou Geografia?")

    def inserir_texto_bot(self, texto):
        self.text_area.configure(state='normal')
        self.text_area.insert(ctk.END, f"🤖: {texto}\n\n")
        self.text_area.configure(state='disabled')
        self.text_area.see(ctk.END)

    def inserir_texto_user(self, texto):
        self.text_area.configure(state='normal')
        self.text_area.insert(ctk.END, f"Você: {texto}\n\n")
        self.text_area.configure(state='disabled')
        self.text_area.see(ctk.END)

    def enviar_mensagem(self, event=None):
        texto = self.user_input.get().strip()
        if not texto:
            return
        self.inserir_texto_user(texto)
        self.user_input.delete(0, ctk.END)
        # Processar a mensagem em outra thread para não travar GUI
        threading.Thread(target=self.processar_resposta, args=(texto,)).start()

    def processar_resposta(self, texto):
        if self.estado == "inicio":
            area = texto.lower()
            areas_validas = ["matemática", "matematica", "ciências", "ciencias", "história", "historia", "geografia"]
            if area not in areas_validas:
                self.inserir_texto_bot("Desculpe, não entendi. Por favor, escolha uma dessas áreas: Matemática, Ciências, História ou Geografia.")
                return
            self.area = area
            self.estado = "subarea"
            self.inserir_texto_bot(f"Legal! Você escolheu {self.area.capitalize()}. Agora me diga: em qual tópico você quer aprender? "
                                   "Por exemplo, para Matemática: Álgebra, Geometria ou Cálculo. Para Ciências: Biologia, Física ou Química.")
        elif self.estado == "subarea":
            subarea = texto.lower()
            self.estado = "pergunta_limites" if (self.area.startswith("matematica") and subarea in ["cálculo", "calculo"]) else "aprofunda"
            if self.estado == "pergunta_limites":
                self.inserir_texto_bot("Você já estudou o conceito de limites em cálculo? Responda com sim ou não.")
            else:
                self.inserir_texto_bot(f"Ok, vou aprofundar sobre {subarea.capitalize()} em {self.area.capitalize()}. Aguarde um momento...")
                self.aprofundar_tema(subarea)
                self.estado = "finalizar"
        elif self.estado == "pergunta_limites":
            if texto.lower() in ["sim", "s", "yes", "y"]:
                self.inserir_texto_bot("Ótimo! Vamos praticar alguns problemas de limites.")
                self.estado = "finalizar"
            elif texto.lower() in ["não", "nao", "n", "no"]:
                self.inserir_texto_bot("Vamos começar do básico sobre limites.")
                self.estado = "finalizar"
            else:
                self.inserir_texto_bot("Por favor, responda com sim ou não.")
                return
        elif self.estado == "finalizar":
            if texto.lower() in ["quiz", "fazer quiz", "quiz matemática", "quiz matematica"]:
                self.inserir_texto_bot("Ok! Vou iniciar um quiz de matemática para você.")
                fazer_quiz("matematica", self)
                self.inserir_texto_bot("Quiz finalizado! Se quiser, podemos continuar conversando.")
            elif texto.lower() in ["aprofundar", "mais", "explorar", "continuar"]:
                self.inserir_texto_bot("Sobre qual outro tema você quer aprender ou aprofundar?")
                self.estado = "inicio"
            elif texto.lower() in ["sair", "finalizar", "fim", "encerrar"]:
                self.inserir_texto_bot("Obrigado por usar o chatbot educacional! Até logo!")
                self.user_input.configure(state="disabled")
                self.send_button.configure(state="disabled")
            else:
                resposta = resposta_ia(texto)
                self.inserir_texto_bot(resposta)
        else:
            self.inserir_texto_bot("Desculpe, não entendi. Vamos tentar de novo.")
            self.estado = "inicio"

    def aprofundar_tema(self, termo):
        resumo = buscar_wikipedia(termo)
        explicacao = resposta_ia(f"Explique de forma aprofundada sobre: {termo}")
        self.inserir_texto_bot(f"📚 Wikipedia:\n{resumo}\n\n🤖 IA:\n{explicacao}")

if __name__ == "__main__":
    app = ChatBotGUI()
    app.mainloop()
