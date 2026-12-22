# Rosto holográfico desenhado direto no Windows (janela em camadas com transparência de verdade,
# igual a um PNG). Os cliques passam através dele e ele só aparece quando você chama.
# O desenho é feito com PIL a partir da malha de rosto (ui/rosto_malha.json).
import os, sys, json, math, time, random, threading, queue
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

AQUI = os.path.dirname(os.path.abspath(__file__))
WIN = sys.platform == "win32"


# ======================================================================= desenho
class Desenho:
    """Gera cada quadro (RGBA) do rosto a partir do estado."""

    def __init__(self, escala=1.0):
        m = json.load(open(os.path.join(AQUI, "ui", "rosto_malha.json"), encoding="utf-8"))
        self.V0 = np.array(m["v"], dtype=np.float32)
        self.E = np.array(m["e"], dtype=np.int32)
        self.s = escala
        self.W, self.H = int(360 * escala), int(340 * escala)
        self.F = int(250 * escala)                       # quadrado do rosto
        self.cx, self.cy = self.W / 2, self.F / 2 + 12 * escala
        self.zoom = self.F * 0.0385
        v = self.V0
        ax = np.abs(v[:, 0])
        # pesos da boca/queixo (descem quando abre)
        k = np.clip((-4.25 - v[:, 1]) / 0.3, 0, 1)
        wx = 1 - np.clip((ax - 3.2) / 3.8, 0, 1)
        boca = np.where(ax < 2.9, 0.5 + 0.5 * np.cos(np.pi * ax / 2.9), 0)
        f = np.clip((-4.25 - v[:, 1]) / 1.6, 0, 1)
        self.w_queixo = np.where(v[:, 1] < -4.25, k * ((1 - f) * boca + f * wx * 0.75), 0).astype(np.float32)
        lab = (v[:, 1] >= -4.25) & (v[:, 1] < -3.0) & (ax < 3.2)
        self.w_labio = np.where(lab, np.clip(1 - (v[:, 1] + 4.25) / 1.25, 0, 1) * (1 - ax / 3.2), 0).astype(np.float32)
        self.m_boca = ((v[:, 1] < -3.3) & (v[:, 1] > -5.2) & (ax < 3.2)).astype(np.float32)
        # pálpebras de cima
        self.w_palp = np.zeros(len(v), np.float32)
        for cx in (-3.18, 3.18):
            dx, dy = v[:, 0] - cx, v[:, 1] - 2.63
            sel = (np.abs(dx) < 2.1) & (dy > 0) & (dy < 1.4)
            self.w_palp = np.where(sel, dy * 0.95 * (1 - np.abs(dx) / 2.1 * 0.4), self.w_palp)
        self.olhos = [(159, 145, 33, 133), (386, 374, 263, 362)]
        self.brilho = (0.8 + 0.4 * ((np.arange(len(v)) * 37) % 11) / 11).astype(np.float32)
        try:
            self.fonte = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", int(15 * escala))
        except Exception:
            try:
                self.fonte = ImageFont.load_default(int(15 * escala))
            except Exception:
                self.fonte = ImageFont.load_default()
        try:
            self.fonte_p = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", int(12.5 * escala))
            self.fonte_b = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", int(14 * escala))
        except Exception:
            try:
                self.fonte_p = ImageFont.load_default(int(12.5 * escala))
                self.fonte_b = ImageFont.load_default(int(14 * escala))
            except Exception:
                self.fonte_p = self.fonte_b = ImageFont.load_default()

    def quadro(self, t, estado, abre, fecha, luz, olhar, varredura, alpha, legenda):
        s, v = self.s, self.V0.copy()
        v[:, 1] -= abre * 1.35 * self.w_queixo
        v[:, 2] -= abre * 0.3 * self.w_queixo
        v[:, 1] += abre * 0.35 * self.w_labio
        v[:, 0] *= 1 - abre * 0.07 * self.m_boca
        v[:, 1] -= fecha * self.w_palp
        ry = olhar + math.sin(t * 0.35) * 0.06
        rx = (-0.12 if estado == "pensando" else 0.02) + math.sin(t * 0.5) * 0.03
        cy_, sy_ = math.cos(ry), math.sin(ry)
        x = v[:, 0] * cy_ + v[:, 2] * sy_
        z = -v[:, 0] * sy_ + v[:, 2] * cy_
        cx_, sx_ = math.cos(rx), math.sin(rx)
        y = v[:, 1] * cx_ - z * sx_
        z = v[:, 1] * sx_ + z * cx_
        persp = 46 / (46 - z)
        px = self.cx + x * self.zoom * persp
        py = self.cy - (y + 1.4) * self.zoom * persp
        # brilho de cada ponto
        b = np.full(len(v), 1.05 * luz, np.float32)
        if varredura is not None:
            b += np.clip(1 - np.abs(y - varredura) / 1.2, 0, 1) * 1.8
        if estado == "falando":
            b += abre * 0.9 * self.m_boca
        b = np.clip(b * self.brilho, 0, 2.2)

        cam = Image.new("RGBA", (self.W, self.H), (0, 0, 0, 0))
        d = ImageDraw.Draw(cam)
        a, c = self.E[:, 0], self.E[:, 1]
        be = (b[a] + b[c]) / 2
        larg = max(1, int(round(1.0 * s)))
        for i in range(len(self.E)):
            k = be[i] * 0.6
            d.line((px[a[i]], py[a[i]], px[c[i]], py[c[i]]),
                   fill=(int(min(255, 70 * k + 20)), int(min(255, 170 * k + 30)), 255, int(min(255, 150 * k))), width=larg)
        r = 1.25 * s
        mx, my = (px[a] + px[c]) / 2, (py[a] + py[c]) / 2
        for i in range(len(mx)):
            k = be[i] * 0.55
            d.point((mx[i], my[i]), fill=(int(min(255, 90 * k + 40)), int(min(255, 190 * k + 40)), 255, int(min(255, 200 * k))))
        for i in range(len(px)):
            k = b[i]
            d.ellipse((px[i] - r, py[i] - r, px[i] + r, py[i] + r),
                      fill=(int(min(255, 120 * k + 40)), int(min(255, 210 * k + 30)), 255, int(min(255, 230 * k))))
        # brilho (glow) barato: borra em meia resolução
        meia = cam.resize((self.W // 2, self.H // 2), Image.BILINEAR).filter(ImageFilter.GaussianBlur(2.2 * s))
        glow = meia.resize((self.W, self.H), Image.BILINEAR)
        # olhos
        olhos = Image.new("RGBA", (self.W, self.H), (0, 0, 0, 0))
        do = ImageDraw.Draw(olhos)
        oa = int(255 * (1 - fecha) * min(1, luz))
        for u, dn, e1, e2 in self.olhos:
            ex, ey = (px[e1] + px[e2]) / 2, (py[u] + py[dn]) / 2
            rr = 7 * s
            do.ellipse((ex - rr, ey - rr * (1 - fecha * 0.85), ex + rr, ey + rr * (1 - fecha * 0.85)), fill=(175, 235, 255, oa))
        olhos = Image.alpha_composite(olhos.filter(ImageFilter.GaussianBlur(5 * s)), olhos.filter(ImageFilter.GaussianBlur(1.5 * s)))

        # sombra escura só em volta do rosto (some antes da borda da janela): dá contraste em fundo claro
        sombra_a = cam.getchannel("A").resize((self.W // 4, self.H // 4), Image.BILINEAR) \
            .filter(ImageFilter.GaussianBlur(3 * s)).resize((self.W, self.H), Image.BILINEAR).point(lambda q: min(150, q * 3))
        out = Image.new("RGBA", (self.W, self.H), (4, 10, 26, 0))
        out.putalpha(sombra_a)
        out = Image.alpha_composite(out, glow)
        out = Image.alpha_composite(out, glow)
        out = Image.alpha_composite(out, cam)
        out = Image.alpha_composite(out, olhos)
        if legenda:
            self._legenda(out, legenda)
        if alpha < 1:
            al = out.getchannel("A").point(lambda q: int(q * alpha))
            out.putalpha(al)
        return out

    # ---- modo de edição (arrastar e mudar o tamanho, tipo HUD de jogo)
    def botoes_edicao(self):
        """Retângulos clicáveis da moldura de edição, em pixels da janela."""
        s = self.s
        bw, bh, gap = 96 * s, 30 * s, 10 * s
        by = self.F + 34 * s
        x0 = (self.W - 2 * bw - gap) / 2
        c = 30 * s
        return {"salvar": (x0, by, x0 + bw, by + bh),
                "cancelar": (x0 + bw + gap, by, x0 + 2 * bw + gap, by + bh),
                "canto": (self.W - c, self.H - c, self.W, self.H)}

    def moldura_edicao(self, im, tamanho, sobre=None):
        s, W, H = self.s, self.W, self.H
        cam = Image.new("RGBA", im.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(cam)
        lw = max(1, int(round(2 * s)))
        # fundo quase transparente: precisa de alfa > 0 pra janela receber o mouse em toda a caixa
        d.rounded_rectangle((lw, lw, W - 1 - lw, H - 1 - lw), radius=16 * s, fill=(30, 110, 255, 34))
        # borda tracejada
        traco, vao = 12 * s, 8 * s
        cor = (120, 205, 255, 230)
        for (xa, ya, xb, yb) in ((lw, lw, W - 1 - lw, lw), (lw, H - 1 - lw, W - 1 - lw, H - 1 - lw),
                                 (lw, lw, lw, H - 1 - lw), (W - 1 - lw, lw, W - 1 - lw, H - 1 - lw)):
            comp = math.hypot(xb - xa, yb - ya)
            t = 16 * s
            while t < comp - 16 * s:
                f1, f2 = t / comp, min(comp - 16 * s, t + traco) / comp
                d.line((xa + (xb - xa) * f1, ya + (yb - ya) * f1, xa + (xb - xa) * f2, ya + (yb - ya) * f2), fill=cor, width=lw)
                t += traco + vao
        b = self.botoes_edicao()
        # alça do canto (puxa pra mudar o tamanho)
        cx0, cy0, cx1, cy1 = b["canto"]
        m = 6 * s
        d.polygon(((cx1 - m, cy0 + m), (cx1 - m, cy1 - m), (cx0 + m, cy1 - m)),
                  fill=(150, 220, 255, 255 if sobre == "canto" else 200))
        # dica
        dica = f"Arraste pra mover · canto ou rodinha: tamanho {round(tamanho * 100)}%"
        tw = d.textlength(dica, font=self.fonte_p)
        if tw > W - 20 * s:
            dica = f"Arraste · canto/rodinha: {round(tamanho * 100)}%"
            tw = d.textlength(dica, font=self.fonte_p)
        tx, ty = (W - tw) / 2, self.F + 8 * s
        d.rounded_rectangle((tx - 10 * s, ty - 3 * s, tx + tw + 10 * s, ty + self.fonte_p.size * 1.35),
                            radius=9 * s, fill=(6, 14, 32, 210))
        d.text((tx, ty), dica, font=self.fonte_p, fill=(200, 228, 255, 255))
        # botões
        for nome, txt, fundo, fundo2 in (("salvar", "Salvar", (40, 150, 255, 245), (80, 180, 255, 255)),
                                         ("cancelar", "Cancelar", (16, 26, 48, 235), (36, 52, 84, 245))):
            x0, y0, x1, y1 = b[nome]
            d.rounded_rectangle((x0, y0, x1, y1), radius=(y1 - y0) / 2, fill=fundo2 if sobre == nome else fundo,
                                outline=(120, 200, 255, 160), width=max(1, int(s)))
            ww = d.textlength(txt, font=self.fonte_b)
            d.text(((x0 + x1 - ww) / 2, (y0 + y1) / 2 - self.fonte_b.size * 0.62), txt, font=self.fonte_b,
                   fill=(255, 255, 255, 255))
        im.alpha_composite(cam)

    def _linhas(self, d, texto, larg_max):
        """Quebra em até 2 linhas que cabem na janela; corta com … se passar."""
        pal, linhas, atual = texto.split(), [], ""
        for p in pal:
            teste = (atual + " " + p).strip()
            if d.textlength(teste, font=self.fonte) <= larg_max or not atual:
                atual = teste
            else:
                linhas.append(atual); atual = p
        if atual:
            linhas.append(atual)
        if len(linhas) > 2:
            linhas = linhas[:2]
            while linhas[1] and d.textlength(linhas[1] + "…", font=self.fonte) > larg_max:
                linhas[1] = linhas[1][:-1]
            linhas[1] = linhas[1].rstrip() + "…"
        return linhas

    def _legenda(self, im, texto):
        s = self.s
        camada = Image.new("RGBA", im.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(camada)
        pad_x, pad_y = 16 * s, 7 * s
        linhas = self._linhas(d, texto, self.W - 2 * pad_x - 8 * s)
        alt_l = self.fonte.size * 1.3
        larg = max(d.textlength(l, font=self.fonte) for l in linhas)
        pw, ph = larg + 2 * pad_x, alt_l * len(linhas) + 2 * pad_y
        bx, by = (self.W - pw) / 2, self.F + 6 * s
        raio = min(ph / 2, 18 * s)
        d.rounded_rectangle((bx, by, bx + pw, by + ph), radius=raio, fill=(6, 14, 32, 220), outline=(110, 180, 255, 90))
        for i, l in enumerate(linhas):
            lw = d.textlength(l, font=self.fonte)
            d.text(((self.W - lw) / 2, by + pad_y + i * alt_l), l, font=self.fonte, fill=(216, 236, 255, 255))
        im.alpha_composite(camada)


# ======================================================================= animação (estado -> quadro)
class Animacao:
    def __init__(self, desenho):
        self.d = desenho
        self.estado = "esperando"
        self.legenda = ""
        self.mostrar_legenda = True
        self.vol, self.vol_quando = 0.0, 0.0
        self.abre = 0.0
        self.pisca, self.prox_pisca = 0.0, 1.5
        self.luz = 0.0
        self.olhar, self.olhar_alvo, self.prox_olhar = 0.0, 0.0, 0.0
        self.alpha = 0.0
        self.forcar = False                  # modo de edição: fica visível mesmo esperando
        self.t0 = time.time()
        self.ultimo = time.time()

    def passo(self):
        agora = time.time()
        dt = min(0.08, agora - self.ultimo)
        self.ultimo = agora
        t = agora - self.t0
        e = self.estado
        alvo = 0.0
        if e == "falando":
            if agora - self.vol_quando < 0.4:
                alvo = min(1.0, self.vol * 1.15)
            else:
                s_ = max(0, math.sin(t * 11.5)) * max(0.25, abs(math.sin(t * 2.7)))
                alvo = s_ ** 0.8
        self.abre += (alvo - self.abre) * min(1, dt * 22)
        self.prox_pisca -= dt
        if self.prox_pisca < 0:
            self.pisca, self.prox_pisca = 1.0, 2.2 + random.random() * 3.5
        self.pisca = max(0.0, self.pisca - dt * 7)
        fecha = math.sin(min(1, self.pisca) * math.pi)
        self.prox_olhar -= dt
        if self.prox_olhar < 0:
            if e == "pensando":
                self.olhar_alvo, self.prox_olhar = random.choice([-0.35, 0.35]), 0.9
            else:
                self.olhar_alvo, self.prox_olhar = (random.random() - 0.5) * 0.22, 2 + random.random() * 2
        self.olhar += (self.olhar_alvo - self.olhar) * min(1, dt * 3)
        if e == "ouvindo":
            luz_alvo = 1.05 + (self.vol * 0.9 if agora - self.vol_quando < 0.4 else 0.2 * max(0, math.sin(t * 6)))
        else:
            luz_alvo = {"esperando": 0.7 if self.forcar else 0.0, "pensando": 0.9, "falando": 1.0}.get(e, 1.0)
        self.luz += (luz_alvo - self.luz) * min(1, dt * 5)
        self.alpha += ((0.0 if e == "esperando" and not self.forcar else 1.0) - self.alpha) * min(1, dt * 9)
        varredura = ((t * 9) % 26) - 13 if e == "pensando" else None
        leg = self.legenda if (self.mostrar_legenda and e != "esperando" and not self.forcar) else ""
        return self.d.quadro(t, e, self.abre, fecha, max(self.luz, 0.05), self.olhar, varredura, self.alpha, leg)


# ======================================================================= janela do Windows
TAM_MIN, TAM_MAX = 0.5, 2.5          # tamanho do rosto: 50% a 250%


def _tam(v):
    try:
        return max(TAM_MIN, min(TAM_MAX, float(v)))
    except Exception:
        return 1.0


class Rosto:
    """Interface que o ui.py usa: estado(), volume(), legenda(), recarregar(), editar(), fim_edicao(), mudar_tamanho()."""

    def __init__(self, cfg_fn=dict, log=print, ao_salvar=None, ao_mudar=None):
        self.cfg_fn = cfg_fn
        self.cfg = cfg_fn() or {}
        self.log = log
        self.ao_salvar = ao_salvar or (lambda x, y, tam: None)     # salvou a posição/tamanho novos
        self.ao_mudar = ao_mudar or (lambda editando, tam: None)   # entrou/saiu da edição ou mudou o tamanho
        self.anim = None
        self.visivel = False
        self.editando = False
        self.dpi = 1.0
        self._cmds = queue.Queue()
        self.pedido = threading.Event()
        self.pronto = threading.Event()
        self.erro = None
        threading.Thread(target=self._rodar, daemon=True).start()

    # ---- chamado de outras threads
    def estado(self, e, texto=None):
        if self.anim is None:
            return
        self.anim.estado = e
        if texto is not None:
            self.anim.legenda = texto
        self.pedido.set()

    def volume(self, v):
        if self.anim is not None:
            self.anim.vol, self.anim.vol_quando = v, time.time()

    def legenda(self, ligada):
        if self.anim is not None:
            self.anim.mostrar_legenda = bool(ligada)

    def recarregar(self):
        """Relê os ajustes (posição, tamanho)."""
        self.cfg = self.cfg_fn() or {}
        self.pedido.set()

    def editar(self):
        """Modo de edição: rosto aparece com moldura, dá pra arrastar e mudar o tamanho."""
        self._cmds.put(("editar",)); self.pedido.set()

    def fim_edicao(self, salvar):
        self._cmds.put(("fim", bool(salvar))); self.pedido.set()

    def mudar_tamanho(self, fator):
        self._cmds.put(("tam", float(fator))); self.pedido.set()

    def tamanho_cfg(self):
        return _tam(self.cfg.get("rosto_tamanho", 1.0))

    # ---- thread da janela
    def _rodar(self):
        try:
            if WIN:
                import ctypes
                try:
                    self.dpi = ctypes.windll.user32.GetDpiForSystem() / 96
                except Exception:
                    pass
            self.anim = Animacao(Desenho(self.dpi * self.tamanho_cfg()))
            if WIN:
                self._janela_windows()
            else:
                self.pronto.set()
        except Exception as e:
            import traceback
            self.erro = repr(e)
            self.log("rosto: não deu pra criar\n" + traceback.format_exc())
            self.pronto.set()

    def _janela_windows(self):
        import ctypes
        from ctypes import wintypes as wt
        u32, g32, k32 = ctypes.windll.user32, ctypes.windll.gdi32, ctypes.windll.kernel32
        k32.GetModuleHandleW.restype = wt.HMODULE
        u32.GetDC.restype = wt.HDC
        u32.GetDC.argtypes = [wt.HWND]
        g32.CreateCompatibleDC.restype = wt.HDC
        g32.CreateCompatibleDC.argtypes = [wt.HDC]
        u32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
        u32.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.UINT]
        u32.PeekMessageW.argtypes = [ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT, wt.UINT]
        u32.DefWindowProcW.restype = ctypes.c_ssize_t
        u32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
        u32.SetCapture.argtypes = [wt.HWND]
        u32.GetCursorPos.argtypes = [ctypes.POINTER(wt.POINT)]
        u32.GetWindowLongW.argtypes = [wt.HWND, ctypes.c_int]
        u32.SetWindowLongW.argtypes = [wt.HWND, ctypes.c_int, wt.LONG]
        u32.LoadCursorW.restype = wt.HANDLE
        u32.LoadCursorW.argtypes = [wt.HINSTANCE, ctypes.c_void_p]
        u32.SetCursor.argtypes = [wt.HANDLE]
        u32.MonitorFromPoint.restype = wt.HANDLE
        u32.MonitorFromPoint.argtypes = [wt.POINT, wt.DWORD]
        g32.DeleteObject.argtypes = [wt.HGDIOBJ]
        WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)

        class WNDCLASSEXW(ctypes.Structure):
            _fields_ = [("cbSize", wt.UINT), ("style", wt.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                        ("cbWndExtra", ctypes.c_int), ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON), ("hCursor", wt.HANDLE),
                        ("hbrBackground", wt.HBRUSH), ("lpszMenuName", wt.LPCWSTR), ("lpszClassName", wt.LPCWSTR), ("hIconSm", wt.HICON)]

        class BITMAPINFOHEADER(ctypes.Structure):
            _fields_ = [("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG), ("biPlanes", wt.WORD),
                        ("biBitCount", wt.WORD), ("biCompression", wt.DWORD), ("biSizeImage", wt.DWORD),
                        ("biXPelsPerMeter", wt.LONG), ("biYPelsPerMeter", wt.LONG), ("biClrUsed", wt.DWORD), ("biClrImportant", wt.DWORD)]

        class BLENDFUNCTION(ctypes.Structure):
            _fields_ = [("BlendOp", ctypes.c_byte), ("BlendFlags", ctypes.c_byte), ("SourceConstantAlpha", ctypes.c_ubyte),
                        ("AlphaFormat", ctypes.c_byte)]

        class MONITORINFO(ctypes.Structure):
            _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT), ("rcWork", wt.RECT), ("dwFlags", wt.DWORD)]

        u32.GetMonitorInfoW.argtypes = [wt.HANDLE, ctypes.POINTER(MONITORINFO)]

        EX = 0x00080000 | 0x00000020 | 0x00000008 | 0x00000080 | 0x08000000   # LAYERED|TRANSPARENT|TOPMOST|TOOLWINDOW|NOACTIVATE
        EX_EDITANDO = EX & ~0x00000020                                         # sem TRANSPARENT: recebe o mouse
        st = {"W": 0, "H": 0, "tam": None, "quando": 0.0, "hbmp": None}
        bits = ctypes.c_void_p()
        self._arr = None                     # arrastando: {"modo": "mover"/"canto", ...}
        ed = {"x": 0, "y": 0, "tam": 1.0, "avisado": None, "aviso_t": 0.0}

        def cursor():
            p = wt.POINT()
            u32.GetCursorPos(ctypes.byref(p))
            return p.x, p.y

        def dims(tam):
            return int(360 * self.dpi * tam), int(340 * self.dpi * tam)

        def area_do_monitor(cx, cy):
            mi = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
            mon = u32.MonitorFromPoint(wt.POINT(int(cx), int(cy)), 2)        # 2 = o mais perto
            if mon and u32.GetMonitorInfoW(mon, ctypes.byref(mi)):
                return mi.rcWork
            area = wt.RECT()
            u32.SystemParametersInfoW(0x30, 0, ctypes.byref(area), 0)
            return area

        def caber(x, y, W, H):
            """Não deixa o rosto sair da tela (pega o monitor mais perto)."""
            a = area_do_monitor(x + W // 2, y + H // 2)
            x = max(a.left, min(int(x), a.right - W))
            y = max(a.top, min(int(y), a.bottom - H))
            return x, y

        def posicao_normal():
            W, H = st["W"], st["H"]
            p = self.cfg.get("posicao", "meio")
            if p == "livre" and self.cfg.get("rosto_x") is not None and self.cfg.get("rosto_y") is not None:
                return caber(self.cfg["rosto_x"], self.cfg["rosto_y"], W, H)
            area = wt.RECT()
            u32.SystemParametersInfoW(0x30, 0, ctypes.byref(area), 0)
            if p == "direita":
                x = area.right - W - 24
            elif p == "esquerda":
                x = area.left + 24
            else:
                x = area.left + (area.right - area.left - W) // 2
            return x, area.bottom - H

        def qual(px, py):
            """Em que parte da moldura o mouse está (em pixels da janela)."""
            for nome, (x0, y0, x1, y1) in self.anim.d.botoes_edicao().items():
                if x0 <= px <= x1 and y0 <= py <= y1:
                    return nome
            return "rosto"

        def sobre_agora():
            cx, cy = cursor()
            px, py = cx - ed["x"], cy - ed["y"]
            if 0 <= px < st["W"] and 0 <= py < st["H"]:
                return qual(px, py)
            return None

        def avisar_mudou(forcar=False):
            pct = round(ed["tam"] * 100) if self.editando else round(self.tamanho_cfg() * 100)
            if forcar or (pct != ed["avisado"] and time.time() - ed["aviso_t"] > 0.12):
                ed["avisado"], ed["aviso_t"] = pct, time.time()
                try:
                    self.ao_mudar(self.editando, pct / 100)
                except Exception as e:
                    self.log("rosto ao_mudar:", repr(e))

        def tam_no_centro(novo):
            """Muda o tamanho mantendo o centro do rosto no lugar (rodinha e botões + / −)."""
            novo = _tam(novo)
            W0, H0 = dims(ed["tam"])
            W1, H1 = dims(novo)
            ed["x"] += (W0 - W1) // 2
            ed["y"] += (H0 - H1) // 2
            ed["tam"] = novo

        def mudar_estilo(editando):
            u32.SetWindowLongW(hwnd, -20, EX_EDITANDO if editando else EX)
            u32.SetWindowPos(hwnd, wt.HWND(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010 | 0x0020)

        def proc(h, m, w, l):
            try:
                if self.editando:
                    if m == 0x0201:                                       # botão esquerdo apertou
                        px, py = ctypes.c_short(l & 0xFFFF).value, ctypes.c_short((l >> 16) & 0xFFFF).value
                        q = qual(px, py)
                        if q in ("salvar", "cancelar"):
                            self._cmds.put(("fim", q == "salvar"))
                        else:
                            cx, cy = cursor()
                            self._arr = {"modo": "canto" if q == "canto" else "mover", "cx": cx, "cy": cy,
                                         "x": ed["x"], "y": ed["y"], "tam": ed["tam"]}
                            u32.SetCapture(h)
                        return 0
                    if m == 0x0202:                                       # soltou
                        if self._arr:
                            self._arr = None
                            u32.ReleaseCapture()
                        return 0
                    if m == 0x0215:                                       # perdeu a captura
                        self._arr = None
                        return 0
                    if m == 0x020A:                                       # rodinha
                        delta = ctypes.c_short((w >> 16) & 0xFFFF).value
                        tam_no_centro(ed["tam"] * (1.08 ** (delta / 120)))
                        return 0
                    if m == 0x0020:                                       # qual cursor mostrar
                        q = sobre_agora()
                        if self._arr:
                            q = "canto" if self._arr["modo"] == "canto" else "rosto"
                        c = {"canto": 32642, "salvar": 32649, "cancelar": 32649}.get(q, 32646)
                        u32.SetCursor(u32.LoadCursorW(None, c))
                        return 1
            except Exception as e:
                self.log("rosto proc:", repr(e))
            return u32.DefWindowProcW(h, m, w, l)

        self._proc = WNDPROC(proc)
        hinst = k32.GetModuleHandleW(None)
        wc = WNDCLASSEXW(cbSize=ctypes.sizeof(WNDCLASSEXW), lpfnWndProc=self._proc, hInstance=hinst,
                         lpszClassName="ZazaRosto")
        u32.RegisterClassExW(ctypes.byref(wc))
        W, H = self.anim.d.W, self.anim.d.H
        u32.CreateWindowExW.restype = wt.HWND
        u32.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                        ctypes.c_int, wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID]
        hwnd = u32.CreateWindowExW(EX, "ZazaRosto", "Zaza rosto", 0x80000000, 0, 0, W, H, None, None, hinst, None)
        if not hwnd:
            raise OSError("CreateWindowExW falhou: %d" % k32.GetLastError())
        self.hwnd = hwnd
        tela_dc = u32.GetDC(None)
        mem_dc = g32.CreateCompatibleDC(tela_dc)
        g32.CreateDIBSection.restype = wt.HBITMAP
        g32.CreateDIBSection.argtypes = [wt.HDC, ctypes.c_void_p, wt.UINT, ctypes.POINTER(ctypes.c_void_p), wt.HANDLE, wt.DWORD]
        g32.SelectObject.argtypes = [wt.HDC, wt.HGDIOBJ]
        g32.SelectObject.restype = wt.HGDIOBJ
        blend = BLENDFUNCTION(0, 0, 255, 1)
        orig = wt.POINT(0, 0)
        u32.UpdateLayeredWindow.argtypes = [wt.HWND, wt.HDC, ctypes.POINTER(wt.POINT), ctypes.POINTER(wt.SIZE), wt.HDC,
                                            ctypes.POINTER(wt.POINT), wt.DWORD, ctypes.POINTER(BLENDFUNCTION), wt.DWORD]

        def montar(tam):
            """(Re)cria o desenho e o bitmap no tamanho pedido."""
            if st["tam"] is None or abs(tam - st["tam"]) > 1e-6:
                if st["tam"] is not None:
                    self.anim.d = Desenho(self.dpi * tam)
                W, H = self.anim.d.W, self.anim.d.H
                bmi = BITMAPINFOHEADER(biSize=40, biWidth=W, biHeight=-H, biPlanes=1, biBitCount=32, biCompression=0)
                novo = g32.CreateDIBSection(mem_dc, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
                g32.SelectObject(mem_dc, novo)
                if st["hbmp"]:
                    g32.DeleteObject(st["hbmp"])
                st.update(W=W, H=H, tam=tam, hbmp=novo, quando=time.time())

        montar(self.tamanho_cfg())
        self.log(f"rosto: janela nativa {st['W']}x{st['H']} (escala {self.anim.d.s:.2f})")
        self.pronto.set()
        msg = wt.MSG()
        primeira = True
        while True:
            while u32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                u32.TranslateMessage(ctypes.byref(msg)); u32.DispatchMessageW(ctypes.byref(msg))
            # pedidos da janela de ajustes (ou dos botões da moldura)
            while True:
                try:
                    c = self._cmds.get_nowait()
                except queue.Empty:
                    break
                if c[0] == "editar" and not self.editando:
                    ed["x"], ed["y"] = posicao_normal()
                    ed["tam"] = st["tam"]
                    self.editando = True
                    self.anim.forcar = True
                    mudar_estilo(True)
                    avisar_mudou(True)
                    self.log(f"rosto: editando em ({ed['x']},{ed['y']}) tamanho {ed['tam']:.2f}")
                elif c[0] == "fim" and self.editando:
                    if self._arr:
                        self._arr = None
                        u32.ReleaseCapture()
                    self.editando = False
                    self.anim.forcar = False
                    mudar_estilo(False)
                    if c[1]:
                        x, y = caber(ed["x"], ed["y"], *dims(ed["tam"]))
                        tam = round(ed["tam"], 3)
                        self.cfg = dict(self.cfg, posicao="livre", rosto_x=x, rosto_y=y, rosto_tamanho=tam)
                        self.log(f"rosto: salvo em ({x},{y}) tamanho {tam}")
                        threading.Thread(target=self.ao_salvar, args=(x, y, tam), daemon=True).start()
                    else:
                        self.log("rosto: edição cancelada")
                    avisar_mudou(True)
                elif c[0] == "tam" and self.editando:
                    tam_no_centro(ed["tam"] * c[1])
            # arrastando: segue o mouse
            if self.editando and self._arr:
                cx, cy = cursor()
                a = self._arr
                dx, dy = cx - a["cx"], cy - a["cy"]
                if a["modo"] == "mover":
                    ed["x"], ed["y"] = a["x"] + dx, a["y"] + dy
                else:                                          # canto: o canto de cima/esquerda fica parado
                    W0, H0 = dims(a["tam"])
                    ed["tam"] = _tam(a["tam"] * (1 + (dx / W0 + dy / H0) / 2))
            if self.editando:
                ed["x"], ed["y"] = caber(ed["x"], ed["y"], *dims(ed["tam"]))
                avisar_mudou()
            # tamanho: refaz o desenho quando muda (no máximo ~14x por segundo enquanto arrasta)
            alvo = ed["tam"] if self.editando else self.tamanho_cfg()
            if abs(alvo - st["tam"]) > 0.004 and (not self._arr or time.time() - st["quando"] > 0.07):
                montar(alvo)
            ativo = self.editando or self.anim.estado != "esperando" or self.anim.alpha > 0.02
            if not ativo:
                if self.visivel:
                    u32.ShowWindow(hwnd, 0)
                    self.visivel = False
                self.pedido.wait(0.25)
                self.pedido.clear()
                continue
            t0 = time.time()
            W, H = st["W"], st["H"]
            im = self.anim.passo()
            if self.editando:
                self.anim.d.moldura_edicao(im, ed["tam"], None if self._arr else sobre_agora())
            a = np.asarray(im, dtype=np.uint16)
            alfa = a[:, :, 3:4]
            bgra = np.empty((H, W, 4), np.uint8)
            bgra[:, :, 0:3] = (a[:, :, 2::-1] * alfa // 255).astype(np.uint8)    # BGR pré-multiplicado
            bgra[:, :, 3] = alfa[:, :, 0].astype(np.uint8)
            ctypes.memmove(bits.value, bgra.ctypes.data, W * H * 4)
            pt = wt.POINT(*((ed["x"], ed["y"]) if self.editando else posicao_normal()))
            tam = wt.SIZE(W, H)
            ok = u32.UpdateLayeredWindow(hwnd, tela_dc, ctypes.byref(pt), ctypes.byref(tam), mem_dc, ctypes.byref(orig),
                                         0, ctypes.byref(blend), 2)
            if not self.visivel:
                u32.ShowWindow(hwnd, 4)          # mostrar sem ativar
                u32.SetWindowPos(hwnd, wt.HWND(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)
                self.visivel = True
                if primeira:
                    primeira = False
                    self.log(f"rosto: apareceu em ({pt.x},{pt.y}) ok={ok} quadro={1000 * (time.time() - t0):.0f}ms")
            espera = 1 / 30 - (time.time() - t0)
            if espera > 0:
                time.sleep(espera)
