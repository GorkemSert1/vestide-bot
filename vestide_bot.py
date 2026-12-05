import json
import os
import re
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin

TARGET_URL = "https://rooms.vestide.nl/en/find-room/"
AUTH_FILE = "vestide_auth.json"
SEEN_FILE = "gorulen_ilanlar.txt"

TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

def telegram_bildir(mesaj):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    try:
        requests.post(url, json={"chat_id": TELEGRAM_CHAT_ID, "text": mesaj}, timeout=10)
    except Exception as e:
        print(f"Telegram hatası: {e}")

def oturum_olustur():
    if not os.path.exists(AUTH_FILE) or os.path.getsize(AUTH_FILE) == 0:
        raise RuntimeError("vestide_auth.json bulunamadı veya boş!")

    with open(AUTH_FILE, "r", encoding="utf-8") as f:
        auth_data = json.load(f)

    session = requests.Session()
    session.headers.update(HEADERS)

    for c in auth_data.get("cookies", []):
        session.cookies.set(
            name=c["name"],
            value=c["value"],
            domain=c.get("domain", "").lstrip("."),
            path=c.get("path", "/"),
        )
    return session

def gorulenleri_yukle():
    if not os.path.exists(SEEN_FILE):
        open(SEEN_FILE, "a", encoding="utf-8").close()
        return set()
    with open(SEEN_FILE, "r", encoding="utf-8") as f:
        return set(line.strip() for line in f if line.strip())

def gorulen_kaydet(ilan_url):
    with open(SEEN_FILE, "a", encoding="utf-8") as f:
        f.write(ilan_url + "\n")

def kontrol_et():
    session = oturum_olustur()
    gorulen_ilanlar = gorulenleri_yukle()

    resp = session.get(TARGET_URL, timeout=20)
    resp.raise_for_status()

    soup = BeautifulSoup(resp.text, "html.parser")
    bulunan_urller = set()

    # İlan detay linklerini topla (detail-accommodation/?detailId=...)
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if "detail-accommodation" in href or (
            ("/find-room/" in href or "/room/" in href)
            and "apply-for-accommodation" not in href
            and href.rstrip("/") != "/en/find-room"
        ):
            bulunan_urller.add(urljoin("https://rooms.vestide.nl", href))

    for match in re.findall(r'(/en/find-room/detail-accommodation/\?detailId=\d+)', resp.text):
        bulunan_urller.add(urljoin("https://rooms.vestide.nl", match))

    print(f"Tarama tamamlandı. Bulunan aktif ilan sayısı: {len(bulunan_urller)}")

    for ilan_url in bulunan_urller:
        if ilan_url not in gorulen_ilanlar:
            print(f"YENİ İLAN BULUNDU: {ilan_url}")
            gorulen_ilanlar.add(ilan_url)
            gorulen_kaydet(ilan_url)

            ilan_resp = session.get(ilan_url, timeout=20)
            ilan_soup = BeautifulSoup(ilan_resp.text, "html.parser")

            # Sayfadaki "Apply now!" bağlantısını bul
            apply_link = ilan_soup.find("a", href=re.compile(r"apply-for-accommodation", re.I))

            if apply_link and apply_link.get("href"):
                apply_url = urljoin("https://rooms.vestide.nl", apply_link["href"])
            else:
                # Bağlantı bulunamazsa detailId üzerinden başvuru URL'sini oluştur
                id_match = re.search(r"detailId=(\d+)", ilan_url)
                apply_url = (
                    f"https://rooms.vestide.nl/en/find-room/apply-for-accommodation/?vastgoedId={id_match.group(1)}"
                    if id_match
                    else None
                )

            if apply_url:
                apply_resp = session.get(apply_url, timeout=20)
                if "THANK YOU FOR YOUR APPLICATION" in apply_resp.text.upper():
                    telegram_bildir(f"Vestide yeni ilana OTOMATİK BAŞVURULDU!\n{ilan_url}")
                    print("Başvuru sunucu tarafından onaylandı.")
                else:
                    telegram_bildir(
                        f"Vestide yeni ilan açıldı! Başvuru isteği atıldı ama onay ekranı görülmedi (oturum süresi dolmuş olabilir), hemen kontrol et:\n{ilan_url}"
                    )
                    print("Başvuru linkine gidildi fakat onay metni görülmedi.")
            else:
                telegram_bildir(f"Vestide YENİ İLAN açıldı! Hemen kontrol et:\n{ilan_url}")
                print("Başvuru linki oluşturulamadı, Telegram bildirimi gönderildi.")

if __name__ == "__main__":
    kontrol_et()