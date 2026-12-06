# -*- coding: utf-8 -*-
"""Her kuralı gerçek "var" + gerçek "yok" kullanıcı çiftiyle test et."""
import sys, requests, time
sys.path.insert(0, '.')
from sitekurallari import KURALLAR, kontrol, VAR, YOK, ENGELLENDI, BELIRSIZ, HATA

H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36",
     "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.8"}
YOK_U = "zzq9x7yokboyle9221"

# site → (gerçekten var olan kullanıcı)
VAR_U = {
    "github": "torvalds", "dribbble": "dribbble", "soundcloud": "soundcloud",
    "aboutme": "aboutme", "goodreads": "goodreads", "patreon": "patreon",
    "replit": "replit", "wattpad": "wattpad", "steam": "gabelogannewell",
    "eksisozluk": "ssg", "donanimhaber": None, "gitlab": "gitlab-org",
}

s = requests.Session(); s.headers.update(H)
hata = 0
print(f"{'SITE':14s} {'VAR testi':22s} {'YOK testi':22s} SONUC")
print("-" * 76)
for k in KURALLAR:
    vu = VAR_U.get(k.ad)
    r_var = kontrol(k, vu, s) if vu else ("-", "atlandi")
    time.sleep(0.4)
    r_yok = kontrol(k, YOK_U, s)
    time.sleep(0.4)

    ok_var = (r_var[0] == VAR) if vu else True
    ok_yok = (r_yok[0] == YOK)
    durum = "GEÇTİ" if (ok_var and ok_yok) else ("KISMİ" if ok_yok or ok_var else "KALDI")
    if durum != "GEÇTİ": hata += 1
    print(f"{k.ad:14s} {str(r_var[0]):8s} {r_var[1][:11]:11s} {str(r_yok[0]):8s} {r_yok[1][:11]:11s} {durum}")
print("-" * 76)
print(f"GEÇTİ: {len(KURALLAR)-hata}/{len(KURALLAR)}")
