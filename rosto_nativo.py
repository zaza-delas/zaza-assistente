# Rosto holográfico desenhado direto no Windows (janela em camadas com transparência de verdade,
# igual a um PNG). Os cliques passam através dele e ele só aparece quando você chama.
# O desenho é feito com PIL a partir da malha de rosto (ui/rosto_malha.json).
import os, sys, json, math, time, random, threading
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
            luz_alvo = {"esperando": 0.0, "pensando": 0.9, "falando": 1.0}.get(e, 1.0)
        self.luz += (luz_alvo - self.luz) * min(1, dt * 5)
        self.alpha += ((0.0 if e == "esperando" else 1.0) - self.alpha) * min(1, dt * 9)
        varredura = ((t * 9) % 26) - 13 if e == "pensando" else None
        leg = self.legenda if (self.mostrar_legenda and e != "esperando") else ""
        return self.d.quadro(t, e, self.abre, fecha, max(self.luz, 0.05), self.olhar, varredura, self.alpha, leg)


# ======================================================================= janela do Windows
class Rosto:
    """Interface que o ui.py usa: estado(), volume(), legenda()."""

    def __init__(self, posicao_fn=lambda: "meio", log=print):
        self.posicao_fn = posicao_fn
        self.log = log
        self.anim = None
        self.visivel = False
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

    # ---- thread da janela
    def _rodar(self):
        try:
            escala = 1.0
            if WIN:
                import ctypes
                try:
                    escala = ctypes.windll.user32.GetDpiForSystem() / 96
                except Exception:
                    pass
            self.anim = Animacao(Desenho(escala))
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

        self._proc = WNDPROC(lambda h, m, w, l: u32.DefWindowProcW(h, m, w, l))
        hinst = k32.GetModuleHandleW(None)
        wc = WNDCLASSEXW(cbSize=ctypes.sizeof(WNDCLASSEXW), lpfnWndProc=self._proc, hInstance=hinst,
                         lpszClassName="ZazaRosto")
        u32.RegisterClassExW(ctypes.byref(wc))
        W, H = self.anim.d.W, self.anim.d.H
        EX = 0x00080000 | 0x00000020 | 0x00000008 | 0x00000080 | 0x08000000   # LAYERED|TRANSPARENT|TOPMOST|TOOLWINDOW|NOACTIVATE
        u32.CreateWindowExW.restype = wt.HWND
        u32.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                        ctypes.c_int, wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID]
        hwnd = u32.CreateWindowExW(EX, "ZazaRosto", "Zaza rosto", 0x80000000, 0, 0, W, H, None, None, hinst, None)
        if not hwnd:
            raise OSError("CreateWindowExW falhou: %d" % k32.GetLastError())
        self.hwnd = hwnd
        tela_dc = u32.GetDC(None)
        mem_dc = g32.CreateCompatibleDC(tela_dc)
        bmi = BITMAPINFOHEADER(biSize=40, biWidth=W, biHeight=-H, biPlanes=1, biBitCount=32, biCompression=0)
        bits = ctypes.c_void_p()
        g32.CreateDIBSection.restype = wt.HBITMAP
        g32.CreateDIBSection.argtypes = [wt.HDC, ctypes.c_void_p, wt.UINT, ctypes.POINTER(ctypes.c_void_p), wt.HANDLE, wt.DWORD]
        hbmp = g32.CreateDIBSection(mem_dc, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
        g32.SelectObject.argtypes = [wt.HDC, wt.HGDIOBJ]
        g32.SelectObject(mem_dc, hbmp)
        blend = BLENDFUNCTION(0, 0, 255, 1)
        tam = wt.SIZE(W, H)
        orig = wt.POINT(0, 0)
        u32.UpdateLayeredWindow.argtypes = [wt.HWND, wt.HDC, ctypes.POINTER(wt.POINT), ctypes.POINTER(wt.SIZE), wt.HDC,
                                            ctypes.POINTER(wt.POINT), wt.DWORD, ctypes.POINTER(BLENDFUNCTION), wt.DWORD]

        def posicao():
            area = wt.RECT()
            u32.SystemParametersInfoW(0x30, 0, ctypes.byref(area), 0)
            p = self.posicao_fn()
            if p == "direita":
                x = area.right - W - 24
            elif p == "esquerda":
                x = area.left + 24
            else:
                x = area.left + (area.right - area.left - W) // 2
            return wt.POINT(x, area.bottom - H)

        self.log(f"rosto: janela nativa {W}x{H} (escala {self.anim.d.s:.2f})")
        self.pronto.set()
        msg = wt.MSG()
        primeira = True
        while True:
            while u32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                u32.TranslateMessage(ctypes.byref(msg)); u32.DispatchMessageW(ctypes.byref(msg))
            ativo = self.anim.estado != "esperando" or self.anim.alpha > 0.02
            if not ativo:
                if self.visivel:
                    u32.ShowWindow(hwnd, 0)
                    self.visivel = False
                self.pedido.wait(0.25)
                self.pedido.clear()
                continue
            t0 = time.time()
            im = self.anim.passo()
            a = np.asarray(im, dtype=np.uint16)
            alfa = a[:, :, 3:4]
            bgra = np.empty((H, W, 4), np.uint8)
            bgra[:, :, 0:3] = (a[:, :, 2::-1] * alfa // 255).astype(np.uint8)    # BGR pré-multiplicado
            bgra[:, :, 3] = alfa[:, :, 0].astype(np.uint8)
            ctypes.memmove(bits.value, bgra.ctypes.data, W * H * 4)
            pt = posicao()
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
