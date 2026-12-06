# -*- coding: utf-8 -*-
"""Site tespit kuralları — "bulundu / bulunamadı / engellendi" ayrımı.

WhatsMyName modeli (https://github.com/WebBreacher/WhatsMyName):
  Her site için hesap VARSA görünen ve YOKSA görünen ayrı işaretler tanımlanır.
  Sadece HTTP 200'e bakmak yanlış pozitif üretir — birçok site olmayan profil
  için de 200 döner (reddit, steam gibi).

Kurallar gerçek "var" + gerçek "yok" kullanıcı çiftiyle test edilerek
yazılmıştır (bkz. kurultest.py). Site tasarımı değişince bozulabilir.
"""
from dataclasses import dataclass, field


@dataclass
class Kural:
    ad: str
    url: str                    # {kullanici} yer tutucu
    yok_isaret: list[str] = field(default_factory=list)   # sayfada görünürse → hesap YOK
    var_isaret: str | None = None   # görünürse → hesap VAR (yok_isaret yoksa)
    kategori: str = "genel"
    yonlendirme_yok: str | None = None  # bu URL'ye yönlenirse hesap YOK
    dogrulandi: bool = False            # gerçek var/yok çiftiyle test edildi mi


# ---------------------------------------------------------------- kurallar
# DOĞRULANMIŞ: 404 dönenler (en güvenilir)
KURALLAR: list[Kural] = [
    Kural("github", "https://github.com/{kullanici}",
          yok_isaret=["not found"], kategori="kod", dogrulandi=True),

    Kural("dribbble", "https://dribbble.com/{kullanici}",
          yok_isaret=["page you were looking for doesn't exist"],
          kategori="portfolyo", dogrulandi=True),

    Kural("soundcloud", "https://soundcloud.com/{kullanici}",
          yok_isaret=[], kategori="muzik", dogrulandi=True),

    Kural("aboutme", "https://about.me/{kullanici}",
          yok_isaret=[], kategori="profil", dogrulandi=True),

    Kural("goodreads", "https://www.goodreads.com/{kullanici}",
          yok_isaret=[], kategori="kitap", dogrulandi=True),

    Kural("patreon", "https://www.patreon.com/{kullanici}",
          yok_isaret=[], kategori="destek", dogrulandi=True),

    Kural("replit", "https://replit.com/@{kullanici}",
          yok_isaret=[], kategori="kod", dogrulandi=True),

    Kural("wattpad", "https://www.wattpad.com/user/{kullanici}",
          yok_isaret=[], kategori="yazi", dogrulandi=True),

    # ---- doğrulanmış: 200 ama ayırt edici metin var ----
    Kural("steam", "https://steamcommunity.com/id/{kullanici}",
          yok_isaret=["İşleminiz sırasında bir hata meydana geldi",
                      "The specified profile could not be found",
                      "Steam Topluluğu :: Hata"],
          kategori="oyun", dogrulandi=True),

    # ---- TR siteleri ----
    Kural("eksisozluk", "https://eksisozluk.com/biri/{kullanici}",
          yok_isaret=["böyle bir yazar yok"], kategori="forum", dogrulandi=True),

    Kural("donanimhaber", "https://www.donanimhaber.com/profil/{kullanici}",
          yok_isaret=["sayfa bulunamadı"], kategori="forum", dogrulandi=True),

    # ---- yönlendirme ile "yok" anlaşılan ----
    # NOT: gitlab Cloudflare arkasında; bazen giriş sayfasına yönlendiriyor
    # bazen "just a moment" veriyor → güvenilmez, engelli listesine taşındı.
]

# ENGEL DUVARI: düz HTTP ile kontrol edilemez (403 / Cloudflare / SPA kabuğu).
# Taramada kullanılmaz; kullanıcıya "kontrol edilemedi" olarak gösterilir.
ENGELLI_SITELER: dict[str, str] = {
    "gitlab": "Cloudflare + giriş yönlendirmesi",
    "behance": "403 (bot koruması)",
    "letterboxd": "403 (bot koruması)",
    "codeforces": "403 (bot koruması)",
    "producthunt": "403 (bot koruması)",
    "deviantart": "403 (bot koruması)",
    "pinterest": "Cloudflare JS duvarı",
    "reddit": "SPA kabuğu — var/yok aynı boyut",
    "twitch": "SPA kabuğu — var/yok aynı boyut",
    "spotify": "SPA kabuğu — var/yok aynı boyut",
    "vimeo": "SPA kabuğu — ikisi de 404",
    "lastfm": "SPA kabuğu — var/yok aynı boyut",
    "kaggle": "SPA kabuğu — ikisi de 404",
    "medium": "JS ile üretilen sayfa",
    "hackernews": "HTTP 419 (rate limit)",
}

# engel göstergeleri — sadece GERÇEK engel sayfası imzaları.
# "captcha" gibi genel kelimeler normal sayfalarda da geçer, kullanılmaz.
ENGEL_GOSTERGE = [
    "just a moment...",
    "checking your browser before accessing",
    "enable javascript and cookies to continue",
    "unusual traffic from your computer",
    "verifying you are human",
    "are you a robot",
    "access denied | ",
]

# ---------------------------------------------------------------- sonuç
VAR = "VAR"
YOK = "YOK"
ENGELLENDI = "ENGELLENDI"
BELIRSIZ = "BELIRSIZ"
HATA = "HATA"

DURUM_ETIKET = {
    VAR: "var",
    YOK: "yok",
    ENGELLENDI: "engellendi",
    BELIRSIZ: "belirsiz",
    HATA: "hata",
}


def kontrol(kural: Kural, kullanici: str, oturum) -> tuple[str, str]:
    """Tek site kontrolü. (durum, detay) döndürür."""
    url = kural.url.replace("{kullanici}", kullanici)
    try:
        r = oturum.get(url, timeout=15, allow_redirects=True)
    except Exception as e:
        return HATA, type(e).__name__

    kod = r.status_code
    metin = (r.text or "").lower()

    # 1) engel duvarı
    for g in ENGEL_GOSTERGE:
        if g in metin:
            return ENGELLENDI, g

    # 2) yönlendirme ile "yok"
    if kural.yonlendirme_yok and kural.yonlendirme_yok in str(r.url):
        return YOK, f"yönlendirme → {kural.yonlendirme_yok}"

    # 3) "yok" işareti
    for isaret in kural.yok_isaret:
        if isaret.lower() in metin:
            return YOK, isaret

    # 4) HTTP 404
    if kod == 404:
        return YOK, "HTTP 404"

    # 5) "var" işareti
    if kural.var_isaret and kural.var_isaret.lower() in metin:
        return VAR, kural.var_isaret

    # 6) 200 + bu kural bir yoklama yöntemi TANIMLIYORSA → var.
    #    (yok_isaret boş liste olsa bile 404 yoklaması yapılmış olur)
    if kod == 200:
        return VAR, "200, yok işareti bulunmadı"

    return BELIRSIZ, f"HTTP {kod}"
