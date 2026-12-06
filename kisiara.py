#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
kisiara.py — Masaüstü arayüz (CustomTkinter).

Çalıştır:
    ~/Tools/.venv-osint/Scripts/pythonw.exe kisiara.py

Özellikler:
  - İsim + opsiyonel şehir → Türk interneti + sosyal medya taraması
  - Platform logoları (Instagram, Facebook, LinkedIn, X, TikTok, Telegram)
  - Gizli/açık durumu, takipçi sayıları, bio
  - Eşleşme güveni — gürültü en alta atılır
  - Filtre + CSV dışa aktarma
  - Arka planda tarama
"""

from __future__ import annotations

import csv
import os
import queue
import re
import sys
import threading
import webbrowser
from pathlib import Path

import customtkinter as ctk
from tkinter import filedialog
import tkinter as tk
from PIL import Image

# ---------------------------------------------------------------- tema
ctk.set_appearance_mode("dark")

# renk paleti — derin siyah + amber/turuncu vurgu + platform renkleri
VOID = "#08080a"          # en arka plan
SURFACE = "#101014"       # üst bar / panel
CARD = "#16161c"          # kart
CARD_HOVER = "#1e1e26"
BORDER = "#26262f"
BORDER_HI = "#34343f"
VURGU = "#ff6b1a"         # turuncu ana vurgu
VURGU_HI = "#ff8340"
VURGU_LO = "#c94d0e"
TURKUAZ = "#22d3ee"       # ikincil vurgu
MOR = "#a78bfa"
YESIL = "#34d399"
SARI = "#fbbf24"
KIRMIZI = "#f87171"
METIN = "#f4f4f7"
METIN2 = "#b4b4c0"
GRI = "#7c7c8a"
GRI_K = "#4a4a56"

PLATFORM_RENK = {
    "instagram": "#e1306c",
    "facebook": "#1877f2",
    "linkedin": "#0a66c2",
    "x": "#e7e9ea",
    "tiktok": "#00f2ea",
    "telegram": "#229ed9",
    "youtube": "#ff0000",
    "github": "#f0f6fc",
    "steam": "#66c0f4",
    "dribbble": "#ea4c89",
    "eksisozluk": "#ffc400",
    "donanimhaber": "#e30613",
}

# üst barda ve boş ekranda gösterilen platformlar
ONE_CIKANLAR = ("instagram", "facebook", "linkedin", "x", "tiktok", "github", "eksisozluk")

ASSETS = Path(__file__).parent / "assets"
_ikon_onbellek: dict[str, ctk.CTkImage] = {}


def logo(platform: str, boy: int = 44) -> ctk.CTkImage | None:
    """Platform logosunu CTkImage olarak döndür (önbellekli)."""
    anahtar = f"{platform}_{boy}"
    if anahtar in _ikon_onbellek:
        return _ikon_onbellek[anahtar]
    yol = ASSETS / f"{platform}_{boy}.png"
    if not yol.exists():
        yol = ASSETS / f"{platform}_{44}.png"
    if not yol.exists():
        return None
    try:
        im = Image.open(yol).convert("RGBA")
        ct = ctk.CTkImage(light_image=im, dark_image=im, size=(boy, boy))
        _ikon_onbellek[anahtar] = ct
        return ct
    except Exception:
        return None


sys.path.insert(0, str(Path(__file__).parent))
from isimtara import topla, Profil, Rapor  # noqa: E402
from guvenlik import csv_hucre, guvenli_url, temiz_metin  # noqa: E402


# ---------------------------------------------------------------- güven
def guven_hesapla(p: Profil, isim: str) -> tuple[str, int]:
    def sade(s: str) -> str:
        s = (s.replace("İ", "i").replace("I", "i").replace("ı", "i")
              .replace("Ş", "s").replace("ş", "s").replace("Ğ", "g").replace("ğ", "g")
              .replace("Ü", "u").replace("ü", "u").replace("Ö", "o").replace("ö", "o")
              .replace("Ç", "c").replace("ç", "c").lower())
        return re.sub(r"[^a-z0-9]", "", s)

    parcalar = [x for x in isim.split() if sade(x)]
    if len(parcalar) < 2:
        return "düşük", 0
    ad, soyad = sade(parcalar[0]), sade(parcalar[-1])
    k = sade(p.kullanici or "")
    baslik = sade(p.baslik or "")
    bio = sade(p.bio or "")

    skor = 0
    soyad_var = bool(soyad) and len(soyad) >= 4 and soyad[:4] in k
    ad_var = bool(ad) and ad in k
    if ad_var:
        skor += 2
    if soyad_var:
        skor += 4
    if ad in baslik and soyad and soyad[:3] in baslik:
        skor += 4
    elif ad in baslik:
        skor += 1
    # bio tek başına asla "yüksek" yapmaz — sadece ad zaten eşleşmişse destek puanı
    if ad in bio and (ad_var or ad in baslik):
        skor += 1
    if not ad_var and ad not in baslik and ad not in bio:
        skor -= 4
    # kullanıcı adında veya görünen adda soyad yoksa en fazla "orta"
    soyad_gorunur = soyad_var or (len(soyad) >= 4 and soyad[:4] in baslik)
    if not soyad_gorunur and skor > 5:
        skor = 5

    if skor >= 6:
        return "yüksek", skor
    if skor >= 3:
        return "orta", skor
    return "düşük", skor


# ---------------------------------------------------------------- kart
class ProfilKarti(ctk.CTkFrame):
    def __init__(self, master, p: Profil, guven: str, skor: int):
        super().__init__(master, fg_color=CARD, corner_radius=12,
                         border_width=1, border_color=BORDER)
        self.p = p
        renk = PLATFORM_RENK.get(p.tur, GRI)

        # hover efekti
        self.bind("<Enter>", lambda e: self.configure(fg_color=CARD_HOVER,
                                                      border_color=BORDER_HI))
        self.bind("<Leave>", lambda e: self.configure(fg_color=CARD,
                                                      border_color=BORDER))

        # sol renk şeridi — tüm kartı kaplar
        serit = ctk.CTkFrame(self, width=3, fg_color=renk, corner_radius=2)
        serit.place(x=0, y=9, relheight=1.0)

        # --- profil fotoğrafı: varsa fotoğraf, yoksa platform logosu
        self.foto_yolu = ""
        try:
            from foto import onbellekten
            self.foto_yolu = onbellekten(p.url, (40, 40)) if p.url else ""
        except Exception:
            self.foto_yolu = ""

        if self.foto_yolu:
            # CTkImage kullan — tk.PhotoImage HighDPI'da ölçeklenmez (bulanık kalır)
            try:
                _im = Image.open(self.foto_yolu)
                self._foto = ctk.CTkImage(light_image=_im, dark_image=_im, size=(40, 40))
                ctk.CTkLabel(self, image=self._foto, text="", width=40, height=40,
                             fg_color="transparent").place(x=24, rely=0.5, anchor="w")
            except Exception:
                self._foto = None
                self.foto_yolu = ""
            # platform rozeti — fotoğrafın ÜZERİNE DEĞİL.
            # 18px rozet 40px fotoğrafın %20'sini kapatıyordu; fotoğrafın
            # sol üst köşesine, fotoğrafın dışına 14px rozet olarak konur.
            rozet = logo(p.tur, 24)
            if rozet:
                self._rozet = rozet
                ctk.CTkLabel(self, image=rozet, text="", width=16, height=16,
                             fg_color=CARD, corner_radius=8).place(
                    x=10, rely=0.5, y=13, anchor="center")
        else:
            # fotoğraf yok → platform logosu
            lg = logo(p.tur, 34)
            if lg:
                ctk.CTkLabel(self, image=lg, text="", width=34, height=34).place(
                    x=14, rely=0.5, anchor="w")
            else:
                ctk.CTkLabel(self, text=p.tur[:2].upper(), width=34, height=34,
                             fg_color="#22222a", corner_radius=9, text_color=renk,
                             font=ctk.CTkFont(size=11, weight="bold")).place(
                    x=14, rely=0.5, anchor="w")

        # içerik sütunu
        self.grid_columnconfigure(0, weight=1)

        # --- 1. satır: @kullanıcı + etiketler + Aç
        ust = ctk.CTkFrame(self, fg_color="transparent", height=26)
        ust.grid(row=0, column=0, sticky="ew", padx=(78, 8), pady=(9, 0))
        ust.grid_propagate(False)

        ctk.CTkLabel(ust, text=f"@{p.kullanici}", text_color=METIN, height=24,
                     font=ctk.CTkFont(size=14, weight="bold")).pack(side="left")

        if p.gizli:
            ctk.CTkLabel(ust, text=" GİZLİ ", fg_color="#3a2f10", text_color=SARI,
                         corner_radius=4, font=ctk.CTkFont(size=9, weight="bold"),
                         height=18).pack(side="left", padx=(8, 0))
        elif p.dogrulandi:
            ctk.CTkLabel(ust, text=" DOĞRULANDI ", fg_color="#0e2f26", text_color=YESIL,
                         corner_radius=4, font=ctk.CTkFont(size=9, weight="bold"),
                         height=18).pack(side="left", padx=(8, 0))

        # Aç butonu en sağda
        ctk.CTkButton(ust, text="Aç ↗", width=54, height=24, corner_radius=6,
                      fg_color="#22222a", hover_color=renk, text_color=METIN2,
                      border_width=1, border_color=BORDER_HI,
                      font=ctk.CTkFont(size=10, weight="bold"),
                      command=lambda u=p.url: _ac(u)).pack(side="right")

        g_renk = {"yüksek": YESIL, "orta": SARI, "düşük": GRI_K}[guven]
        g_fg = {"yüksek": "#0e2f26", "orta": "#3a2f10", "düşük": "#1a1a20"}[guven]
        # aidiyet puanı varsa onu göster (gürültü filtresi), yoksa eski güven etiketi
        _aid = getattr(p, "_aid", None)
        if _aid and _aid.get("puan") is not None:
            _p = _aid["puan"]
            _gr = _aid["grup"]
            _r = {"yüksek": YESIL, "orta": SARI, "düşük": GRI_K}[_gr]
            _f = {"yüksek": "#0e2f26", "orta": "#3a2f10", "düşük": "#1a1a20"}[_gr]
            _etiket = ctk.CTkLabel(ust, text=f" {_p}% ", fg_color=_f, text_color=_r,
                                   corner_radius=4, font=ctk.CTkFont(size=9, weight="bold"),
                                   height=18)
            _etiket.pack(side="right", padx=(0, 8))
            # fareyle üzerine gelince gerekçe
            try:
                _ipucu = "\n".join("• " + x for x in _aid.get("neden", [])[:6])
                _etiket.bind("<Enter>", lambda e, t=_ipucu: self._ipucu_goster(e, t))
                _etiket.bind("<Leave>", lambda e: self._ipucu_gizle())
            except Exception:
                pass
        else:
            ctk.CTkLabel(ust, text=f" {guven.upper()} ", fg_color=g_fg, text_color=g_renk,
                         corner_radius=4, font=ctk.CTkFont(size=9, weight="bold"),
                         height=18).pack(side="right", padx=(0, 8))

        # --- 2. satır: görünen ad + sayılar aynı hizada
        alt = ctk.CTkFrame(self, fg_color="transparent", height=22)
        alt.grid(row=1, column=0, sticky="ew", padx=(78, 8), pady=(1, 0))
        alt.grid_propagate(False)

        if p.baslik:
            bas = re.sub(r"\s*[•|]\s*Instagram.*$", "", p.baslik).strip()
            bas = re.sub(r"\s*-\s*Facebook.*$", "", bas).strip()
            if bas:
                ctk.CTkLabel(alt, text=bas[:44], text_color=METIN2, height=20,
                             font=ctk.CTkFont(size=11), anchor="w").pack(side="left")

        if p.takipci or p.takip or p.gonderi:
            sf = ctk.CTkFrame(alt, fg_color="transparent", height=20)
            sf.pack(side="right")
            parcalar = [(p.takipci, "takipçi", TURKUAZ),
                        (p.takip, "takip", MOR),
                        (p.gonderi, "gönderi", VURGU)]
            parcalar = [x for x in parcalar if x[0]]
            for i, (deger, etiket, rk) in enumerate(parcalar):
                if i:
                    ctk.CTkLabel(sf, text="·", text_color=GRI_K, height=18,
                                 font=ctk.CTkFont(size=10)).pack(side="left", padx=5)
                ctk.CTkLabel(sf, text=deger, text_color=rk, height=18,
                             font=ctk.CTkFont(size=11, weight="bold")).pack(side="left")
                ctk.CTkLabel(sf, text=f" {etiket}", text_color=GRI, height=18,
                             font=ctk.CTkFont(size=10)).pack(side="left")

        # --- 3. satır: bio (varsa)
        if p.bio and "Bu profil gizli" not in p.bio:
            # wraplength sabit olursa pencere daralınca metin karttan taşar;
            # kart genişliğine bağla (min 300, padding payı 100).
            bio = ctk.CTkLabel(self, text=p.bio[:110], text_color=GRI, height=17,
                               font=ctk.CTkFont(size=10), anchor="w",
                               wraplength=max(300, self.winfo_width() - 100),
                               justify="left")
            bio.grid(row=2, column=0, sticky="w", padx=(78, 8), pady=(1, 9))
        else:
            ctk.CTkFrame(self, height=9, fg_color="transparent").grid(
                row=2, column=0, sticky="ew")


# ---------------------------------------------------------------- uygulama
class Uygulama(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Kişi Ara")
        self.geometry("1120x780")
        self.minsize(900, 620)
        self.configure(fg_color=VOID)

        self.profiller: list[Profil] = []
        self.sonuc_rapor: Rapor | None = None
        self.kuyruk: queue.Queue = queue.Queue()
        self.calisiyor = False

        self._baslik()
        self._arama_alani()
        self._filtreler()
        self._sonuc_alani()
        self._durum_cubugu()

        self.after(100, self._kuyruk_islet)
        self.bind("<Return>", lambda e: self.arama_baslat())
        # Esc programı KAPATMAZ — arama sürerken yanlışlıkla basmak işi kaybettirir.
        self.bind("<Escape>", lambda e: self._esc())

    # ------------------------------------------------------------ üst bar
    def _baslik(self):
        bar = ctk.CTkFrame(self, fg_color=SURFACE, height=62, corner_radius=0)
        bar.pack(fill="x")
        bar.pack_propagate(False)

        ic = ctk.CTkFrame(bar, fg_color="transparent")
        ic.pack(fill="both", expand=True, padx=24)

        # sol: nokta + başlık
        sol = ctk.CTkFrame(ic, fg_color="transparent")
        sol.pack(side="left", pady=14)

        ctk.CTkLabel(sol, text="●", text_color=VURGU,
                     font=ctk.CTkFont(size=16)).pack(side="left", padx=(0, 10))
        ctk.CTkLabel(sol, text="KİŞİ ARA", text_color=METIN,
                     font=ctk.CTkFont(size=17, weight="bold")).pack(side="left")
        ctk.CTkLabel(sol, text="açık kaynak istihbarat", text_color=GRI,
                     font=ctk.CTkFont(size=11)).pack(side="left", padx=(12, 0), pady=(3, 0))

        # sağ: platform logoları (ne tarıyoruz göstergesi)
        sag = ctk.CTkFrame(ic, fg_color="transparent")
        sag.pack(side="right", pady=14)
        for pf in ONE_CIKANLAR:
            lg = logo(pf, 24)
            if lg:
                ctk.CTkLabel(sag, image=lg, text="").pack(side="left", padx=4)

    # ------------------------------------------------------------ arama
    def _arama_alani(self):
        f = ctk.CTkFrame(self, fg_color="transparent")
        f.pack(fill="x", padx=24, pady=(18, 0))

        self.isim = ctk.CTkEntry(
            f, placeholder_text="İsim Soyisim", height=48, corner_radius=10,
            fg_color=CARD, border_color=BORDER, border_width=1,
            text_color=METIN, placeholder_text_color=GRI_K,
            font=ctk.CTkFont(size=15))
        self.isim.pack(side="left", fill="x", expand=True)

        self.sehir = ctk.CTkEntry(
            f, placeholder_text="Şehir", width=130, height=48, corner_radius=10,
            fg_color=CARD, border_color=BORDER, border_width=1,
            text_color=METIN, placeholder_text_color=GRI_K,
            font=ctk.CTkFont(size=13))
        self.sehir.pack(side="left", padx=(10, 0))

        # numara kutusu — ya isim ya numara girilir, ikisi birden değil
        self.tel = ctk.CTkEntry(
            f, placeholder_text="…veya numara", width=170, height=48, corner_radius=10,
            fg_color=CARD, border_color=BORDER, border_width=1,
            text_color=METIN, placeholder_text_color=GRI_K,
            font=ctk.CTkFont(size=13))
        self.tel.pack(side="left", padx=(10, 0))
        # numara kutusuna yazınca isim alanı pasifleşir (karışıklık olmasın)
        self.tel.bind("<KeyRelease>", self._numara_modu)

        self.ara_btn = ctk.CTkButton(
            f, text="ARA", width=110, height=48, corner_radius=10,
            fg_color=VURGU, hover_color=VURGU_HI, text_color="#0a0a0a",
            font=ctk.CTkFont(size=14, weight="bold"), command=self.arama_baslat)
        self.ara_btn.pack(side="left", padx=(10, 0))

        # ince turuncu çizgi (vurgu)
        ctk.CTkFrame(self, height=2, fg_color=VURGU, corner_radius=1).pack(
            fill="x", padx=24, pady=(14, 0))

    def _numara_modu(self, _e=None):
        """Numara girildiyse isim alanını soluk göster (hangi modda olduğu belli olsun)."""
        var = self.tel.get().strip()
        if var:
            self.isim.configure(placeholder_text="numara modu — isim kullanılmaz")
        else:
            self.isim.configure(placeholder_text="İsim Soyisim")

    # ------------------------------------------------------------ numara
    def _numara_ara(self, tel: str):
        """Numara modu: yerel çözümleme + sosyal + web taraması."""
        from numara import tara as numara_tara

        # ÖNEMLİ: _sifirla() calisiyor=False yapar → önce çağır, sonra bayrağı kur.
        self._sifirla()
        self._bos_ekran()
        self.calisiyor = True
        self.ara_btn.configure(state="disabled", text="…")
        self.durum.configure(text=f"{tel} çözümleniyor…", text_color=SARI)
        self.ilerleme.configure(mode="indeterminate")
        self.ilerleme.start()

        def isci():
            try:
                rapor = numara_tara(tel, web=True)
                self.kuyruk.put(("numara", rapor))
            except Exception as e:
                self.kuyruk.put(("hata", f"{type(e).__name__}: {e}"))

        threading.Thread(target=isci, daemon=True).start()

    def _numara_goster(self, rapor: dict):
        """Numara sonuçlarını kart olarak göster."""
        yerel = rapor.get("yerel", {})
        # DİKKAT: _sifirla() burada çağrılmaz — ekranı _numara_ara temizledi.
        # _sifirla() calisiyor=False yapar ve ilerleme çubuğunu sıfırlar; bunu
        # yapmak için aşağıda elle ayarlıyoruz. Kaydırma alanındaki artık
        # çerçeveler (boş ekran kalıntısı) de temizlenmeli.
        for w in self.kaydir.winfo_children():
            w.destroy()
        self.calisiyor = False
        self.ara_btn.configure(state="normal", text="ARA")
        self.ilerleme.stop()
        self.ilerleme.configure(mode="determinate")
        self.ilerleme.set(1)

        if not yerel.get("gecerli"):
            self.durum.configure(text="Geçersiz numara — ülke kodu ve uzunluğu kontrol et.",
                                 text_color=KIRMIZI)
            return

        # --- çözümleme kartı
        ust = ctk.CTkFrame(self.kaydir, fg_color=CARD, corner_radius=10,
                           border_width=1, border_color=BORDER)
        ust.pack(fill="x", padx=6, pady=(6, 4))
        ic = ctk.CTkFrame(ust, fg_color="transparent")
        ic.pack(fill="x", padx=16, pady=12)

        ctk.CTkLabel(ic, text=yerel["uluslararasi"], text_color=METIN,
                     font=ctk.CTkFont(size=19, weight="bold")).pack(anchor="w")
        parcalar = [x for x in (yerel["operator"], yerel["bolge"], yerel["tip"]) if x]
        ctk.CTkLabel(ic, text="  ·  ".join(parcalar) or "operatör bilgisi yok",
                     text_color=VURGU, font=ctk.CTkFont(size=12, weight="bold")
                     ).pack(anchor="w", pady=(2, 0))
        ctk.CTkLabel(ic, text="biçimler: " + "  |  ".join(rapor.get("bicimler", [])[:3]),
                     text_color=GRI_K, font=ctk.CTkFont(size=9)).pack(anchor="w", pady=(4, 0))

        # --- sosyal kanallar
        sos = rapor.get("sosyal", [])
        if sos:
            ctk.CTkLabel(self.kaydir, text="SOSYAL KANALLAR", text_color=GRI_K,
                         font=ctk.CTkFont(size=9, weight="bold")
                         ).pack(anchor="w", padx=12, pady=(12, 2))
        for s in sos:
            k = ctk.CTkFrame(self.kaydir, fg_color=CARD, corner_radius=8,
                             border_width=1, border_color=BORDER)
            k.pack(fill="x", padx=6, pady=2)
            i2 = ctk.CTkFrame(k, fg_color="transparent")
            i2.pack(fill="x", padx=14, pady=8)
            ctk.CTkLabel(i2, text=s["kanal"].capitalize(), text_color=METIN,
                         font=ctk.CTkFont(size=12, weight="bold"), width=90,
                         anchor="w").pack(side="left")
            renk = {"VAR": YESIL, "YOK": GRI, "BELIRSIZ": SARI, "HATA": KIRMIZI}.get(s["durum"], GRI)
            ctk.CTkLabel(i2, text=s["durum"], text_color=renk,
                         font=ctk.CTkFont(size=10, weight="bold"), width=90,
                         anchor="w").pack(side="left")
            ctk.CTkLabel(i2, text=s["not"][:60], text_color=GRI_K,
                         font=ctk.CTkFont(size=9), anchor="w").pack(side="left", padx=(8, 0))

        # --- web sonuçları
        web = rapor.get("web", [])
        if web:
            ctk.CTkLabel(self.kaydir, text="WEB SONUÇLARI", text_color=GRI_K,
                         font=ctk.CTkFont(size=9, weight="bold")
                         ).pack(anchor="w", padx=12, pady=(12, 2))
            for w in web:
                k = ctk.CTkFrame(self.kaydir, fg_color=CARD, corner_radius=8,
                                 border_width=1, border_color=BORDER)
                k.pack(fill="x", padx=6, pady=2)
                i3 = ctk.CTkFrame(k, fg_color="transparent")
                i3.pack(fill="x", padx=14, pady=8)
                ctk.CTkLabel(i3, text=w["baslik"][:80], text_color=METIN,
                             font=ctk.CTkFont(size=11, weight="bold"), anchor="w"
                             ).pack(anchor="w")
                ctk.CTkLabel(i3, text=w["url"][:80], text_color=TURKUAZ,
                             font=ctk.CTkFont(size=9), anchor="w").pack(anchor="w")
                ctk.CTkButton(i3, text="Aç ↗", width=50, height=20, corner_radius=5,
                              fg_color="#22222a", hover_color=BORDER_HI,
                              text_color=METIN2, font=ctk.CTkFont(size=9),
                              command=lambda u=w["url"]: _ac(u)
                              ).pack(anchor="w", pady=(4, 0))
        else:
            ctk.CTkLabel(self.kaydir,
                         text="Web'de numara geçen sonuç bulunamadı.\n"
                              "Arama motorları numara sorgusunda güvenilir değil "
                              "(ayrıntı için numara.py açıklamasına bak).",
                         text_color=GRI_K, font=ctk.CTkFont(size=10), justify="left"
                         ).pack(anchor="w", padx=12, pady=(12, 0))

        # --- dürüstlük notu
        ctk.CTkLabel(self.kaydir,
                     text="Ters arama (isim bulma) servisleri: Truecaller/Sync.me/Epieos/"
                          "NumLookup — hepsi giriş duvarı veya 403 veriyor, kullanılmadı.",
                     text_color=GRI_K, font=ctk.CTkFont(size=9), wraplength=900,
                     justify="left").pack(anchor="w", padx=12, pady=(14, 8))

        n_web = len(web)
        self.durum.configure(
            text=f"{yerel['operator'] or 'operatör ?'} · {yerel['tip'] or '?'} · "
                 f"{n_web} web sonucu",
            text_color=YESIL)
        self.csv_btn.configure(state="disabled")

    # ------------------------------------------------------------ filtre
    def _filtreler(self):
        f = ctk.CTkFrame(self, fg_color="transparent")
        f.pack(fill="x", padx=24, pady=(14, 0))

        def opt(values, w, cmd):
            return ctk.CTkOptionMenu(
                f, values=values, width=w, height=34, corner_radius=8,
                fg_color=CARD, button_color=BORDER, button_hover_color=BORDER_HI,
                text_color=METIN2, dropdown_fg_color=SURFACE,
                dropdown_hover_color=CARD_HOVER, dropdown_text_color=METIN2,
                font=ctk.CTkFont(size=11), dropdown_font=ctk.CTkFont(size=11),
                command=cmd)

        # Filtre listesi PLATFORM_RENK'ten ÜRETİLİR — elle yazılırsa yeni platform
        # (telegram, youtube, soundcloud…) sonuçlarda çıkar ama filtrede bulunmaz.
        _AD = {"x": "X", "eksisozluk": "Ekşi Sözlük", "donanimhaber": "DonanımHaber",
               "github": "GitHub", "tiktok": "TikTok", "youtube": "YouTube",
               "linkedin": "LinkedIn", "instagram": "Instagram",
               "facebook": "Facebook", "telegram": "Telegram", "steam": "Steam",
               "dribbble": "Dribbble", "soundcloud": "SoundCloud",
               "aboutme": "About.me", "goodreads": "Goodreads",
               "patreon": "Patreon", "replit": "Replit", "wattpad": "Wattpad"}
        _platformlar = ["Tüm platformlar"] + [
            _AD.get(k, k.capitalize()) for k in PLATFORM_RENK]
        self.f_platform = opt(_platformlar, 150, lambda _: self.liste_yenile())
        self.f_platform.pack(side="left")

        self.f_durum = opt(["Tüm profiller", "Sadece gizli", "Sadece açık"],
                           140, lambda _: self.liste_yenile())
        self.f_durum.pack(side="left", padx=(8, 0))

        self.f_guven = opt(["Tüm güven", "Yüksek + orta", "Sadece yüksek"],
                           140, lambda _: self.liste_yenile())
        self.f_guven.pack(side="left", padx=(8, 0))

        self.csv_btn = ctk.CTkButton(
            f, text="CSV", width=74, height=34, corner_radius=8,
            fg_color=CARD, hover_color=CARD_HOVER, text_color=METIN2,
            border_width=1, border_color=BORDER,
            font=ctk.CTkFont(size=11), state="disabled", command=self.csv_kaydet)
        self.csv_btn.pack(side="right")

    # ------------------------------------------------------------ sonuçlar
    def _sonuc_alani(self):
        self.kaydir = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.kaydir.pack(fill="both", expand=True, padx=20, pady=(12, 0))
        self._bos_ekran()

    def _bos_ekran(self):
        for w in self.kaydir.winfo_children():
            w.destroy()
        f = ctk.CTkFrame(self.kaydir, fg_color="transparent")
        f.pack(pady=90)

        # platform ikonları büyük
        row = ctk.CTkFrame(f, fg_color="transparent")
        row.pack(pady=(0, 26))
        for pf in ONE_CIKANLAR:
            lg = logo(pf, 44)
            if lg:
                ctk.CTkLabel(row, image=lg, text="").pack(side="left", padx=11)

        ctk.CTkLabel(f, text="Aramaya hazır", text_color=METIN2,
                     font=ctk.CTkFont(size=17, weight="bold")).pack()
        ctk.CTkLabel(f, text="İsim gir, ARA'ya bas veya Enter'a bas.",
                     text_color=GRI_K, font=ctk.CTkFont(size=12)).pack(pady=(7, 0))
        ctk.CTkLabel(f, text="Gizli profiller de listelenir.",
                     text_color=GRI_K, font=ctk.CTkFont(size=11)).pack(pady=(3, 0))

    # ------------------------------------------------------------ durum
    def _durum_cubugu(self):
        bar = ctk.CTkFrame(self, fg_color=SURFACE, height=34, corner_radius=0)
        bar.pack(fill="x", side="bottom")
        bar.pack_propagate(False)

        self.durum = ctk.CTkLabel(bar, text="Hazır", text_color=GRI,
                                  font=ctk.CTkFont(size=11), anchor="w")
        self.durum.pack(side="left", padx=24, pady=7)

        self.ilerleme = ctk.CTkProgressBar(bar, width=200, height=5, corner_radius=3,
                                           progress_color=VURGU, fg_color=BORDER)
        self.ilerleme.pack(side="right", padx=24)
        self.ilerleme.set(0)

    # ------------------------------------------------------------ arama
    def _ipucu_goster(self, olay, metin):
        """Basit tooltip — aidiyet puanının gerekçesini gösterir."""
        try:
            self._ipucu_gizle()
            x = olay.widget.winfo_rootx() - self.winfo_rootx()
            y = olay.widget.winfo_rooty() - self.winfo_rooty() + 22
            self._ipucu = ctk.CTkLabel(self, text=metin, justify="left",
                                       fg_color="#14141c", text_color="#d8d8e0",
                                       corner_radius=6, font=ctk.CTkFont(size=10),
                                       padx=10, pady=7)
            self._ipucu.place(x=min(x, self.winfo_width() - 320), y=y)
            self._ipucu.lift()
        except Exception:
            pass

    def _ipucu_gizle(self):
        try:
            if getattr(self, "_ipucu", None) is not None:
                self._ipucu.destroy()
                self._ipucu = None
        except Exception:
            pass

    def _esc(self):
        """Esc: sadece odağı temizler. Programı kapatmaz (yanlışlıkla basma riski)."""
        try:
            self.focus_set()
        except Exception:
            pass

    def arama_baslat(self):
        # KİLİT ERKEN KURULMALI: bayrak aşağıda kurulursa, Enter'a iki kez
        # basıldığında (veya buton henüz disabled olmadan tıklandığında) iki
        # thread birden başlar; ikisi de aynı kaydırma alanına kart basar ve
        # sonuçlar çift görünür.
        if self.calisiyor:
            return
        # numara modu: numara kutusu doluysa isim araması yapılmaz
        tel = self.tel.get().strip()
        if tel:
            self.calisiyor = True
            try:
                self._numara_ara(tel)
            except Exception:
                self.calisiyor = False
                raise
            return

        isim = self.isim.get().strip()
        if len(isim) < 3:
            self.durum.configure(text="En az 3 karakter gir.", text_color=KIRMIZI)
            return

        self.calisiyor = True
        self.ara_btn.configure(state="disabled", text="…")
        self.durum.configure(text=f"'{isim}' taranıyor", text_color=SARI)
        self._bos_ekran()
        self.ilerleme.configure(mode="indeterminate")
        self.ilerleme.start()

        sehir = self.sehir.get().strip() or None

        def isci():
            try:
                rapor = topla(isim, sehir)
                # 2. aşama: kullanıcı adı varyantlarını sitelerde doğrula
                try:
                    from sitekontrol import tara, guvenilir_aday
                    # Sadece DAR adaylar (tam ad+soyad içerenler) — "anilb", "abaser"
                    # gibi kısa/jenerik adlar başka insanlara ait olur, doğrulama
                    # listesine alınmaz.
                    adaylar = [p.kullanici for p in rapor.profiller
                               if guvenilir_aday(p.kullanici, isim)][:6]
                    if adaylar:
                        self.kuyruk.put(("asama",
                            f"{len(adaylar)} kullanıcı adı sitelerde doğrulanıyor…"))
                        dogru = tara(adaylar)
                        mevcut = {(p.tur, p.kullanici) for p in rapor.profiller}
                        eklenen = 0
                        for d in dogru:
                            if d["durum"] != "VAR":
                                continue
                            if (d["site"], d["kullanici"]) in mevcut:
                                continue
                            rapor.profiller.append(Profil(
                                tur=d["site"], kullanici=d["kullanici"],
                                url=d["url"], baslik=f"{isim} ({d['site']})",
                                gizli=False, dogrulandi=True))
                            eklenen += 1
                        rapor.dogrulama_ozet = (
                            f"{eklenen} yeni hesap sitede doğrulandı"
                            if eklenen else "sitede ek hesap doğrulanmadı")
                except Exception as e:
                    rapor.dogrulama_ozet = f"site doğrulama atlandı ({type(e).__name__})"

                # 3. aşama: Instagram'da var olmayan profilleri PARALEL ele.
                # Önizleme UA'sı hesap yoksa <title>Instagram</title> döner (foto da yok).
                try:
                    from foto import ig_toplu_kontrol
                    igler = [p for p in rapor.profiller if p.tur == "instagram"][:24]
                    if igler:
                        self.kuyruk.put(("asama",
                            f"{len(igler)} Instagram hesabı kontrol ediliyor…"))
                        olu = ig_toplu_kontrol([p.kullanici for p in igler])
                        if olu:
                            rapor.profiller = [p for p in rapor.profiller
                                               if not (p.tur == "instagram"
                                                       and p.kullanici in olu)]
                            rapor.dogrulama_ozet += f" · {len(olu)} ölü Instagram elendi"
                except Exception:
                    pass

                # 4. aşama: profil fotoğraflarını PARALEL indir (kart çizimi bekletmesin)
                try:
                    from foto import toplu_cek
                    self.kuyruk.put(("asama", "profil fotoğrafları çekiliyor…"))
                    ciftler = [(p.url, p.url) for p in rapor.profiller[:60]]
                    toplu_cek(ciftler, (40, 40), isci_sayisi=8)
                    # önbellek sınırsız büyümesin (30 gün / 2000 dosya)
                    from foto import onbellek_temizle
                    onbellek_temizle()
                except Exception:
                    pass
                self.kuyruk.put(("bitti", rapor))
            except Exception as e:
                self.kuyruk.put(("hata", str(e)))

        threading.Thread(target=isci, daemon=True).start()

    def _kuyruk_islet(self):
        try:
            while True:
                tur, veri = self.kuyruk.get_nowait()
                if tur == "bitti":
                    self._tamam(veri)
                elif tur == "numara":
                    self._numara_goster(veri)
                elif tur == "asama":
                    self.durum.configure(text=veri, text_color=SARI)
                elif tur == "hata":
                    self.durum.configure(text=f"Hata: {veri[:80]}", text_color=KIRMIZI)
                    self._sifirla()
        except queue.Empty:
            pass
        self.after(120, self._kuyruk_islet)

    def _sifirla(self):
        self.calisiyor = False
        self.ara_btn.configure(state="normal", text="ARA")
        self.ilerleme.stop()
        self.ilerleme.configure(mode="determinate")
        self.ilerleme.set(0)

    def _tamam(self, rapor: Rapor):
        self.sonuc_rapor = rapor
        self.profiller = rapor.profiller
        self._sifirla()
        n = len(self.profiller)
        dogrulanan = sum(1 for p in self.profiller if p.dogrulandi)
        ozet = getattr(rapor, "dogrulama_ozet", "")
        if n and dogrulanan:
            metin = f"{n} profil bulundu · {dogrulanan} tanesi sitede doğrulandı"
            self.durum.configure(text=metin, text_color=YESIL)
        elif n:
            self.durum.configure(text=f"{n} profil bulundu", text_color=YESIL)
        elif ozet:
            self.durum.configure(text=f"Hiç profil bulunamadı · {ozet}", text_color=SARI)
        else:
            self.durum.configure(text="Hiç profil bulunamadı", text_color=SARI)

        # "kontrol edilemeyen siteler" notu — kullanıcı neden bazı sitelerin
        # sonuç vermediğini bilsin (hesap yok sanmasın)
        try:
            from sitekurallari import ENGELLI_SITELER
            if hasattr(self, "engel_notu") and self.engel_notu:
                self.engel_notu.destroy()
            self.engel_notu = ctk.CTkLabel(
                self, text=f"{len(ENGELLI_SITELER)} site kontrol edilemedi "
                           f"(bot koruması/giriş duvarı): "
                           f"{', '.join(list(ENGELLI_SITELER)[:5])}…",
                text_color=GRI_K, font=ctk.CTkFont(size=9), anchor="w")
            self.engel_notu.pack(fill="x", padx=22, pady=(0, 4))
        except Exception:
            pass
        self.csv_btn.configure(state="normal" if n else "disabled")
        self.liste_yenile()

    # ------------------------------------------------------------ liste
    def liste_yenile(self):
        for w in self.kaydir.winfo_children():
            w.destroy()
        if not self.profiller:
            self._bos_ekran()
            return

        plat = self.f_platform.get().lower()
        dur = self.f_durum.get()
        gv = self.f_guven.get()
        isim = self.sonuc_rapor.isim if self.sonuc_rapor else ""

        # menü metni → iç platform adı. Türkçe karakter + nokta yüzünden birebir
        # eşleşmez ("Ekşi Sözlük" ≠ "eksisozluk", "About.me" ≠ "aboutme");
        # karşılaştırmayı sadeleştirerek yap.
        def _sad(s):
            for a, b in (("ı", "i"), ("ş", "s"), ("ğ", "g"), ("ü", "u"),
                         ("ö", "o"), ("ç", "c"), (" ", ""), (".", ""), ("-", "")):
                s = s.replace(a, b)
            return s.lower()

        if plat != "tüm platformlar":
            _hedef = _sad(plat)
            plat = next((k for k in PLATFORM_RENK if _sad(k) == _hedef), plat)

        gorunen = []
        for p in self.profiller:
            guven, skor = guven_hesapla(p, isim)
            if plat != "tüm platformlar" and p.tur != plat:
                continue
            if dur == "Sadece gizli" and not p.gizli:
                continue
            if dur == "Sadece açık" and p.gizli:
                continue
            if gv == "Yüksek + orta" and guven == "düşük":
                continue
            if gv == "Sadece yüksek" and guven != "yüksek":
                continue
            gorunen.append((skor, guven, p))

        # Aidiyet puanı: aynı isimli YANLIŞ kişileri alta indirir.
        # guven_hesapla sadece isim eşleşmesine bakar; gürültü filtresi
        # başlık yapısı, bot/boş hesap, şehir bağlamı sinyallerini ekler.
        try:
            from gurultu import aidiyet as _aid
            for _s, _g, _p in gorunen:
                _p._aid = _aid(_p, isim, self.sehir.get().strip() or None)
        except Exception:
            for _s, _g, _p in gorunen:
                _p._aid = {"puan": 50, "grup": "orta", "neden": []}
        gorunen.sort(key=lambda x: (-x[2]._aid["puan"], -x[0], x[2].tur))

        if not gorunen:
            ctk.CTkLabel(self.kaydir, text="Bu filtreyle eşleşen profil yok.",
                         text_color=GRI_K, font=ctk.CTkFont(size=13)).pack(pady=80)
            return

        for skor, guven, p in gorunen:
            ProfilKarti(self.kaydir, p, guven, skor).pack(fill="x", pady=6, padx=6)

        # durum etiketi: doğrulanmış hesap sayısını koru, filtre bilgisini ekle
        dogrulanan = sum(1 for p in self.profiller if p.dogrulandi)
        parcalar = [f"{len(gorunen)} / {len(self.profiller)} profil"]
        if dogrulanan:
            parcalar.append(f"{dogrulanan} sitede doğrulandı")
        self.durum.configure(text=" · ".join(parcalar), text_color=GRI)

    # ------------------------------------------------------------ csv
    def csv_kaydet(self):
        if not self.profiller:
            return
        isim = self.sonuc_rapor.isim if self.sonuc_rapor else "sonuc"
        yol = filedialog.asksaveasfilename(
            defaultextension=".csv",
            initialfile=f"{isim.replace(' ', '_')}.csv",
            filetypes=[("CSV", "*.csv")])
        if not yol:
            return
        with open(yol, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["platform", "kullanici", "gizli", "guven", "takipci",
                        "takip", "gonderi", "bio", "url"])
            for p in self.profiller:
                guven, _ = guven_hesapla(p, isim)
                # csv_hucre: '=' '+' '-' '@' ile başlayan hücreye tırnak ekler
                # (Excel formül injection), kontrol karakterlerini temizler
                w.writerow([csv_hucre(x) for x in (
                    p.tur, p.kullanici, "gizli" if p.gizli else "açık",
                    guven, p.takipci, p.takip, p.gonderi,
                    p.bio or "", p.url)])
        self.durum.configure(text=f"Kaydedildi: {os.path.basename(yol)}", text_color=YESIL)


def _ac(url: str):
    """URL'yi varsayılan tarayıcıda aç — YALNIZCA http/https.

    Arama motoru snippet'inden gelen URL güvenilmez; `file:///...exe`
    veya `javascript:` seması yerel kod çalıştırabilir. guvenli_url()
    şema beyaz listesi uygular.
    """
    u = guvenli_url(url)
    if not u:
        return
    webbrowser.open(u)


def main():
    Uygulama().mainloop()


if __name__ == "__main__":
    main()
