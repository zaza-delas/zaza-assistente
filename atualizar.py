# Atualização automática pelo GitHub (zaza-delas/zaza-assistente, branch main).
# Não precisa de git: baixa o zip do GitHub, troca os arquivos e reinicia quando ele estiver parado.
# O que é seu (ajustes, rotinas, chaves, histórico) nunca é tocado.
import os, sys, json, shutil, zipfile, io, time, subprocess, urllib.request, hashlib

AQUI = os.path.dirname(os.path.abspath(__file__))
REPO = "zaza-delas/zaza-assistente"
RAMO = "main"
ARQ_VERSAO = os.path.join(AQUI, "versao.json")
ANTERIOR = os.path.join(AQUI, ".anterior")
TESTANDO = os.path.join(AQUI, ".testando")
# nunca sobrescrever nem apagar
SEUS = {"config.json", "rotinas.json", "chaves.json", "programas.json", "versao.json", "app.log", "historico.jsonl",
        ".testando", ".anterior", "venv", "cache_voz", "dados-janela", "__pycache__"}


def versao_local():
    try:
        with open(ARQ_VERSAO, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _get(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": "zaza-assistente", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


ultimo_erro = ""


def _sha_sem_api():
    """Plano B (a API do GitHub tem limite por hora): lê o ramo direto do git do GitHub."""
    t = _get(f"https://github.com/{REPO}.git/info/refs?service=git-upload-pack").decode("latin-1")
    import re
    m = re.search(r"([0-9a-f]{40}) refs/heads/" + RAMO, t)
    if not m:
        raise RuntimeError("não achei o ramo no GitHub")
    sha = m.group(1)
    msg = "versão nova"
    try:
        feed = _get(f"https://github.com/{REPO}/commits/{RAMO}.atom").decode("utf-8", "replace")
        titulos = re.findall(r"<title>\s*([^<]+?)\s*</title>", feed)
        if len(titulos) > 1:
            import html
            msg = html.unescape(titulos[1])
    except Exception:
        pass
    return sha, msg


def checar():
    """Devolve (sha, mensagem) se tiver versão nova, senão None."""
    global ultimo_erro
    try:
        d = json.loads(_get(f"https://api.github.com/repos/{REPO}/commits/{RAMO}"))
        sha, msg = d["sha"], d["commit"]["message"].splitlines()[0]
    except Exception as e:
        ultimo_erro = repr(e)[:150]
        sha, msg = _sha_sem_api()
    v = versao_local()
    if sha in (v.get("sha"), v.get("pulada")):
        return None
    return sha, msg


def _hash(p):
    try:
        with open(p, "rb") as f:
            return hashlib.sha1(f.read()).hexdigest()
    except Exception:
        return None


def aplicar(sha, mensagem, log=print):
    """Baixa e troca os arquivos. Guarda os antigos em .anterior/ pra voltar se a nova não abrir."""
    dados = _get(f"https://codeload.github.com/{REPO}/zip/{sha}", timeout=120)
    z = zipfile.ZipFile(io.BytesIO(dados))
    raiz = z.namelist()[0].split("/")[0] + "/"
    req_antes = _hash(os.path.join(AQUI, "requirements.txt"))
    if os.path.exists(ANTERIOR):
        shutil.rmtree(ANTERIOR, ignore_errors=True)
    os.makedirs(ANTERIOR)
    for nome in os.listdir(AQUI):
        if nome in SEUS or nome.startswith("."):
            continue
        orig = os.path.join(AQUI, nome)
        (shutil.copytree if os.path.isdir(orig) else shutil.copy2)(orig, os.path.join(ANTERIOR, nome))
    trocados = 0
    for info in z.infolist():
        rel = info.filename[len(raiz):]
        if not rel or info.is_dir():
            continue
        if rel.split("/")[0] in SEUS:
            continue
        destino = os.path.join(AQUI, *rel.split("/"))
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        with z.open(info) as src, open(destino + ".novo", "wb") as dst:
            shutil.copyfileobj(src, dst)
        os.replace(destino + ".novo", destino)
        trocados += 1
    if _hash(os.path.join(AQUI, "requirements.txt")) != req_antes:
        log("atualização: instalando peças novas")
        py = os.path.join(AQUI, "venv", "Scripts", "python.exe")
        subprocess.run([py, "-m", "pip", "install", "-r", os.path.join(AQUI, "requirements.txt")],
                       capture_output=True, timeout=1800, creationflags=0x08000000 if os.name == "nt" else 0)
    with open(ARQ_VERSAO, "w", encoding="utf-8") as f:
        json.dump({"sha": sha, "mensagem": mensagem, "quando": time.strftime("%d/%m/%Y %H:%M")}, f, ensure_ascii=False)
    with open(TESTANDO, "w") as f:
        f.write("0")
    log(f"atualização: {trocados} arquivos trocados ({mensagem})")


def voltar_se_quebrou(log=print):
    """Chamado no começo: se a versão nova não chegou a ficar pronta 2 vezes, volta a anterior."""
    if not os.path.exists(TESTANDO):
        return False
    try:
        n = int(open(TESTANDO).read().strip() or 0)
    except Exception:
        n = 0
    if n < 2 or not os.path.isdir(ANTERIOR):
        with open(TESTANDO, "w") as f:
            f.write(str(n + 1))
        return False
    for nome in os.listdir(ANTERIOR):
        orig = os.path.join(ANTERIOR, nome)
        destino = os.path.join(AQUI, nome)
        if os.path.isdir(orig):
            shutil.rmtree(destino, ignore_errors=True)
            shutil.copytree(orig, destino)
        else:
            shutil.copy2(orig, destino)
    os.remove(TESTANDO)
    v = versao_local(); v["pulada"] = v.get("sha"); v["sha"] = "voltou"
    with open(ARQ_VERSAO, "w", encoding="utf-8") as f:
        json.dump(v, f)
    log("atualização: a versão nova não abriu, voltei pra anterior")
    return True


def deu_certo():
    """A versão nova abriu e ficou pronta: não precisa mais da trava."""
    if os.path.exists(TESTANDO):
        os.remove(TESTANDO)


def reiniciar(escondido=True):
    pyw = os.path.join(AQUI, "venv", "Scripts", "pythonw.exe")
    if not os.path.exists(pyw):
        pyw = sys.executable
    args = f'"{pyw}" "{os.path.join(AQUI, "ui.py")}"' + (" --escondido" if escondido else "") + " --atualizado"
    # espera este fechar (a trava de uma janela só) e abre de novo
    subprocess.Popen(f'cmd /c ping -n 4 127.0.0.1 >nul & start "" {args}', cwd=AQUI,
                     creationflags=0x08000000 | 0x00000008)
    os._exit(0)
