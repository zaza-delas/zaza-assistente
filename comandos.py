# =====================================================================
#  COMANDOS DO ZAZA  ->  esta é a SUA parte. Mexa à vontade.
#
#  Como funciona:
#    - `frase` chega minúscula, sem acento e sem pontuação.
#        "Abre o CS, por favor!"  ->  "abre o cs por favor"
#    - `lingua` é "pt", "en" ou "es" (a língua que você falou).
#    - tem(frase, [...])  -> True se a frase tem QUALQUER uma das palavras.
#    - fala(lingua, pt, en, es) -> escolhe a resposta na sua língua.
#      Cada uma pode ser uma frase ou uma LISTA de frases: ele sorteia uma.
#    - O que a função devolver, o assistente fala em voz alta.
#      Devolver None = ele fica quieto.
#
#  Pra criar um comando novo: copie um bloco `if` e troque as palavras.
#  Salvou o arquivo? Reinicie o assistente (ícone perto do relógio > Sair, e abre de novo).
# =====================================================================

import threading
from acoes import *
import acoes, programas, pesquisa

ABRIR = ["abre", "abrir", "abra", "open", "abri", "abrime", "inicia", "start", "launch", "bota", "coloca"]
FECHAR = ["fecha", "fechar", "feche", "close", "cierra", "cerrar", "mata", "kill"]
PERGUNTA = ["o que e", "o que significa", "quem", "qual e", "quanto", "quantos", "quantas", "qual", "quais",
            "quando", "onde", "por que", "porque", "como", "what", "who", "how", "when", "where", "why", "which",
            "que es", "quien", "cuanto", "whats", "whos", "hows", "cuantos", "cual", "cuando", "donde", "por que", "como"]

esperando = None   # quando ele faz uma pergunta, guarda aqui o que tá esperando


# ---------- jeito de responder (sorteia uma) ----------
def ok_abrir(l, x):
    return fala(l, [f"Fechou, abrindo o {x}", f"Já é, {x} na tela", f"Bora, abrindo o {x}"],
                   [f"Bet, opening {x}", f"Say less, {x} coming up", f"I got you, opening {x}"],
                   [f"Listo, abriendo {x}", f"De una, parce, abriendo {x}", f"Dale, ya te abro {x}"])


def ok_fechar(l, x):
    return fala(l, [f"Fechei o {x}", f"Pronto, {x} fechado", f"Tchau, {x}"],
                   [f"Done, closed {x}", f"Bet, {x} is gone", f"Aight, {x} closed"],
                   [f"Listo, cerré {x}", f"Hecho, parce, {x} cerrado"])


def ok_curto(l):
    return fala(l, ["Fechou", "Feito", "Já é", "Pronto"], ["Bet", "Got you", "Done", "Say less"],
                   ["Listo", "Dale", "De una", "Hecho"])


def pesquisar_e_falar(busca, lingua, ja_abriu):
    """Fala um "deixa eu ver" na hora, pesquisa e devolve a resposta. Busca falhou: abre no navegador."""
    navegador = NOME_NAVEGADOR.get(acoes.NAVEGADOR, "navegador")
    if not pesquisa.eh_clima(busca) and acoes._falar:
        acoes._falar(fala(lingua, ["Pera, deixa eu ver", "Só um segundo", "Deixa eu ver aqui"],
                                  ["Hold up, lemme check", "One sec", "Lemme look that up"],
                                  ["Déjame ver, parce", "Un segundo", "Ya te busco"]), lingua)
    r = pesquisa.responder(busca, lingua, log=lambda t: FEITO.append(t))
    if r:
        return r
    if not ja_abriu:
        pesquisar(busca)
    return fala(lingua, f"A busca não respondeu agora, abri no {navegador} pra você",
                        f"Search ain't responding right now, I pulled it up in {navegador}",
                        f"La búsqueda no respondió, te lo abrí en {navegador}")


def responder(frase, lingua):
    global esperando
    navegador = NOME_NAVEGADOR.get(acoes.NAVEGADOR, "navegador")

    # ---------- TIMER (vem antes porque "para o timer" tem "para") ----------
    pergunta_timer, esperando = esperando == "timer", None

    if tem(frase, ["timer", "temporizador", "alarme", "alarm"]) and \
       tem(frase, ["para", "parar", "stop", "cancela", "cancelar", "cancel", "desliga", "apaga", "deten", "quita"]):
        if cancelar_timers():
            return fala(lingua, ["Timer cancelado", "Fechou, cancelei o timer"],
                                ["Bet, timer's off", "Timer canceled"], ["Listo, cancelé el temporizador"])
        return fala(lingua, "Não tem timer rodando", "No timer running, my boy", "No hay temporizador, parce")

    if pergunta_timer or tem(frase, ["timer", "timing", "temporizador", "me lembra", "me avisa",
                                     "remind me", "recuerdame", "avisame"]):
        segundos = achar_tempo(frase)
        if segundos:
            timer(segundos, fala(lingua, ["Ó, deu o tempo!", "Zaza, acabou o tempo!"],
                                         ["Yo, time's up!", "Ayo, timer's done!"],
                                         ["¡Parce, se acabó el tiempo!", "¡Oye, ya es la hora!"]), lingua)
            t = {k: tempo_falado(segundos, k) for k in ("pt", "en", "es")}
            return fala(lingua, [f"Fechou, timer de {t['pt']}", f"Tá marcado, {t['pt']}"],
                                [f"Bet, I'll get it for ya. {t['en']} on the clock", f"Say less, {t['en']} timer"],
                                [f"De una, temporizador de {t['es']}", f"Listo, parce, {t['es']}"])
        if not pergunta_timer:
            esperando = "timer"          # a próxima fala vira a resposta, sem precisar do "hey zaza"
            return fala(lingua, "De quanto tempo?", "For how long?", "¿De cuánto tiempo?")

    # ---------- ABRIR ----------
    if tem(frase, ABRIR):
        if tem(frase, ["cs", "counter", "csgo", "cs2", "counter strike"]):
            abrir("steam://rungameid/730")
            return ok_abrir(lingua, "CS")

        if tem(frase, ["youtube"]):
            abrir_no_navegador("https://www.youtube.com")
            return ok_abrir(lingua, "YouTube")

        if tem(frase, ["spotify"]):
            abrir("spotify:")
            return ok_abrir(lingua, "Spotify")

        if tem(frase, ["discord"]):
            abrir("discord://")
            return ok_abrir(lingua, "Discord")

        if tem(frase, ["brave"]):
            abrir_no_navegador("", "brave")
            return ok_abrir(lingua, "Brave")

        if tem(frase, ["chrome"]):
            abrir_no_navegador("", "chrome")
            return ok_abrir(lingua, "Chrome")

        if tem(frase, ["navegador", "browser", "internet"]):
            abrir_no_navegador("")
            return ok_abrir(lingua, navegador)

        # qualquer outro programa do menu Iniciar ("abre o obs", "abre o premiere")
        resto = depois_de(frase, ABRIR)
        if resto:
            nome = programas.abrir(resto)
            if nome:
                return ok_abrir(lingua, nome)
            r = programas._pedido(resto)
            return fala(lingua, f"Não achei {r} no PC", f"Couldn't find {r} on this PC", f"No encontré {r} en el PC")

    # ---------- FECHAR ----------
    if tem(frase, FECHAR):
        fixos = {"brave": ("brave.exe", "Brave"), "chrome": ("chrome.exe", "Chrome"), "spotify": ("Spotify.exe", "Spotify"),
                 "discord": ("Discord.exe", "Discord"), "cs": ("cs2.exe", "CS"), "counter": ("cs2.exe", "CS"),
                 "edge": ("msedge.exe", "Edge")}
        for palavra, (exe, nome) in fixos.items():
            if tem(frase, [palavra]):
                fechar(exe)
                return ok_fechar(lingua, nome)
        if tem(frase, ["navegador", "browser"]):
            fechar({"brave": "brave.exe", "chrome": "chrome.exe", "edge": "msedge.exe"}.get(acoes.NAVEGADOR, "brave.exe"))
            return ok_fechar(lingua, navegador)
        resto = depois_de(frase, FECHAR)
        if resto:
            nome = programas.fechar(resto)
            if nome:
                return ok_fechar(lingua, nome)
            r = programas._pedido(resto)
            return fala(lingua, f"Não achei {r} aberto", f"{r} ain't open", f"{r} no está abierto")

    # ---------- MÍDIA ----------
    if tem(frase, ["mudo", "mute", "silencia", "silenciar", "unmute", "desmuta"]):
        mudo()
        return ok_curto(lingua)

    if tem(frase, ["aumenta", "sobe", "volume up", "louder", "turn it up", "sube", "subele"]):
        volume_mais()
        return fala(lingua, ["Aumentei", "Subindo o som"], ["Turned it up", "Bet, louder"], ["Subido, parce", "Listo, más duro"])

    if tem(frase, ["abaixa", "diminui", "volume down", "lower", "turn it down", "baja", "bajale"]):
        volume_menos()
        return fala(lingua, ["Abaixei", "Baixando"], ["Turned it down", "Got you, quieter"], ["Listo, más bajito", "Bajado"])

    if tem(frase, ["proxima", "next", "skip", "pula", "siguiente"]):
        proxima()
        return fala(lingua, ["Próxima", "Pulando"], ["Skipped", "Next one"], ["Siguiente", "Listo, la otra"])

    if tem(frase, ["anterior", "previous", "volta a musica", "go back"]):
        anterior()
        return ok_curto(lingua)

    if tem(frase, ["pausa", "pause", "play", "continua", "resume", "despausa"]):
        play_pause()
        return ok_curto(lingua)

    # ---------- PESQUISA (fala a resposta e abre no navegador) ----------
    busca = depois_de(frase, ["pesquisa no google", "pesquisa", "procura", "search google for", "google",
                              "search for", "look up", "busca en google", "busca"])
    if busca:
        if acoes.CONFIG.get("pesquisa_abre_navegador", True):
            threading.Thread(target=pesquisar, args=(busca,), daemon=True).start()
        return pesquisar_e_falar(busca, lingua, ja_abriu=acoes.CONFIG.get("pesquisa_abre_navegador", True))

    # ---------- HORA ----------
    if tem(frase, ["que horas", "what time", "que hora"]):
        return hora_falada(lingua)

    # ---------- PARAR ----------
    if tem(frase, ["para", "parar", "stop", "cala", "silencio", "chega", "cancela", "deja", "nevermind", "never mind"]):
        return None

    # ---------- PERGUNTA SOLTA ("quem ganhou a copa de 2022") ----------
    if any(frase.startswith(p + " ") for p in PERGUNTA) or tem(frase, ["clima", "weather", "temperatura"]):
        return pesquisar_e_falar(frase, lingua, ja_abriu=False)

    # Nada bateu (termina com ? = ele já fica ouvindo de novo)
    return fala(lingua, ["Não peguei essa, fala de novo?", "Hmm, não entendi. Repete?"],
                        ["My bad, didn't catch that. Come again?", "Huh? Say that again?"],
                        ["Perdón, no te entendí. ¿Repites?", "¿Cómo así? ¿Otra vez?"])
