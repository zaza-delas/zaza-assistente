# "Abre o OBS", "fecha o Steam": acha qualquer programa pelos atalhos do menu Iniciar.
import os, sys, json, glob, difflib, subprocess, threading, time
import acoes
from acoes import limpar

AQUI = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(AQUI, "programas.json")
_lista = None              # [{"nome", "chave", "atalho", "exe"}]
_trava = threading.Lock()

ARTIGOS = {"o", "a", "os", "as", "the", "el", "la", "los", "las", "um", "uma", "my", "meu", "minha",
           "mi", "pra", "para", "mim", "me", "por", "favor", "please", "pls", "ai", "aí", "app", "aplicativo",
           "programa", "jogo", "game"}
LIXO = ("uninstall", "desinstalar", "readme", "leia-me", "help", "ajuda", "website", "manual", "license",
        "licença", "documentation", "release notes", "changelog", "support", "suporte")


def pastas_menu():
    return [os.path.join(os.environ.get("ProgramData", r"C:\ProgramData"), "Microsoft", "Windows", "Start Menu", "Programs"),
            os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs"),
            os.path.join(os.path.expanduser("~"), "Desktop")]


def _alvos_lnk(atalhos):
    """Lê pra onde cada .lnk aponta (pra saber o .exe na hora de fechar). Uma chamada só de PowerShell."""
    if sys.platform != "win32" or not atalhos:
        return {}
    lista = os.path.join(AQUI, "_lnk.txt")
    with open(lista, "w", encoding="utf-8") as f:
        f.write("\n".join(atalhos))
    ps = ("$s=New-Object -ComObject WScript.Shell; Get-Content -Encoding UTF8 '" + lista + "' | ForEach-Object { "
          "try { $_ + '|' + $s.CreateShortcut($_).TargetPath } catch { $_ + '|' } }")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, timeout=60,
                           creationflags=0x08000000)
        saida = r.stdout.decode("utf-8", "replace")
    except Exception:
        saida = ""
    finally:
        try:
            os.remove(lista)
        except Exception:
            pass
    alvos = {}
    for linha in saida.splitlines():
        if "|" in linha:
            a, b = linha.rsplit("|", 1)
            alvos[a.strip()] = b.strip()
    return alvos


def atualizar_lista():
    atalhos = []
    for p in pastas_menu():
        atalhos += glob.glob(os.path.join(p, "**", "*.lnk"), recursive=True)
        atalhos += glob.glob(os.path.join(p, "**", "*.url"), recursive=True)
    alvos = _alvos_lnk([a for a in atalhos if a.endswith(".lnk")])
    vistos, lista = set(), []
    for a in atalhos:
        nome = os.path.splitext(os.path.basename(a))[0]
        if any(x in nome.lower() for x in LIXO):
            continue
        chave = limpar(nome)
        if not chave or chave in vistos:
            continue
        vistos.add(chave)
        exe = alvos.get(a, "")
        lista.append({"nome": nome, "chave": chave, "atalho": a,
                      "exe": os.path.basename(exe) if exe.lower().endswith(".exe") else ""})
    with _trava:
        global _lista
        _lista = lista
    try:
        with open(CACHE, "w", encoding="utf-8") as f:
            json.dump({"quando": time.time(), "lista": lista}, f, ensure_ascii=False)
    except Exception:
        pass
    return lista


def lista():
    global _lista
    if _lista is None:
        try:
            with open(CACHE, encoding="utf-8") as f:
                d = json.load(f)
            _lista = d["lista"]
            if time.time() - d.get("quando", 0) > 6 * 3600:
                threading.Thread(target=atualizar_lista, daemon=True).start()
        except Exception:
            atualizar_lista()
    return _lista or []


def _pedido(txt):
    pal = [p for p in limpar(txt).split() if p not in ARTIGOS]
    return " ".join(pal)


def nota(pedido, chave):
    if pedido == chave:
        return 1.0
    pp, pc = pedido.split(), chave.split()
    if all(p in pc for p in pp):
        return 0.92 - 0.02 * (len(pc) - len(pp))          # "premiere" acha "adobe premiere pro 2025"
    sigla = "".join(p[0] for p in pc if p)
    if len(pedido) >= 2 and pedido.replace(" ", "") == sigla:
        return 0.85                                         # "vs code" ~ "visual studio code"? "vsc"
    return difflib.SequenceMatcher(None, pedido, chave).ratio()


def achar(txt, minimo=0.74):
    pedido = _pedido(txt)
    if not pedido:
        return None
    melhor, n = None, 0
    for p in lista():
        s = nota(pedido, p["chave"])
        if s > n:
            melhor, n = p, s
    return melhor if n >= minimo else None


def abrir(txt):
    p = achar(txt)
    if not p:
        return None
    acoes._log(f"abrir {p['nome']}")
    if not acoes.TESTE:
        os.startfile(p["atalho"])
    return p["nome"]


def fechar(txt):
    """Fecha pelo .exe do atalho; se não souber, procura nos programas abertos."""
    pedido = _pedido(txt)
    p = achar(txt)
    exe = p["exe"] if p and p.get("exe") else None
    if not exe and sys.platform == "win32":
        try:
            r = subprocess.run(["tasklist", "/fo", "csv", "/nh"], capture_output=True, timeout=10,
                               creationflags=0x08000000)
            nomes = {l.split('","')[0].strip('"') for l in r.stdout.decode("utf-8", "replace").splitlines() if l}
            melhor, n = None, 0
            for nm in nomes:
                s = nota(pedido.replace(" ", ""), limpar(os.path.splitext(nm)[0]).replace(" ", ""))
                if s > n:
                    melhor, n = nm, s
            if n >= 0.74:
                exe = melhor
        except Exception:
            pass
    if not exe:
        return None
    acoes.fechar(exe)
    return p["nome"] if p else os.path.splitext(exe)[0]
