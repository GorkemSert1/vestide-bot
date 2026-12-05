import os
import re
import time
import requests
from playwright.sync_api import sync_playwright

TARGET_URL = "https://rooms.vestide.nl/en/find-room/"
AUTH_FILE = "vestide_auth.json"
SEEN_FILE = "gorulen_ilanlar.txt"

TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")

def telegram_bildir(mesaj):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    try:
        requests.post(url, json={"chat_id": TELEGRAM_CHAT_ID, "text": mesaj}, timeout=10)
    except Exception as e:
        print(f"Telegram hatası: {e}")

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
    if not os.path.exists(AUTH_FILE) or os.path.getsize(AUTH_FILE) == 0:
        raise RuntimeError("vestide_auth.json bulunamadı veya boş!")

    gorulen_ilanlar = gorulenleri_yukle()

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(storage_state=AUTH_FILE)
        page = context.new_page()

        try:
            page.goto(TARGET_URL, wait_until="networkidle", timeout=30000)
            time.sleep(2)

            close_map = page.get_by_text("CLOSE MAP", exact=False)
            if close_map.is_visible():
                close_map.click()
                time.sleep(1.5)

            ilan_linkleri = page.locator("a[href*='/find-room/'], a[href*='/room/']").all()
            bulunan_urller = set()
            for link in ilan_linkleri:
                href = link.get_attribute("href")
                if href and href.rstrip("/") != "/en/find-room":
                    tam_url = href if href.startswith("http") else f"https://rooms.vestide.nl{href}"
                    bulunan_urller.add(tam_url)

            print(f"Tarama tamamlandı. Bulunan aktif ilan sayısı: {len(bulunan_urller)}")

            for ilan_url in bulunan_urller:
                if ilan_url not in gorulen_ilanlar:
                    print(f"YENİ İLAN BULUNDU: {ilan_url}")
                    gorulen_ilanlar.add(ilan_url)
                    gorulen_kaydet(ilan_url)

                    ilan_sayfasi = context.new_page()
                    ilan_sayfasi.goto(ilan_url, wait_until="networkidle", timeout=30000)
                    time.sleep(2)

                    basvur_btn = ilan_sayfasi.locator("button, a, input[type='submit']").filter(
                        has_text=re.compile(r"(respond|apply|reageer|inschrijven|react)", re.I)
                    ).first

                    if basvur_btn.is_visible():
                        basvur_btn.scroll_into_view_if_needed()
                        basvur_btn.click()
                        time.sleep(2)

                        onay_btn = ilan_sayfasi.locator("button").filter(
                            has_text=re.compile(r"(confirm|yes|submit|bevestig|save|ok)", re.I)
                        ).first
                        if onay_btn.is_visible():
                            onay_btn.click()
                            time.sleep(2)

                        telegram_bildir(f"Vestide yeni ilana OTOMATİK BAŞVURULDU!\n{ilan_url}")
                        print("Başvuru tamamlandı.")
                    else:
                        butonlar = [
                            b.inner_text().strip()
                            for b in ilan_sayfasi.locator("button, a").all()
                            if b.inner_text().strip()
                        ]
                        telegram_bildir(
                            f"Yeni ilan açıldı ama başvuru butonu bulunamadı:\n{ilan_url}\nGörünen butonlar: {', '.join(butonlar[:10])}"
                        )
                        print("Başvuru butonu bulunamadı.")

                    ilan_sayfasi.close()
        finally:
            browser.close()

if __name__ == "__main__":
    kontrol_et()