# Pesquisa falada: busca na web e o Gemini resume em 1 ou 2 frases.
# Clima vai direto pelo Open-Meteo (grátis, sem chave). Sem Gemini, fala o trecho do 1º resultado.
import json, re, os, html, urllib.parse, urllib.request, time

AQUI = os.path.dirname(os.path.abspath(__file__))
MODELOS = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3-flash-preview"]
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
_parados = {}           # modelo -> até quando não tentar (limite estourado)


def chaves():
    try:
        with open(os.path.join(AQUI, "chaves.json"), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def chave_gemini():
    return (chaves().get("gemini") or "").strip()


def _get(url, timeout=6, dados=None, json_=None):
    cab = {"User-Agent": UA, "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8,es;q=0.7"}
    corpo = None
    if json_ is not None:
        corpo = json.dumps(json_).encode(); cab["Content-Type"] = "application/json"
    elif dados is not None:
        corpo = urllib.parse.urlencode(dados).encode()
    req = urllib.request.Request(url, data=corpo, headers=cab)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


# ---------------- clima ----------------
CLIMA = r"\b(temperatura|clima|tempo|previsao|chover|chuva|calor|frio|weather|temperature|forecast|rain|temperatura|lluvia|pronostico)\b"
CODIGOS = {0: ("céu limpo", "clear skies", "cielo despejado"), 1: ("quase limpo", "mostly clear", "casi despejado"),
           2: ("parcialmente nublado", "partly cloudy", "parcialmente nublado"), 3: ("nublado", "cloudy", "nublado"),
           45: ("neblina", "fog", "niebla"), 51: ("garoa", "drizzle", "llovizna"), 61: ("chuva fraca", "light rain", "lluvia ligera"),
           63: ("chuva", "rain", "lluvia"), 65: ("chuva forte", "heavy rain", "lluvia fuerte"), 80: ("pancadas de chuva", "showers", "chubascos"),
           95: ("tempestade", "thunderstorm", "tormenta")}


def eh_clima(frase):
    return re.search(CLIMA, frase) is not None


def clima(frase, lingua, cidade_padrao="Brasília"):
    m = re.search(r"\b(?:em|no|na|de|in|en|para|pra)\s+([a-z ]{3,40})$", frase)
    cidade = m.group(1).strip() if m else cidade_padrao
    cidade = re.sub(r"\b(hoje|agora|amanha|today|now|tomorrow|hoy|ahora|manana)\b", "", cidade).strip() or cidade_padrao
    g = json.loads(_get("https://geocoding-api.open-meteo.com/v1/search?count=1&language=%s&name=%s"
                        % (lingua if lingua in ("pt", "en", "es") else "pt", urllib.parse.quote(cidade))))
    if not g.get("results"):
        return None
    lugar = g["results"][0]
    q = ("https://api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s&current=temperature_2m,weather_code"
         "&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max&timezone=auto&forecast_days=1"
         % (lugar["latitude"], lugar["longitude"]))
    w = json.loads(_get(q))
    t = round(w["current"]["temperature_2m"]); cod = w["current"]["weather_code"]
    desc = CODIGOS.get(cod) or CODIGOS.get(min(CODIGOS, key=lambda k: abs(k - cod)))
    mx, mn = round(w["daily"]["temperature_2m_max"][0]), round(w["daily"]["temperature_2m_min"][0])
    chuva = w["daily"]["precipitation_probability_max"][0]
    nome = lugar["name"]
    i = {"pt": 0, "en": 1, "es": 2}.get(lingua, 0)
    return [f"Em {nome} tá fazendo {t} graus, {desc[0]}. Máxima de {mx}, mínima de {mn}, chance de chuva de {chuva}%.",
            f"It's {t} degrees in {nome}, {desc[1]}. High of {mx}, low of {mn}, {chuva}% chance of rain.",
            f"En {nome} hace {t} grados, {desc[2]}. Máxima de {mx}, mínima de {mn}, {chuva}% de probabilidad de lluvia."][i]


# ---------------- busca + resumo ----------------
def _tavily(consulta, chave, n=6):
    r = json.loads(_get("https://api.tavily.com/search", timeout=10,
                        json_={"api_key": chave, "query": consulta, "max_results": n, "include_answer": False}))
    res = [{"url": x.get("url", ""), "titulo": x.get("title", ""), "trecho": (x.get("content") or "")[:400]}
           for x in r.get("results", [])]
    if r.get("answer"):
        res.insert(0, {"url": "", "titulo": "Resposta do Tavily", "trecho": r["answer"]})
    return res


def _ddg(consulta, n=6):
    t = _get("https://html.duckduckgo.com/html/", timeout=5, dados={"q": consulta, "kl": "br-pt"})
    res = []
    for bloco in re.findall(r'<div class="result results_links.*?</div>\s*</div>', t, re.S)[:n]:
        tit = re.search(r'class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', bloco, re.S)
        sn = re.search(r'class="result__snippet"[^>]*>(.*?)</a>', bloco, re.S)
        if not tit:
            continue
        url = html.unescape(tit.group(1))
        u = urllib.parse.parse_qs(urllib.parse.urlparse(url).query).get("uddg")
        res.append({"url": u[0] if u else url, "titulo": html.unescape(re.sub("<.*?>", "", tit.group(2))).strip(),
                    "trecho": html.unescape(re.sub("<.*?>", "", sn.group(1))).strip() if sn else ""})
    return res


def buscar(consulta, n=6, log=print):
    """Tavily (se tiver chave) > DuckDuckGo. Lista vazia se nenhum der."""
    tav = (chaves().get("tavily") or "").strip()
    if tav:
        try:
            r = _tavily(consulta, tav, n)
            if r:
                return r, "tavily"
        except Exception as e:
            log("tavily: " + repr(e)[:120])
    try:
        r = _ddg(consulta, n)
        if r:
            return r, "duckduckgo"
        log("duckduckgo: sem resultado (pode ter pedido captcha)")
    except Exception as e:
        log("duckduckgo: " + repr(e)[:120])
    return [], ""


def texto_pagina(url, limite=2500):
    try:
        t = _get(url, timeout=3)
    except Exception:
        return ""
    t = re.sub(r"(?is)<(script|style|nav|header|footer|noscript).*?</\1>", " ", t)
    t = html.unescape(re.sub(r"<[^>]+>", " ", t))
    return re.sub(r"\s+", " ", t)[:limite]


def _um_modelo(m, prompt, chave):
    try:
        r = json.loads(_get(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent?key={chave}",
                            timeout=7, json_={"contents": [{"parts": [{"text": prompt}]}]}))
        txt = "".join(p.get("text", "") for p in r["candidates"][0]["content"]["parts"]).strip()
        return txt or None
    except urllib.error.HTTPError as e:
        _parados[m] = time.time() + (3600 if e.code == 429 else 300)   # limite: 1 h de lado; fora do ar: 5 min
    except Exception:
        _parados[m] = time.time() + 120                                  # lento demais: 2 min de lado
    return None


def gemini(prompt, chave):
    """Pergunta pra 2 modelos ao mesmo tempo e fica com o primeiro que responder."""
    from concurrent.futures import ThreadPoolExecutor, as_completed
    livres = [m for m in MODELOS if _parados.get(m, 0) <= time.time()] or MODELOS[:]
    for grupo in (livres[:2], livres[2:]):
        if not grupo:
            continue
        ex = ThreadPoolExecutor(len(grupo))
        futs = [ex.submit(_um_modelo, m, prompt, chave) for m in grupo]
        for f in as_completed(futs):
            if f.result():
                ex.shutdown(wait=False)
                return f.result()
        ex.shutdown(wait=False)
    return None


LINGUA_NOME = {"pt": "português do Brasil", "en": "English (casual American)", "es": "español latino (colombiano)"}


def responder(consulta, lingua, log=print):
    """Devolve o texto pra falar, ou None."""
    t0 = time.time()
    try:
        if eh_clima(consulta):
            r = clima(consulta, lingua)
            if r:
                log(f"pesquisa: clima ({time.time()-t0:.1f}s)")
                return r
    except Exception as e:
        log("clima: " + repr(e)[:120])
    res, fonte = buscar(consulta, log=log)
    if not res:
        log(f"pesquisa: a busca falhou ({time.time()-t0:.1f}s)")
        return None                              # nunca chuta pela memória: quem chama abre no navegador
    chave = chave_gemini()
    if chave:
        fontes = "\n".join(f"- {r['titulo']}: {r['trecho']}" for r in res[:6])
        pagina = ""
        if fonte != "tavily":                    # o Tavily já traz o conteúdo; no DuckDuckGo lê a 1ª página
            url1 = next((r["url"] for r in res if r["url"]), "")
            pagina = texto_pagina(url1) if url1 else ""
        prompt = (f"Hoje é {time.strftime('%d/%m/%Y')}. Pergunta falada do usuário: {consulta}\n\n"
                  f"Resultados de uma busca na internet feita AGORA:\n{fontes}\n\n"
                  + (f"Trecho da primeira página:\n{pagina}\n\n" if pagina else "") +
                  f"Responda em {LINGUA_NOME.get(lingua, 'português')}, em no máximo 2 frases curtas, como um amigo falaria, "
                  "pra ser lida em voz alta: sem markdown, sem listas, sem links, sem emoji. "
                  "Use SÓ os resultados acima: eles são mais novos que o seu conhecimento e valem mais que ele. "
                  "Se os resultados se contradizem, fique com o mais recente. Se eles não respondem a pergunta, "
                  "diga que não achou isso na busca. Não diga pra conferir a versão atualizada.")
        r = gemini(prompt, chave)
        if r:
            log(f"pesquisa: gemini + {fonte} ({time.time()-t0:.1f}s)")
            return re.sub(r"[*_#`]", "", r)
    if res[0]["trecho"]:
        log("pesquisa: sem gemini, lendo o trecho")
        return res[0]["trecho"].split(". ")[0][:220]
    return None
