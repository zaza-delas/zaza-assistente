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

if sys.platform == "win32":                      # pixels de verdade (o rosto e a posição batem com a tela)
    try:
        import ctypes as _c
        _c.windll.user32.SetProcessDPIAware()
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

VERSAO = "0.3.8"
WIN = sys.platform == "win32"
painel = None          # janela principal
rosto = None           # o rosto (rosto_nativo.Rosto)
motor = None           # o Assistente (carrega depois que as janelas abrem)
icone = None           # ícone da bandeja
saindo = False

COMANDOS_BASE = [
    ["Abrir ou fechar qualquer programa do PC", ["abre o obs", "close steam", "abre el premiere"]],
    ["Abrir o CS", ["abre o cs", "open counter", "abre el cs"]],
    ["Abrir site no navegador que você falar", ["abre o instagram no chrome", "open youtube in brave", "abre o github"]],
    ["Desligar ou reiniciar o PC (e cancelar)", ["desliga o pc", "desliga o pc daqui 1 hora", "reinicia o pc", "cancela"]],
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


def preparar_janelas():
    """Ícone do app na janela e na barra de tarefas (no lugar do Python)."""
    if not WIN:
        return
    try:
        from System.Drawing import Icon
        icone_net = Icon(os.path.join(AQUI, "ui", "zaza.ico"))
        _no_ui(painel, lambda f: setattr(f, "Icon", icone_net))
    except Exception as e:
        log("ícone da janela:", repr(e)[:150])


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

    def js(self, codigo):
        """Roda JS na janela de ajustes sem travar quem chamou."""
        self.fila.put(("js", codigo))

    def _js(self, janela, codigo):
        try:
            if janela is not None:
                janela.evaluate_js(codigo)
        except Exception as e:
            log("js:", repr(e)[:120])

    def _entregar(self):
        while True:
            try:
                self._entregar_um()
            except Exception as e:                   # um erro aqui nunca pode parar o rosto de vez
                log("tela:", repr(e)[:150])

    def _entregar_um(self):
        if True:
            try:
                msg = self.fila.get(timeout=0.04)
            except queue.Empty:
                msg = None
            if self.vol is not None:
                v, self.vol = self.vol, None
                if rosto:
                    rosto.volume(v)
            if not msg:
                return
            if msg[0] == "estado":
                _, e, texto = msg
                if rosto:
                    rosto.estado(e, texto)
            elif msg[0] == "js":
                self._js(painel, msg[1])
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
def mascarar(chave):
    """'tvly-abc...xyz' -> 'tvly-…xyz' (mostra que tem chave salva sem expor ela)."""
    chave = (chave or "").strip()
    if not chave:
        return ""
    if len(chave) <= 10:
        return "…" + chave[-2:]
    return chave[:5] + "…" + chave[-3:]


def rosto_salvo(x, y, tam):
    """Arrastou o rosto e clicou em Salvar: guarda nos ajustes e avisa a janela."""
    cfg = C.ler()
    cfg.update(posicao="livre", rosto_x=x, rosto_y=y, rosto_tamanho=tam)
    C.gravar(cfg)
    novo = json.dumps({"posicao": "livre", "rosto_x": x, "rosto_y": y, "rosto_tamanho": tam})
    tela.js(f"window.rostoSalvo && rostoSalvo({novo})")


def rosto_mudou(editando, tam):
    tela.js(f"window.rostoEdicao && rostoEdicao({'true' if editando else 'false'}, {round(tam * 100)})")


def lingua_atual():
    return C.lingua(motor.cfg if motor else C.ler())


def trocar_lingua(lg):
    """Troca o idioma (bandeja ou Ajustes) e avisa a janela."""
    if lg not in C.LINGUAS:
        return
    cfg = C.ler()
    cfg["lingua"] = lg
    C.gravar(cfg)
    if motor:
        motor.aplicar_config(cfg)
    log("🌐 idioma:", C.NOMES_LINGUA[lg])
    try:
        tela._js(painel, f"if(typeof D!=='undefined'&&D&&D.cfg){{D.cfg.lingua='{lg}';desenharAjustes()}}")
    except Exception:
        pass
    if icone:
        try:
            icone.update_menu()
        except Exception:
            pass


class Api:
    def dados(self):
        ch = C.ler_chaves()
        v = atualizar.versao_local()
        return {"cfg": C.ler(), "vozes_opcoes": C.VOZES_OPCOES, "microfones": C.microfones(),
                "rotinas": rotinas.ler(), "tipos": rotinas.TIPOS, "comandos_base": COMANDOS_BASE,
                "historico": list(HISTORICO), "status": status(),
                "chaves": {k: mascarar(ch.get(k)) for k in ("gemini", "tavily")},
                "versao": {"numero": VERSAO, "mensagem": v.get("mensagem", ""), "quando": v.get("quando", ""),
                           "checagem": ultima_checagem}}

    def salvar_chave(self, nome, valor):
        if nome in ("gemini", "tavily"):
            C.gravar_chaves({nome: valor})
            return mascarar(C.ler_chaves().get(nome))
        return ""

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
        if cfg.get("atalho_calar") != antes.get("atalho_calar"):
            trocar_atalho()
        if cfg.get("iniciar_com_windows") != antes.get("iniciar_com_windows"):
            try:
                C.iniciar_com_windows(cfg.get("iniciar_com_windows"))
            except Exception as e:
                log("iniciar com o Windows:", repr(e))
        if rosto:
            rosto.legenda(cfg.get("mostrar_legenda", True))
            rosto.recarregar()
        if icone and cfg.get("lingua") != antes.get("lingua"):
            try:
                icone.update_menu()                 # marca o idioma novo na bandeja
            except Exception:
                pass
        return True

    def editar_rosto(self):
        if rosto:
            rosto.editar()
        return True

    def fim_edicao_rosto(self, salvar):
        if rosto:
            rosto.fim_edicao(salvar)
        return True

    def tamanho_rosto(self, fator):
        if rosto:
            rosto.mudar_tamanho(fator)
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
        threading.Thread(target=rotinas.rodar, args=(rotina, lingua_atual(), log), daemon=True).start()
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
            lg = lingua_atual()
            voz.falar({"pt": "Oi, Zaza. Tô funcionando.", "en": "Yo Zaza, I'm up and running.",
                       "es": "Hola, Zaza. Estoy funcionando."}[lg], lg)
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
        pystray.MenuItem("Idioma", pystray.Menu(*[
            pystray.MenuItem(C.NOMES_LINGUA[lg], (lambda lg: lambda i, it: trocar_lingua(lg))(lg),
                             checked=(lambda lg: lambda it: lingua_atual() == lg)(lg), radio=True)
            for lg in C.LINGUAS])),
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


_atalho_thread = [0]
_atalho_ativo = [""]


def _atalho_codigo(txt):
    """'Ctrl+Alt+Z' -> (mods, vk). None se não der pra entender."""
    mods, vk = 0x4000, None                       # 0x4000 = não repetir segurando
    for p in [x.strip().lower() for x in (txt or "").split("+") if x.strip()]:
        if p in ("ctrl", "control"):
            mods |= 0x0002
        elif p == "alt":
            mods |= 0x0001
        elif p == "shift":
            mods |= 0x0004
        elif p in ("win", "windows"):
            mods |= 0x0008
        elif len(p) == 1 and p.isalnum():
            vk = ord(p.upper())
        elif p.startswith("f") and p[1:].isdigit() and 1 <= int(p[1:]) <= 24:
            vk = 0x6F + int(p[1:])
        elif p in ("space", "espaço", "espaco"):
            vk = 0x20
        elif p == "pause":
            vk = 0x13
    return (mods, vk) if vk else None


def _registrar_atalho():
    txt = C.ler().get("atalho_calar", "Ctrl+Alt+Z")
    u32.UnregisterHotKey(None, 1)
    cod = _atalho_codigo(txt)
    if not cod:
        log("atalho inválido:", txt)
        return
    if u32.RegisterHotKey(None, 1, cod[0], cod[1]):
        _atalho_ativo[0] = txt
        log("atalho pra calar:", txt)
    else:
        _atalho_ativo[0] = ""
        log(f"atalho {txt} já está em uso por outro programa")


def atalho_calar():
    """Atalho (padrão Ctrl + Alt + Z) em qualquer lugar: cala e para de gravar."""
    if not WIN:
        return
    _atalho_thread[0] = ctypes.windll.kernel32.GetCurrentThreadId()
    _registrar_atalho()
    msg = wintypes.MSG()
    while u32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
        if msg.message == 0x0312 and motor:          # WM_HOTKEY
            motor.cancelar()
        elif msg.message == 0x8001:                  # pedido pra trocar o atalho
            _registrar_atalho()


def trocar_atalho():
    if WIN and _atalho_thread[0]:
        u32.PostThreadMessageW(_atalho_thread[0], 0x8001, 0, 0)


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
        painel.events.loaded.wait(20)
        preparar_janelas()
        rosto.pronto.wait(10)
        rosto.legenda(cfg.get("mostrar_legenda", True))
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
            lg = lingua_atual()
            voz.falar({"pt": "Atualizei. Tô na versão nova.", "en": "Updated. I'm on the new version.",
                       "es": "Listo, me actualicé."}[lg], lg)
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
        ultima_checagem.update(quando=time.strftime("%H:%M"),
                               resultado="não consegui falar com o GitHub (" + type(e).__name__ + ")")
        log("atualização: " + repr(e)[:150] + " | api: " + atualizar.ultimo_erro)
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


def limpar_cache_janela():
    """Se a tela (ui/) mudou desde a última abertura, apaga o cache do WebView2.
    Sem isso, depois de atualizar, a janela podia continuar mostrando a tela velha."""
    import hashlib, shutil
    dados = os.path.join(AQUI, "dados-janela")
    h = hashlib.sha1()
    for nome in sorted(os.listdir(os.path.join(AQUI, "ui"))):
        arq = os.path.join(AQUI, "ui", nome)
        if os.path.isfile(arq):
            h.update(nome.encode()); h.update(open(arq, "rb").read())
    marca = os.path.join(dados, "tela.sha1")
    try:
        if open(marca).read().strip() == h.hexdigest():
            return
    except Exception:
        pass
    apagadas = 0
    if os.path.isdir(dados):
        for raiz, pastas, _ in os.walk(dados):
            for p in list(pastas):
                if p in ("Cache", "Code Cache", "GPUCache", "Service Worker"):
                    shutil.rmtree(os.path.join(raiz, p), ignore_errors=True)
                    pastas.remove(p)
                    apagadas += 1
    os.makedirs(dados, exist_ok=True)
    with open(marca, "w") as f:
        f.write(h.hexdigest())
    log(f"tela nova: limpei o cache da janela ({apagadas} pastas)")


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
    try:
        limpar_cache_janela()
    except Exception as e:
        log("cache da janela:", repr(e))
    import webview
    log(f"Zaza Assistente v{VERSAO} abrindo (pywebview {webview.__version__ if hasattr(webview, '__version__') else '?'})")
    painel = webview.create_window("Zaza Assistente", os.path.join(AQUI, "ui", "painel.html"), js_api=Api(),
                                   width=1080, height=720, min_size=(720, 520), hidden="--escondido" in sys.argv,
                                   background_color="#0d1220")
    from rosto_nativo import Rosto
    rosto = Rosto(cfg_fn=C.ler, log=log, ao_salvar=rosto_salvo, ao_mudar=rosto_mudou)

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
