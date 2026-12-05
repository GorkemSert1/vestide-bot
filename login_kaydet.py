from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch(headless=False)
    context = browser.new_context()
    page = context.new_page()
    
    page.goto("https://rooms.vestide.nl/en/find-room/")
    print("Tarayıcı açıldı. Lütfen 'MY VESTIDE' üzerinden giriş yapın.")
    input("Giriş işlemini tamamladıktan sonra bu ekranda ENTER'a basın...")
    
    context.storage_state(path="vestide_auth.json")
    print("Oturum başarıyla 'vestide_auth.json' dosyasına kaydedildi.")
    browser.close()