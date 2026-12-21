# Zaza Assistente: rosto na tela, ícone perto do relógio e janela de ajustes.
# Abrir com:  venv\Scripts\pythonw.exe ui.py   (o iniciar.bat já faz isso)
import os, sys, json, time, threading, queue, traceback

AQUI = os.path.dirname(os.path.abspath(__file__))
os.chdir(AQUI)
sys.path.insert(0, AQUI)
for _s in (sys.stdout, sys.stderr):              # emoji no log não pode derrubar nada
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import atualizar
try:
    atualizar.voltar_se_quebrou()                # versão nova que não abriu 2 vezes: volta a anterior
except Exception:
    pass

import config as C
import rotinas
from assistente import log, HISTORICO

VERSAO = "0.3"
WIN = sys.platform == "win32"
painel = None          # janela principal
rosto = None           # janela transparente do rosto
motor = None           # o Assistente (carrega depois que as janelas abrem)
icone = None           # ícone da bandeja
saindo = False

COMANDOS_BASE = [
    ["Abrir ou fechar qualquer programa do PC", ["abre o obs", "close steam", "abre el premiere"]],
    ["Abrir o CS", ["abre o cs", "open counter", "abre el cs"]],
    ["Abrir o YouTube no seu navegador", ["abre o youtube", "open youtube"]],
    ["Volume, mudo, pausa, próxima", ["aumenta", "turn it down", "siguiente"]],
    ["Timer (e cancelar)", ["timer de 10 minutos", "set a 10 minute timer", "stop timer"]],
    ["Pesquisar e responder falando", ["pesquisa no google…", "search for…", "busca…"]],
    ["Responder pergunta", ["quem ganhou a copa de 2022", "what's the weather"]],
    ["Clima", ["temperatura em brasília", "weather in miami"]],
    ["Dizer a hora", ["que horas são", "what time is it"]],
]


# ---------------------------------------------------------------- Windows
if WIN:
    import ctypes
    from ctypes import wintypes
    u32 = ctypes.windll.user32


def _hwnd(janela):
    try:
        return int(janela.native.Handle.ToInt64())
    except Exception:
        return None


FORA = -32000            # o rosto fica fora da tela quando não está em uso (nunca escondido: o WebView2 para de desenhar)
_rosto_log = [False]


def _no_ui(janela, func):
    """Roda func(form) na thread da janela (o WinForms exige)."""
    try:
        from System import Action
        f = janela.native
        f.Invoke(Action(lambda: func(f)))
        return True
    except Exception as e:
        log("janela:", repr(e)[:150])
        return False


def mostrar_rosto():
    """Põe o rosto embaixo da tela, por cima de tudo, sem roubar o foco (não tira você do jogo)."""
    h = _hwnd(rosto) if WIN else None
    if not h:
        return
    r = wintypes.RECT(); u32.GetWindowRect(h, ctypes.byref(r))
    w, a = r.right - r.left, r.bottom - r.top
    area = wintypes.RECT(); u32.SystemParametersInfoW(0x30, 0, ctypes.byref(area), 0)   # área sem a barra de tarefas
    pos = C.ler().get("posicao", "meio")
    if pos == "direita":
        x = area.right - w - 24
    elif pos == "esquerda":
        x = area.left + 24
    else:
        x = area.left + (area.right - area.left - w) // 2
    y = area.bottom - a - 4
    ok = u32.SetWindowPos(h, -1, x, y, 0, 0, 0x0001 | 0x0010 | 0x0040)   # TOPMOST, sem mudar tamanho, sem ativar, mostrar
    if not _rosto_log[0]:
        _rosto_log[0] = True
        log(f"rosto: janela {w}x{a} em ({x},{y}), área {area.right}x{area.bottom}, visível={bool(u32.IsWindowVisible(h))}, ok={ok}")


def esconder_rosto():
    h = _hwnd(rosto) if WIN else None
    if h:
        u32.SetWindowPos(h, -1, FORA, FORA, 0, 0, 0x0001 | 0x0010)


def preparar_janelas():
    """Ícone do app nas janelas, rosto fora da barra de tarefas."""
    if not WIN:
        return
    ico = os.path.join(AQUI, "ui", "zaza.ico")
    try:
        from System.Drawing import Icon
        icone_net = Icon(ico)
        _no_ui(painel, lambda f: setattr(f, "Icon", icone_net))
        _no_ui(rosto, lambda f: setattr(f, "Icon", icone_net))
    except Exception as e:
        log("ícone da janela:", repr(e)[:150])
    h = _hwnd(rosto)
    if h:                                   # WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE, sem APPWINDOW: fora da barra e do Alt+Tab
        ex = u32.GetWindowLongW(h, -20)
        u32.SetWindowLongW(h, -20, (ex | 0x00000080 | 0x08000000) & ~0x00040000)
        u32.ShowWindow(h, 0); u32.ShowWindow(h, 4)     # a barra de tarefas só relê o estilo assim
        esconder_rosto()
        log("rosto: pronto (fora da tela até você chamar)")


# ---------------------------------------------------------------- ponte motor -> telas
class Tela:
    """O motor chama isto; um fio separado entrega pras janelas sem travar o motor."""
    def __init__(self):
        self.fila = queue.Queue()
        self.vol = None
        self.estado_atual = "esperando"
        self.quando = 0
        threading.Thread(target=self._entregar, daemon=True).start()

    def estado(self, e, texto=""):
        self.estado_atual = e
        self.quando = time.time()
        self.fila.put(("estado", e, texto))

    def volume(self, v):
        self.vol = v

    def historico(self, item):
        self.fila.put(("hist", item))

    def _js(self, janela, codigo):
        try:
            if janela is not None:
                janela.evaluate_js(codigo)
        except Exception as e:
            log("js:", repr(e)[:120])

    def _entregar(self):
        while True:
            try:
                msg = self.fila.get(timeout=0.04)
            except queue.Empty:
                msg = None
            if self.vol is not None:
                v, self.vol = self.vol, None
                self._js(rosto, f"setVol({v:.3f})")
            if not msg:
                continue
            if msg[0] == "estado":
                _, e, texto = msg
                self._js(rosto, f"setEstado({json.dumps(e)},{json.dumps(texto)})")
                if e == "esperando":
                    quando = self.quando
                    def depois():
                        time.sleep(0.45)
                        if self.estado_atual == "esperando" and self.quando == quando:
                            esconder_rosto()
                    threading.Thread(target=depois, daemon=True).start()
                else:
                    mostrar_rosto()
            elif msg[0] == "hist":
                self._js(painel, f"window.novoHistorico && novoHistorico({json.dumps(msg[1], ensure_ascii=False)})")


tela = Tela()


def status():
    return {"onde": motor.onde if motor else "carregando", "pausado": bool(motor and motor.pausado),
            "pronto": motor is not None, "versao": VERSAO}


def avisar_status():
    tela._js(painel, f"window.atualizarStatus && atualizarStatus({json.dumps(status())})")
    if icone:
        try:
            icone.update_menu()
        except Exception:
            pass


# ---------------------------------------------------------------- o que a janela chama
class Api:
    def dados(self):
        ch = C.ler_chaves()
        v = atualizar.versao_local()
        return {"cfg": C.ler(), "vozes_opcoes": C.VOZES_OPCOES, "microfones": C.microfones(),
                "rotinas": rotinas.ler(), "tipos": rotinas.TIPOS, "comandos_base": COMANDOS_BASE,
                "historico": list(HISTORICO), "status": status(),
                "chaves": {k: bool(ch.get(k)) for k in ("gemini", "tavily")},
                "versao": {"numero": VERSAO, "mensagem": v.get("mensagem", ""), "quando": v.get("quando", ""),
                           "checagem": ultima_checagem}}

    def salvar_chave(self, nome, valor):
        if nome in ("gemini", "tavily"):
            C.gravar_chaves({nome: valor})
        return True

    def procurar_atualizacao(self):
        return procurar_atualizacao()

    def testar_som(self):
        import sons
        cfg = C.ler()
        sons.LIGADO = cfg.get("sons_ligados", True)
        sons.VOLUME = cfg.get("volume_sons", 70) / 100
        sons.tocar("acordar")
        return True

    def salvar_config(self, cfg):
        antes = C.ler()
        C.gravar(cfg)
        if motor:
            motor.aplicar_config(cfg)
            if cfg.get("microfone") != antes.get("microfone"):
                motor.reabrir_mic = True
        if cfg.get("iniciar_com_windows") != antes.get("iniciar_com_windows"):
            try:
                C.iniciar_com_windows(cfg.get("iniciar_com_windows"))
            except Exception as e:
                log("iniciar com o Windows:", repr(e))
        tela._js(rosto, f"setLegenda({'true' if cfg.get('mostrar_legenda', True) else 'false'})")
        return True

    def salvar_rotinas(self, lista):
        rotinas.gravar(lista)
        return True

    def pausar(self, sim):
        if motor:
            motor.pausado = bool(sim)
            if sim:
                motor.cancelar()
        avisar_status()
        return True

    def testar(self, rotina):
        threading.Thread(target=rotinas.rodar, args=(rotina, "pt", log), daemon=True).start()
        return True

    def escolher_exe(self):
        import webview
        r = painel.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=False,
                                      file_types=("Programas (*.exe;*.lnk;*.bat)", "Todos (*.*)"))
        return r[0] if r else None

    def testar_rosto(self):
        def seq():
            import voz
            tela.estado("ouvindo", ""); time.sleep(1.6)
            tela.estado("pensando", "abre o youtube"); time.sleep(1.2)
            voz.falar("Oi, Zaza. Tô funcionando.", "pt")
            time.sleep(0.5); voz.esperar_fim(10)
            tela.estado("esperando")
        threading.Thread(target=seq, daemon=True).start()
        return True


# ---------------------------------------------------------------- bandeja e atalho
def criar_icone_img(tam=64):
    from PIL import Image, ImageDraw
    try:
        return Image.open(os.path.join(AQUI, "ui", "zaza.ico")).convert("RGBA").resize((tam, tam))
    except Exception:
        pass
    im = Image.new("RGBA", (tam, tam), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    s = tam / 64
    d.ellipse((2 * s, 2 * s, 62 * s, 62 * s), fill=(9, 20, 44, 255), outline=(95, 211, 255, 255), width=max(1, int(3 * s)))
    d.ellipse((19 * s, 22 * s, 27 * s, 32 * s), fill=(160, 230, 255, 255))
    d.ellipse((37 * s, 22 * s, 45 * s, 32 * s), fill=(160, 230, 255, 255))
    d.arc((20 * s, 30 * s, 44 * s, 48 * s), 20, 160, fill=(95, 211, 255, 255), width=max(1, int(3 * s)))
    return im


def bandeja():
    global icone
    try:
        import pystray
    except Exception as e:
        log("sem ícone na bandeja:", repr(e))
        return

    def abrir(_=None, __=None):
        abrir_painel()

    def pausar(_=None, __=None):
        Api().pausar(not (motor and motor.pausado))

    icone = pystray.Icon("zaza", criar_icone_img(), "Zaza Assistente", menu=pystray.Menu(
        pystray.MenuItem("Abrir o Zaza Assistente", abrir, default=True),
        pystray.MenuItem(lambda i: "Voltar a ouvir" if motor and motor.pausado else "Pausar escuta", pausar),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Sair", lambda i, it: sair()),
    ))
    icone.run_detached()


def abrir_painel():
    painel_visivel[0] = True
    try:
        painel.show()
        painel.restore()
    except Exception:
        pass


def atalho_calar():
    """Ctrl + Alt + Z em qualquer lugar: cala e para de gravar."""
    if not WIN:
        return
    MOD = 0x0001 | 0x0002 | 0x4000      # Alt + Ctrl + sem repetir
    if not u32.RegisterHotKey(None, 1, MOD, ord("Z")):
        log("atalho Ctrl+Alt+Z já está em uso por outro programa")
        return
    msg = wintypes.MSG()
    while u32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
        if msg.message == 0x0312 and motor:          # WM_HOTKEY
            motor.cancelar()


def sair():
    global saindo
    saindo = True
    log("tchau")
    try:
        if icone:
            icone.stop()
    except Exception:
        pass
    os._exit(0)


def so_uma_vez():
    """Não deixa abrir dois assistentes ao mesmo tempo."""
    if not WIN:
        return True
    k = ctypes.windll.kernel32
    k.CreateMutexW(None, False, "ZazaAssistenteUnico")
    return k.GetLastError() != 183


# ---------------------------------------------------------------- começo
def ligar_motor():
    global motor
    try:
        cfg = C.ler()
        rosto.events.loaded.wait(20)
        time.sleep(0.3)
        preparar_janelas()
        tela._js(rosto, f"setLegenda({'true' if cfg.get('mostrar_legenda', True) else 'false'})")
        from assistente import Assistente
        motor = Assistente(tela=tela)
        avisar_status()
        atualizar.deu_certo()
        threading.Thread(target=atalho_calar, daemon=True).start()
        threading.Thread(target=vigia_atualizacao, daemon=True).start()
        threading.Thread(target=lambda: __import__("programas").lista(), daemon=True).start()
        if "--atualizado" in sys.argv:
            v = atualizar.versao_local()
            log("atualizado:", v.get("mensagem", ""))
            tela.historico({"hora": time.strftime("%H:%M"), "ouviu": "Atualizado", "lingua": "app",
                            "fez": v.get("mensagem", ""), "resposta": ""})
            import voz
            voz.falar("Atualizei. Tô na versão nova.", "pt")
        motor.microfone()
    except Exception:
        log("❌ o motor caiu:\n" + traceback.format_exc())
        tela._js(painel, "document.getElementById('status-txt').textContent='Erro: veja o app.log'")
        abrir_painel()


# ---------------------------------------------------------------- atualização
ultima_checagem = {"quando": "", "resultado": ""}
painel_visivel = [False]


def ocioso():
    import voz
    return motor is not None and motor.estado == "esperando" and not motor.ocupado and not voz.falando()


def procurar_atualizacao():
    """Devolve texto do resultado. Com versão nova: baixa, e reinicia quando ele estiver parado."""
    try:
        r = atualizar.checar()
    except Exception as e:
        ultima_checagem.update(quando=time.strftime("%H:%M"), resultado="sem internet ou GitHub fora do ar")
        log("atualização: " + repr(e)[:150])
        return ultima_checagem["resultado"]
    if not r:
        ultima_checagem.update(quando=time.strftime("%H:%M"), resultado="já está na versão mais nova")
        return ultima_checagem["resultado"]
    sha, msg = r
    log("atualização: versão nova:", msg)
    atualizar.aplicar(sha, msg, log)
    ultima_checagem.update(quando=time.strftime("%H:%M"), resultado="baixada: " + msg)

    def reiniciar_quando_parado():
        while not ocioso():
            time.sleep(2)
        time.sleep(1)
        atualizar.reiniciar(escondido=not painel_visivel[0])
    threading.Thread(target=reiniciar_quando_parado, daemon=True).start()
    return "versão nova baixada, reiniciando"


def vigia_atualizacao():
    time.sleep(60)
    while True:
        if C.ler().get("atualizar_sozinho", True):
            procurar_atualizacao()
        time.sleep(6 * 3600)


def main():
    global painel, rosto
    if not so_uma_vez():
        log("já está aberto")
        return
    if WIN:
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Zaza.Assistente")
        except Exception:
            pass
    import webview
    log(f"Zaza Assistente v{VERSAO} abrindo (pywebview {webview.__version__ if hasattr(webview, '__version__') else '?'})")
    painel = webview.create_window("Zaza Assistente", os.path.join(AQUI, "ui", "painel.html"), js_api=Api(),
                                   width=1080, height=720, min_size=(720, 520), hidden="--escondido" in sys.argv,
                                   
                                   background_color="#0d1220")
    rosto = webview.create_window("Zaza rosto", os.path.join(AQUI, "ui", "rosto.html"),
                                  width=280, height=320, frameless=True, on_top=True, transparent=True,
                                  focus=False, easy_drag=False, resizable=False, background_color="#000000")

    def fechando():
        if saindo:
            return True
        painel_visivel[0] = False
        threading.Thread(target=painel.hide, daemon=True).start()
        return False                                   # fechar = esconder; sair é pelo ícone
    painel.events.closing += fechando

    painel_visivel[0] = "--escondido" not in sys.argv

    def comecar():
        bandeja()
        ligar_motor()

    webview.start(comecar, gui="edgechromium", private_mode=False,
                  storage_path=os.path.join(AQUI, "dados-janela"))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        log("❌ não abriu:\n" + traceback.format_exc())
        raise
