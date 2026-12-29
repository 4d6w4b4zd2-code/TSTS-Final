"""Teknik Servis ve Tamir Takip Sistemi - Flask + SQLite."""
from pathlib import Path
from functools import wraps
from decimal import Decimal, InvalidOperation
from datetime import date
import sqlite3
import math
import secrets
import os
import re
from werkzeug.security import generate_password_hash, check_password_hash
from flask import (Flask, g, session, request, render_template,
                   redirect, url_for, flash, abort)

ROOT = Path(__file__).resolve().parent
DURUMLAR = {
    "CREATED": "Talep oluşturuldu", "ASSIGNED": "Teknisyen atandı",
    "AWAITING_APPROVAL": "Fiyat verildi", "APPROVED": "Teklif kabul edildi",
    "IN_REPAIR": "Onarım devam ediyor", "REPAIRED": "Teslime hazır",
    "DELIVERED": "Teslim edildi", "REJECTED": "Teklif reddedildi"
}
ROLLER = {"musteri": "Müşteri", "teknisyen": "Teknisyen",
          "gorevli": "Servis görevlisi"}
TABLOLAR = {"musteri": ("Musteri", "musteri_id"),
            "teknisyen": ("Teknisyen", "teknisyen_id"),
            "gorevli": ("Servis_Gorevlisi", "gorevli_id")}
KAPALI = ("DELIVERED", "REJECTED")
YENIDEN_ATANABILIR = ("ASSIGNED", "AWAITING_APPROVAL", "APPROVED", "IN_REPAIR")
DURUM_SIRASI = {durum: sira for sira, durum in enumerate(DURUMLAR)}
ADRES_TURLERI = ("Ev", "İş", "Diğer")
MAX_ADRES = 10  # Tek formda en fazla on adres girilebilir.
DEMO_TESLIM_KODU = "0000"  # Gerçek SMS entegrasyonu yok; yalnızca ders demosu.
# Vizedeki örnek kişiler için yerel demo hesapları.
DEMO_HESAPLAR = {f"{rol}{i}": (rol, i, f"Tsts-{rol}{i}!")
                 for rol, adet in (("musteri", 4), ("teknisyen", 2), ("gorevli", 2))
                 for i in range(1, adet+1)}
TALEP_SQL = """
SELECT s.*, c.musteri_id, c.cihaz_turu, c.marka, c.model, c.seri_numarasi,
       m.ad || ' ' || m.soyad AS musteri, m.telefon, m.e_posta, m.adres, t.ad || ' ' || t.soyad AS teknisyen,
       sg.ad || ' ' || sg.soyad AS atayan
FROM Servis_Talebi s
JOIN Cihaz c ON c.cihaz_id = s.cihaz_id
JOIN Musteri m ON m.musteri_id = c.musteri_id
LEFT JOIN Teknisyen t ON t.teknisyen_id = s.teknisyen_id
LEFT JOIN Servis_Gorevlisi sg ON sg.gorevli_id = s.atayan_gorevli_id
"""


def veritabani_olustur(yol):
    """Boş bir dosyaya, vizede hazırlanan iki SQL dosyasını uygular."""
    with sqlite3.connect(yol) as db:
        db.executescript((ROOT / "sql/schema.sql").read_text(encoding="utf-8-sig"))
        db.executescript((ROOT / "sql/seed.sql").read_text(encoding="utf-8-sig"))


def veritabani_guncelle(yol):
    """Vize veya ilk uygulama DB'sini kayıt silmeden yeni sürüme yükseltir."""
    with sqlite3.connect(yol) as db:
        db.execute("PRAGMA foreign_keys = ON")
        talep_alanlari = {a[1] for a in db.execute("PRAGMA table_info(Servis_Talebi)")}
        if "onarim_sonucu" not in talep_alanlari:
            db.execute("ALTER TABLE Servis_Talebi ADD COLUMN onarim_sonucu TEXT")
        if "teklif_teknisyen_id" not in talep_alanlari:
            db.execute("ALTER TABLE Servis_Talebi ADD COLUMN teklif_teknisyen_id INTEGER REFERENCES Teknisyen(teknisyen_id)")
            # Eski sürümde yeniden atama yoktu, mevcut teknisyen teklifi oluşturandır.
            db.execute("UPDATE Servis_Talebi SET teklif_teknisyen_id=teknisyen_id WHERE teklif_tutari IS NOT NULL")
        if "cihaz_alindi" not in talep_alanlari:
            db.execute("ALTER TABLE Servis_Talebi ADD COLUMN cihaz_alindi INTEGER NOT NULL DEFAULT 0 CHECK (cihaz_alindi IN (0,1))")
            # Bu sürümden önce atanmış cihazların kabul işlemi yapılmış varsayılır.
            db.execute("UPDATE Servis_Talebi SET cihaz_alindi=1 WHERE durum <> 'CREATED'")
        for alan in ("teslimat_adresi", "iade_tarihi", "teslimat_adresi_turu"):
            if alan not in talep_alanlari:
                db.execute(f"ALTER TABLE Servis_Talebi ADD COLUMN {alan} TEXT")
        # Eski değiştirilemez atama kuralı yerine yeni kuralları kur.
        # SQL şeması ile yükseltme aynı tetikleyici tanımlarını kullanır.
        for ad in ("atama_kontrol", "teklif_sahibi_kontrol", "onarim_sonucu_kontrol", "cihaz_kabul_kontrol", "iade_kontrol"):
            db.execute(f"DROP TRIGGER IF EXISTS {ad}")
        yeni_kurallar = (ROOT / "sql/schema.sql").read_text(encoding="utf-8-sig").split("-- SON SURUM KURALLARI", 1)[1]
        komut = ""
        for satir in yeni_kurallar.splitlines(keepends=True):
            komut += satir
            if sqlite3.complete_statement(komut):
                db.execute(komut)
                komut = ""
        alanlar = {a[1] for a in db.execute("PRAGMA table_info(Musteri)")}
        for alan in ("e_posta", "adres", "parola_hash", "adres2"):
            if alan not in alanlar:
                db.execute(f"ALTER TABLE Musteri ADD COLUMN {alan} TEXT")
        db.execute("CREATE UNIQUE INDEX IF NOT EXISTS musteri_eposta_unique ON Musteri(e_posta COLLATE NOCASE)")
        # Önceki iki adres sütununu yeni, çok adresli yapıya yalnızca bir kez taşı.
        tablo_var = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='Musteri_Adresi'").fetchone()
        if not tablo_var:
            adres_sema = (ROOT / "sql/schema.sql").read_text(encoding="utf-8-sig").split("-- ADRES TABLOSU\n", 1)[1].split("-- ADRES TABLOSU SONU",1)[0]
            db.execute(adres_sema)
            for alan in ("adres", "adres2"):
                db.execute(f"""INSERT OR IGNORE INTO Musteri_Adresi (musteri_id, adres, tur)
                    SELECT musteri_id, trim({alan}), 'Diğer' FROM Musteri
                    WHERE length(trim({alan})) BETWEEN 1 AND 500""")
        # Önceki sürümün otomatik eklediği temsili adresleri bir kez kaldır.
        # Gerçek kayıtlı adreslere ve eski taleplerin teslimat adreslerine dokunma.
        if db.execute("PRAGMA user_version").fetchone()[0] < 1:
            for i in range(1, 5):
                db.execute("""DELETE FROM Musteri_Adresi WHERE musteri_id=?
                    AND adres IN ('Örnek ev adresi, İstanbul','Örnek iş adresi, İstanbul')
                    AND EXISTS (SELECT 1 FROM Musteri WHERE musteri_id=? AND telefon=?)""",
                    (i, i, f"0500000000{i}"))
            db.execute("PRAGMA user_version = 1")
        # Yalnızca bilinen demo müşterilerinin eksik e-postasını doldur.
        # Gerçek veya önceden girilmiş e-posta bilgisine dokunulmaz.
        for i in range(1, 5):
            db.execute("""UPDATE OR IGNORE Musteri SET e_posta=?
                WHERE musteri_id=? AND telefon=? AND (e_posta IS NULL OR trim(e_posta)='')""",
                (f"musteri{i}@example.test", i, f"0500000000{i}"))
        if "e_posta" in alanlar:
            return
        # İlk yükseltmede yalnızca bilinen örnek yazımları dönüştür.
        for tablo, alan, eski, yeni in [
            ("Musteri", "soyad", "Yilmaz", "Yılmaz"), ("Musteri", "ad", "Ayse", "Ayşe"),
            ("Musteri", "soyad", "Celik", "Çelik"), ("Teknisyen", "soyad", "Aydin", "Aydın"),
            ("Teknisyen", "soyad", "Koc", "Koç"), ("Servis_Gorevlisi", "soyad", "Yildiz", "Yıldız"),
        ]:
            db.execute(f"UPDATE {tablo} SET {alan}=? WHERE {alan}=?", (yeni, eski))
        for id_, eski, yeni in [
            (1, "Ekran kirik", "Ekran kırık"), (2, "Bilgisayar acilmiyor", "Bilgisayar açılmıyor"),
            (3, "Sarj olmuyor", "Şarj olmuyor"), (5, "Fan gurultusu", "Fan gürültüsü"),
            (6, "Batarya cabuk bitiyor", "Batarya çabuk bitiyor"), (7, "Kamera arizasi", "Kamera arızası"),
            (8, "Klavye calismiyor", "Klavye çalışmıyor"), (9, "Hoparlor arizasi", "Hoparlör arızası"),
        ]:
            db.execute("UPDATE Servis_Talebi SET ariza_aciklamasi=? WHERE talep_id=? AND ariza_aciklamasi=?", (yeni, id_, eski))
        for id_, eski, yeni in [
            (3, "Sarj soketi arizali", "Şarj soketi arızalı"), (4, "Ses ayarlari duzeltilmeli", "Ses ayarları düzeltilmeli"),
            (5, "Fan degismeli", "Fan değişmeli"), (6, "Batarya degismeli", "Batarya değişmeli"),
            (7, "Kamera modulu arizali", "Kamera modülü arızalı"), (8, "Klavye degismeli", "Klavye değişmeli"),
            (9, "Hoparlor degismeli", "Hoparlör değişmeli"),
        ]:
            db.execute("UPDATE Servis_Talebi SET inceleme_sonucu=? WHERE talep_id=? AND inceleme_sonucu=?", (yeni, id_, eski))


def talep_sirala(talepler):
    # Önce durum; aynı durumdaki kayıtlar içinde eski talep önce.
    return sorted(talepler, key=lambda t: (DURUM_SIRASI[t["durum"]], t["olusturma_tarihi"], t["talep_id"]))


def db_al():
    # Her HTTP isteğinde ayrı bağlantı açılır. FK kontrolü bağlantı bazlıdır.
    if "db" not in g:
        g.db = sqlite3.connect(g.app_db)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def giris_gerekli(rol=None):
    """Oturumu ve gerekirse kullanıcı rolünü kontrol eder."""
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            if not g.kullanici:
                return redirect(url_for("giris"))
            if rol and g.kullanici["rol"] != rol:
                abort(403)
            return func(*args, **kwargs)
        return wrapper
    return decorator


def talep_al(talep_id):
    """Kullanıcı yalnızca kendisine ait veya atanmış talepleri görebilir."""
    talep = db_al().execute(TALEP_SQL + " WHERE s.talep_id = ?", (talep_id,)).fetchone()
    if talep is None:
        abort(404)
    rol, kimlik = g.kullanici["rol"], g.kullanici["id"]
    if rol == "musteri" and talep["musteri_id"] != kimlik:
        abort(403)
    if rol == "teknisyen" and talep["teknisyen_id"] != kimlik:
        abort(403)
    return talep


def metin_oku(alan, ad, limit=1000):
    deger = request.form.get(alan, "").strip()
    if not deger or len(deger) > limit:
        raise ValueError(f"{ad} boş olamaz ve en fazla {limit} karakter olabilir.")
    return deger


def adres_formu():
    """Tekrarlanan adres alanlarını form sırasına göre oku."""
    adresler = request.form.getlist("yeni_adres")
    turler = request.form.getlist("adres_turu")
    kayit = set(request.form.getlist("adres_kaydet"))
    if len(adresler) != len(turler) or len(adresler) > MAX_ADRES:
        raise ValueError("En fazla 10 adres girebilir ve her adres için tür seçebilirsiniz.")
    return [{"adres": adres.strip(), "tur": tur, "kaydet": str(i) in kayit}
            for i, (adres, tur) in enumerate(zip(adresler, turler))]


def adres_dogrula(adres):
    if not 1 <= len(adres["adres"]) <= 500:
        raise ValueError("Açık adres boş olamaz ve en fazla 500 karakter olabilir.")
    if adres["tur"] not in ADRES_TURLERI:
        raise ValueError("Ev, İş veya Diğer adres türünü seçin.")


def adres_kaydet(db, kimlik, adres):
    db.execute("INSERT OR IGNORE INTO Musteri_Adresi (musteri_id, adres, tur) VALUES (?, ?, ?)",
               (kimlik, adres["adres"], adres["tur"]))


def create_app(db_yolu=None):
    app = Flask(__name__)
    app.config.update(SECRET_KEY=os.environ.get("TSTS_SECRET_KEY") or secrets.token_hex(32),
                      DATABASE=str(db_yolu or ROOT / "TeknikServis.db"),
                      SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
                      MAX_CONTENT_LENGTH=64 * 1024)
    if not Path(app.config["DATABASE"]).exists():
        veritabani_olustur(app.config["DATABASE"])
    veritabani_guncelle(app.config["DATABASE"])

    @app.before_request
    def oturum_kontrol():
        g.app_db = app.config["DATABASE"]
        g.kullanici = None
        rol, kimlik = session.get("rol"), session.get("id")
        if rol in TABLOLAR and isinstance(kimlik, int):
            tablo, pk = TABLOLAR[rol]
            kisi = db_al().execute(f"SELECT ad, soyad FROM {tablo} WHERE {pk} = ?", (kimlik,)).fetchone()
            if kisi:
                g.kullanici = {"rol": rol, "id": kimlik, "ad": kisi["ad"] + " " + kisi["soyad"]}
        # Form gönderimlerinde CSRF token eşleşmesi de kontrol edilir.
        if "csrf" not in session:
            session["csrf"] = secrets.token_hex(24)
        if request.method == "POST":
            token = request.form.get("csrf", "")
            if not secrets.compare_digest(token, session["csrf"]):
                abort(400, "Form oturumu geçersiz. Sayfayı yenileyip tekrar deneyin.")

    @app.teardown_appcontext
    def db_kapat(_error):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    @app.context_processor
    def sablon_verileri():
        return dict(durumlar=DURUMLAR, roller=ROLLER, kapali=KAPALI, yeniden_atanabilir=YENIDEN_ATANABILIR)

    def oturum_ac(rol, kimlik):
        session.clear()
        session.update(rol=rol, id=kimlik, csrf=secrets.token_hex(24))
        return redirect(url_for("ana_sayfa"))

    @app.route("/giris", methods=["GET", "POST"])
    def giris():
        if request.method == "POST":
            kullanici = request.form.get("kullanici", "").strip().lower()
            hesap = DEMO_HESAPLAR.get(kullanici)
            parola = request.form.get("parola", "")
            if hesap and secrets.compare_digest(parola.encode(), hesap[2].encode()):
                rol, kimlik, _ = hesap
                return oturum_ac(rol, kimlik)
            if "@" in kullanici and len(parola) <= 128:
                musteri = db_al().execute(
                    "SELECT musteri_id, parola_hash FROM Musteri WHERE e_posta = ? COLLATE NOCASE",
                    (kullanici,)).fetchone()
                if musteri and musteri["parola_hash"] and check_password_hash(musteri["parola_hash"], parola):
                    return oturum_ac("musteri", musteri["musteri_id"])
            flash("E-posta, kullanıcı adı veya parola hatalı.", "error")
            return render_template("login.html"), 401
        if g.kullanici:
            return redirect(url_for("ana_sayfa"))
        return render_template("login.html")

    # Yalnızca müşteri hesabı oluşturulur; personel hesapları kayıt formundan açılamaz.
    @app.route("/kayit", methods=["GET", "POST"])
    def kayit():
        if g.kullanici:
            return redirect(url_for("ana_sayfa"))
        if request.method == "POST":
            try:
                ad = metin_oku("ad", "Ad", 60)
                soyad = metin_oku("soyad", "Soyad", 60)
                telefon = metin_oku("telefon", "Telefon", 25)
                rakamlar = re.sub(r"[^0-9]", "", telefon)
                if not re.fullmatch(r"[+0-9 ()-]+", telefon) or not 10 <= len(rakamlar) <= 15:
                    raise ValueError("Geçerli bir telefon numarası girin.")
                e_posta = metin_oku("e_posta", "E-posta", 160).lower()
                if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", e_posta):
                    raise ValueError("Geçerli bir e-posta adresi girin.")
                parola = request.form.get("parola", "")
                if not 8 <= len(parola) <= 128:
                    raise ValueError("Parola 8–128 karakter olmalıdır.")
                if parola != request.form.get("parola_tekrar", ""):
                    raise ValueError("Parolalar eşleşmiyor.")
                db = db_al()
                with db:
                    kimlik = db.execute(
                        "INSERT INTO Musteri (ad, soyad, telefon, e_posta, parola_hash) VALUES (?, ?, ?, ?, ?)",
                        (ad, soyad, telefon, e_posta, generate_password_hash(parola))).lastrowid
                yanit = oturum_ac("musteri", kimlik)
                flash("Müşteri hesabınız oluşturuldu. Yeni servis talebi açabilirsiniz.", "success")
                return yanit
            except ValueError as hata:
                flash(str(hata), "error")
            except sqlite3.IntegrityError:
                flash("Bu e-posta ile zaten bir hesap bulunuyor.", "error")
            return render_template("register.html"), 400
        return render_template("register.html")

    @app.post("/cikis")
    def cikis():
        session.clear()
        return redirect(url_for("giris"))

    @app.get("/")
    @giris_gerekli()
    def ana_sayfa():
        rol, kimlik = g.kullanici["rol"], g.kullanici["id"]
        where, params = [], []
        if rol == "musteri":
            where.append("c.musteri_id = ?")
            params.append(kimlik)
        elif rol == "teknisyen":
            where.append("s.teknisyen_id = ?")
            params.append(kimlik)
        sql = TALEP_SQL + (" WHERE " + " AND ".join(where) if where else "")
        talepler = talep_sirala(db_al().execute(sql, params).fetchall())
        filtre = request.args.get("durum", "all")
        if filtre == "open":
            liste = [t for t in talepler if t["durum"] not in KAPALI]
        elif filtre == "closed":
            liste = [t for t in talepler if t["durum"] in KAPALI]
        elif filtre in DURUMLAR:
            liste = [t for t in talepler if t["durum"] == filtre]
        else:
            filtre, liste = "all", talepler
        sayilar = {"toplam": len(talepler), "acik": sum(t["durum"] not in KAPALI for t in talepler),
                   "bekleyen": sum(t["durum"] == "AWAITING_APPROVAL" for t in talepler),
                   "kapali": sum(t["durum"] in KAPALI for t in talepler)}
        return render_template("dashboard.html", filtre=filtre, sayilar=sayilar,
                               acik_talepler=[t for t in liste if t["durum"] not in KAPALI],
                               kapali_talepler=[t for t in liste if t["durum"] in KAPALI])

    # FR-01: Müşteri cihaz bilgilerini her talepte doğrudan girer.
    @app.route("/talep/yeni", methods=["GET", "POST"])
    @giris_gerekli("musteri")
    def yeni_talep():
        db = db_al()
        kimlik = g.kullanici["id"]
        adresler = db.execute("SELECT adres_id, adres, tur FROM Musteri_Adresi WHERE musteri_id=? ORDER BY adres_id", (kimlik,)).fetchall()
        kayitli_adresler = {f"kayitli:{a['adres_id']}": a for a in adresler}
        secim = request.form.get("adres_secimi", "")
        adres_girdileri = []
        if request.method == "POST":
            try:
                adres_girdileri = adres_formu()
                for adres in adres_girdileri:
                    if adres["adres"] or adres["kaydet"]:
                        adres_dogrula(adres)
                if secim in kayitli_adresler:
                    secilen = kayitli_adresler[secim]
                elif secim.startswith("yeni:") and secim[5:].isdigit() and len(secim) <= 8 and int(secim[5:]) < len(adres_girdileri):
                    secilen = adres_girdileri[int(secim[5:])]
                else:
                    raise ValueError("Geçerli bir teslimat adresi seçin.")
                adres_dogrula(secilen)
                teslimat_adresi = secilen["adres"]
                ariza = metin_oku("ariza", "Arıza açıklaması")
                marka = metin_oku("marka", "Marka", 60)
                model = metin_oku("model", "Model", 100)
                seri = request.form.get("seri_numarasi", "").strip() or None
                if seri and len(seri) > 100:
                    raise ValueError("Seri numarası en fazla 100 karakter olabilir.")
                with db:
                    # Aynı seri numaralı cihaz tekrar gelirse mevcut kayda bağlanır.
                    db.execute("BEGIN IMMEDIATE")
                    mevcut = db.execute("SELECT * FROM Cihaz WHERE seri_numarasi = ? COLLATE NOCASE ORDER BY cihaz_id", (seri,)).fetchone() if seri else None
                    if mevcut:
                        if mevcut["musteri_id"] != kimlik:
                            abort(403)
                        if mevcut["marka"].casefold() != marka.casefold() or mevcut["model"].casefold() != model.casefold():
                            raise ValueError("Seri numarası mevcut cihazın marka/model bilgisiyle uyuşmuyor.")
                        cihaz_id = mevcut["cihaz_id"]
                        acik_talep = db.execute("""SELECT talep_id FROM Servis_Talebi
                            WHERE cihaz_id=? AND durum NOT IN ('DELIVERED','REJECTED')
                            ORDER BY talep_id LIMIT 1""", (cihaz_id,)).fetchone()
                        if acik_talep:
                            return render_template("new.html", adresler=adresler, secim=secim,
                                                   adres_girdileri=adres_girdileri,
                                                   acik_talep=acik_talep["talep_id"]), 409
                    else:
                        cihaz_id = db.execute(
                            "INSERT INTO Cihaz (musteri_id, cihaz_turu, marka, model, seri_numarasi) VALUES (?, ?, ?, ?, ?)",
                            (kimlik, "Belirtilmedi", marka, model, seri)).lastrowid
                    talep_id = db.execute(
                        "INSERT INTO Servis_Talebi (cihaz_id, ariza_aciklamasi, teslimat_adresi, teslimat_adresi_turu) VALUES (?, ?, ?, ?)",
                        (cihaz_id, ariza, teslimat_adresi, secilen["tur"])).lastrowid
                    for adres in adres_girdileri:
                        if adres["kaydet"]:
                            adres_kaydet(db, kimlik, adres)
                flash("Servis talebiniz oluşturuldu. Cihazınız servise ulaştığında inceleme süreci başlayacaktır.", "success")
                return redirect(url_for("talep_detay", talep_id=talep_id))
            except ValueError as hata:
                flash(str(hata), "error")
            except sqlite3.IntegrityError:
                flash("Cihaz veya talep kaydedilemedi. Cihaz bilgilerinizi kontrol edin.", "error")
            return render_template("new.html", adresler=adresler, secim=secim, adres_girdileri=adres_girdileri), 400
        return render_template("new.html", adresler=adresler, secim=secim, adres_girdileri=adres_girdileri)

    @app.get("/talep/<int:talep_id>")
    @giris_gerekli()
    def talep_detay(talep_id):
        talep = talep_al(talep_id)
        teknisyenler = db_al().execute("SELECT * FROM Teknisyen ORDER BY ad").fetchall()
        return render_template("detail.html", t=talep, teknisyenler=teknisyenler)

    # FR-02..FR-08: İşlem, rol ve mevcut durum sunucuda kontrol edilir.
    @app.post("/talep/<int:talep_id>/<islem>")
    @giris_gerekli()
    def talep_isle(talep_id, islem):
        db = db_al()
        rol, kimlik = g.kullanici["rol"], g.kullanici["id"]
        kurallar = {
            "cihaz_al": ("gorevli", "CREATED"), "iade": ("gorevli", "REJECTED"),
            "ata": ("gorevli", ("CREATED",)), "yeniden_ata": ("gorevli", YENIDEN_ATANABILIR), "incele": ("teknisyen", "ASSIGNED"),
            "teklif": ("teknisyen", "ASSIGNED"), "kabul": ("musteri", "AWAITING_APPROVAL"),
            "ret": ("musteri", "AWAITING_APPROVAL"), "baslat": ("teknisyen", "APPROVED"),
            "tamamla": ("teknisyen", "IN_REPAIR"), "teslim": ("gorevli", "REPAIRED")
        }
        if islem not in kurallar:
            abort(404)
        gerekli_rol, gerekli_durum = kurallar[islem]
        if rol != gerekli_rol:
            abort(403)
        try:
            # BEGIN IMMEDIATE eşzamanlı iki işlemin aynı eski durumu kullanmasını engeller.
            db.execute("BEGIN IMMEDIATE")
            t = talep_al(talep_id)
            if t["durum"] not in (gerekli_durum if isinstance(gerekli_durum, tuple) else (gerekli_durum,)):
                abort(409, "Bu işlem talebin mevcut durumunda yapılamaz.")
            if islem == "cihaz_al":
                if t["cihaz_alindi"]:
                    abort(409)
                db.execute("UPDATE Servis_Talebi SET cihaz_alindi=1 WHERE talep_id=?", (talep_id,))
                mesaj = "Cihazın servise ulaştığı kaydedildi. Teknisyen atayabilirsiniz."
            elif islem == "ata":
                if not t["cihaz_alindi"]:
                    raise ValueError("Önce cihazın servise ulaştığını kaydedin.")
                teknisyen_id = request.form.get("teknisyen_id", type=int)
                if not db.execute("SELECT 1 FROM Teknisyen WHERE teknisyen_id=?", (teknisyen_id,)).fetchone():
                    raise ValueError("Geçerli bir teknisyen seçin.")
                db.execute("UPDATE Servis_Talebi SET teknisyen_id=?, atayan_gorevli_id=?, durum='ASSIGNED' WHERE talep_id=?",
                           (teknisyen_id, kimlik, talep_id))
                mesaj = "Teknisyen atandı."
            elif islem == "yeniden_ata":
                teknisyen_id = request.form.get("teknisyen_id", type=int)
                if teknisyen_id == t["teknisyen_id"] or not db.execute(
                        "SELECT 1 FROM Teknisyen WHERE teknisyen_id=?", (teknisyen_id,)).fetchone():
                    raise ValueError("Farklı ve geçerli bir teknisyen seçin.")
                db.execute("UPDATE Servis_Talebi SET teknisyen_id=?, atayan_gorevli_id=? WHERE talep_id=?",
                           (teknisyen_id, kimlik, talep_id))
                mesaj = "Teknisyen değiştirildi. Talep mevcut aşamasından devam ediyor."
            elif islem == "incele":
                sonuc = metin_oku("inceleme", "İnceleme sonucu")
                db.execute("UPDATE Servis_Talebi SET inceleme_sonucu=? WHERE talep_id=?", (sonuc, talep_id))
                mesaj = "İnceleme sonucu kaydedildi."
            elif islem == "teklif":
                if not (t["inceleme_sonucu"] or "").strip():
                    raise ValueError("Önce inceleme sonucu kaydedilmelidir.")
                try:
                    tutar = Decimal(request.form.get("tutar", "").replace(",", ".").strip())
                    if not tutar.is_finite() or tutar < 0 or not math.isfinite(float(tutar)) or tutar != tutar.quantize(Decimal("0.01")):
                        raise ValueError()
                except (InvalidOperation, ValueError):
                    raise ValueError("Tutar sıfır veya daha büyük, en fazla iki ondalık basamaklı geçerli bir sayı olmalıdır.")
                db.execute("""UPDATE Servis_Talebi SET teklif_tutari=?, teklif_tarihi=CURRENT_TIMESTAMP,
                              teklif_teknisyen_id=?, teklif_karari='PENDING', durum='AWAITING_APPROVAL' WHERE talep_id=?""",
                           (float(tutar), kimlik, talep_id))
                mesaj = "Teklif müşteriye gönderildi."
            elif islem in ("kabul", "ret"):
                karar, durum = ("ACCEPTED", "APPROVED") if islem == "kabul" else ("REJECTED", "REJECTED")
                db.execute("""UPDATE Servis_Talebi SET teklif_karari=?, karar_tarihi=CURRENT_TIMESTAMP,
                              durum=? WHERE talep_id=?""", (karar, durum, talep_id))
                mesaj = "Teklif kabul edildi. Onarım teknisyen tarafından başlatılacak." if islem == "kabul" else "Teklif reddedildi ve talep kapatıldı. Cihazınızın iadesi yapılacaktır."
            elif islem == "baslat":
                db.execute("UPDATE Servis_Talebi SET durum='IN_REPAIR' WHERE talep_id=?", (talep_id,))
                mesaj = "Onarım başlatıldı."
            elif islem == "tamamla":
                sonuc = metin_oku("onarim_sonucu", "Onarım sonucu")
                db.execute("UPDATE Servis_Talebi SET onarim_sonucu=?, durum='REPAIRED' WHERE talep_id=?", (sonuc, talep_id))
                mesaj = "Onarım tamamlandı."
            elif islem == "iade":
                if t["iade_tarihi"]:
                    abort(409)
                if request.form.get("teslim_kodu", "") != DEMO_TESLIM_KODU:
                    raise ValueError("İade doğrulama kodu hatalı. İade kaydedilmedi.")
                db.execute("UPDATE Servis_Talebi SET iade_tarihi=CURRENT_TIMESTAMP WHERE talep_id=?", (talep_id,))
                mesaj = "Cihazın iadesi kaydedildi."
            elif islem == "teslim":
                if request.form.get("teslim_kodu", "") != DEMO_TESLIM_KODU:
                    raise ValueError("Teslimat kodu hatalı. Teslim işlemi kaydedilmedi.")
                db.execute("UPDATE Servis_Talebi SET durum='DELIVERED', teslim_tarihi=CURRENT_TIMESTAMP WHERE talep_id=?", (talep_id,))
                mesaj = "Teslim kaydedildi ve talep kapatıldı."
            db.commit()
        except ValueError as hata:
            db.rollback()
            flash(str(hata), "error")
            return render_template("detail.html", t=talep_al(talep_id),
                                   teknisyenler=db.execute("SELECT * FROM Teknisyen").fetchall()), 400
        except sqlite3.IntegrityError:
            db.rollback()
            abort(409, "İşlem veritabanı kurallarıyla uyuşmuyor.")
        except Exception:
            db.rollback()
            raise
        flash(mesaj, "success")
        return redirect(url_for("talep_detay", talep_id=talep_id))

    # Personel sorguları: teknisyen yalnızca kendi kayıtlarını görebilir.
    @app.get("/sorgular")
    @giris_gerekli()
    def sorgular():
        db = db_al()
        rol, kimlik = g.kullanici["rol"], g.kullanici["id"]
        if rol == "musteri":
            abort(403)
        if rol == "teknisyen":
            # URL'deki herhangi bir başka ID ile yetki atlanamaz.
            secim = request.args.get("teknisyen_id", default=kimlik, type=int)
            if secim != kimlik:
                abort(403)
            teknisyenler = []
            teklifler = db.execute(TALEP_SQL + " WHERE s.teklif_teknisyen_id=? AND s.teklif_tutari IS NOT NULL ORDER BY s.teklif_tarihi DESC, s.talep_id", (kimlik,)).fetchall()
        else:
            teknisyenler = db.execute("SELECT * FROM Teknisyen ORDER BY teknisyen_id").fetchall()
            secim = request.args.get("teknisyen_id", default=1, type=int)
            teklifler = db.execute(TALEP_SQL + " WHERE s.durum='AWAITING_APPROVAL' AND s.teklif_karari='PENDING' ORDER BY s.teklif_tarihi, s.talep_id").fetchall()
        acik = talep_sirala(db.execute(TALEP_SQL + " WHERE s.teknisyen_id=? AND s.durum NOT IN ('DELIVERED','REJECTED')", (secim,)).fetchall())
        return render_template("reports.html", teknisyenler=teknisyenler, secim=secim, acik=acik, teklifler=teklifler)

    # FR-12 / FR-13: görevli için durum ve oluşturulma tarihi raporu.
    @app.get("/rapor")
    @giris_gerekli("gorevli")
    def filtreli_rapor():
        durum = request.args.get("durum", "")
        baslangic = request.args.get("baslangic", "")
        bitis = request.args.get("bitis", "")
        hata = None
        try:
            if durum and durum not in DURUMLAR:
                raise ValueError("Geçersiz talep durumu.")
            for tarih in (baslangic, bitis):
                if tarih and (not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", tarih) or date.fromisoformat(tarih).isoformat() != tarih):
                    raise ValueError("Tarihler yıl-ay-gün biçiminde olmalıdır.")
            if baslangic and bitis and baslangic > bitis:
                raise ValueError("Başlangıç tarihi bitiş tarihinden sonra olamaz.")
        except ValueError as exc:
            hata = str(exc) if str(exc) in ("Geçersiz talep durumu.", "Tarihler yıl-ay-gün biçiminde olmalıdır.", "Başlangıç tarihi bitiş tarihinden sonra olamaz.") else "Geçerli bir takvim tarihi giriniz."
        if hata:
            return render_template("filtered_report.html", durum=durum, baslangic=baslangic,
                                   bitis=bitis, hata=hata, sonuclar=[]), 400
        kosullar, parametreler = [], []
        if durum:
            kosullar.append("s.durum = ?")
            parametreler.append(durum)
        if baslangic:
            kosullar.append("date(s.olusturma_tarihi) >= ?")
            parametreler.append(baslangic)
        if bitis:
            kosullar.append("date(s.olusturma_tarihi) <= ?")
            parametreler.append(bitis)
        sql = """SELECT s.talep_id, s.durum, s.olusturma_tarihi, c.marka, c.model
                 FROM Servis_Talebi s JOIN Cihaz c ON c.cihaz_id = s.cihaz_id"""
        if kosullar:
            sql += " WHERE " + " AND ".join(kosullar)
        sql += " ORDER BY s.olusturma_tarihi DESC, s.talep_id DESC"
        sonuclar = db_al().execute(sql, parametreler).fetchall()
        return render_template("filtered_report.html", durum=durum, baslangic=baslangic,
                               bitis=bitis, hata=None, sonuclar=sonuclar)

    @app.errorhandler(400)
    @app.errorhandler(403)
    @app.errorhandler(404)
    @app.errorhandler(409)
    def hata_sayfasi(error):
        mesaj = {400: "Gönderilen bilgiler geçersiz.", 403: "Bu işlem için yetkiniz yok.",
                 404: "Aradığınız kayıt bulunamadı.", 409: "İşlem talebin mevcut durumuna uygun değil."}
        return render_template("error.html", kod=error.code, mesaj=mesaj[error.code]), error.code

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5000, debug=False)
