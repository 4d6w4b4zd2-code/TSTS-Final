"""Ön kontroller. Testler geçici bir SQLite dosyasında çalışır."""
import sqlite3
import re
import tempfile
import unittest
from pathlib import Path
from time import perf_counter
from app import create_app, veritabani_olustur


class ServisTestleri(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "test.db"
        veritabani_olustur(self.path)
        self.app = create_app(self.path)
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()

    def tearDown(self):
        self.temp.cleanup()

    def post(self, url, **data):
        with self.client.session_transaction() as s:
            data["csrf"] = s["csrf"]
        return self.client.post(url, data=data)

    def login(self, username):
        with self.client.session_transaction() as s:
            logged_in = "rol" in s
        if logged_in:
            self.post("/cikis")
        self.client.get("/giris")
        self.assertEqual(self.post("/giris", kullanici=username,
                                   parola=f"Tsts-{username}!").status_code, 302)

    def row(self, talep_id):
        with sqlite3.connect(self.path) as db:
            db.row_factory = sqlite3.Row
            return db.execute("SELECT * FROM Servis_Talebi WHERE talep_id=?", (talep_id,)).fetchone()

    def step(self, tid, action, status, **fields):
        self.assertEqual(self.post(f"/talep/{tid}/{action}", **fields).status_code, 302)
        self.assertEqual(self.row(tid)["durum"], status)

    def count(self, sql):
        with sqlite3.connect(self.path) as db:
            return db.execute(sql).fetchone()[0]

    def test_01_full_acceptance_flow(self):
        """FR-01...FR-08: yeni cihaz, sıfır TL, manuel onarım, teslim."""
        self.login("musteri1")
        r = self.post("/talep/yeni", yeni_adres="Test teslimat adresi", adres_turu="Diğer", adres_secimi="yeni:0", marka="Test", model="A", seri_numarasi="TEST001", ariza="Ekran arızası")
        self.assertEqual(r.status_code, 302)
        tid = int(r.location.split("/")[-1])
        self.assertEqual(self.row(tid)["durum"], "CREATED")
        self.login("gorevli1")
        self.assertEqual(self.post(f"/talep/{tid}/ata", teknisyen_id=1).status_code, 400)
        self.step(tid, "cihaz_al", "CREATED")
        self.assertEqual(self.row(tid)["cihaz_alindi"], 1)
        self.step(tid, "ata", "ASSIGNED", teknisyen_id=1)
        self.assertEqual(self.row(tid)["atayan_gorevli_id"], 1)
        self.login("teknisyen1")
        self.step(tid, "incele", "ASSIGNED", inceleme="Ekran bağlantısı kontrol edildi.")
        self.assertTrue(self.row(tid)["inceleme_sonucu"])
        self.step(tid, "teklif", "AWAITING_APPROVAL", tutar="0")
        self.assertEqual(self.row(tid)["teklif_tutari"], 0)
        self.login("musteri1")
        self.step(tid, "kabul", "APPROVED")
        self.assertEqual(self.row(tid)["teklif_karari"], "ACCEPTED")
        self.login("teknisyen1")
        self.step(tid, "baslat", "IN_REPAIR")
        self.step(tid, "tamamla", "REPAIRED", onarim_sonucu="Ekran bağlantısı onarıldı ve test edildi.")
        self.login("gorevli1")
        self.assertEqual(self.post(f"/talep/{tid}/teslim", teslim_kodu="9999").status_code, 400)
        self.assertEqual(self.row(tid)["durum"], "REPAIRED")
        self.step(tid, "teslim", "DELIVERED", teslim_kodu="0000")
        self.assertIsNotNone(self.row(tid)["teslim_tarihi"])

    def test_02_rejection_stops_repair(self):
        """FR-05, FR-06: ret yolu."""
        self.login("musteri2")
        self.step(3, "ret", "REJECTED")
        self.assertEqual(self.row(3)["teklif_karari"], "REJECTED")
        self.login("teknisyen1")
        self.assertEqual(self.post("/talep/3/baslat").status_code, 409)
        self.assertEqual(self.row(3)["durum"], "REJECTED")

    def test_03_approval_required(self):
        """FR-06: kabul bekleyen teklif onarıma alınamaz."""
        self.login("teknisyen1")
        self.assertEqual(self.post("/talep/3/baslat").status_code, 409)
        self.assertEqual(self.row(3)["durum"], "AWAITING_APPROVAL")

    def test_04_quote_validation(self):
        """FR-03, FR-04: önce inceleme, negatif tutar ve ikinci teklif engellenir."""
        self.login("teknisyen1")
        self.assertEqual(self.post("/talep/2/teklif", tutar="100").status_code, 400)
        self.assertEqual(self.post("/talep/2/incele", inceleme=" ").status_code, 400)
        self.step(2, "incele", "ASSIGNED", inceleme="Parça değişimi gerekli")
        for value in ("-0.01", "NaN", "Infinity", "abc", "1.234"):
            self.assertEqual(self.post("/talep/2/teklif", tutar=value).status_code, 400, value)
        self.step(2, "teklif", "AWAITING_APPROVAL", tutar="0.01")
        self.assertEqual(self.post("/talep/2/teklif", tutar="20").status_code, 409)
        self.assertEqual(self.row(2)["teklif_tutari"], 0.01)

    def test_05_assignment_and_delivery_constraints(self):
        """FR-02, FR-08: ilk atama işlemi tekrarlanamaz; erken teslim engellenir."""
        self.login("gorevli1")
        self.assertEqual(self.post("/talep/1/ata", teknisyen_id=999).status_code, 400)
        self.step(1, "cihaz_al", "CREATED")
        self.assertEqual(self.post("/talep/1/cihaz_al").status_code, 409)
        self.assertEqual(self.post("/talep/1/ata", teknisyen_id=999).status_code, 400)
        self.step(1, "ata", "ASSIGNED", teknisyen_id=2)
        self.assertEqual(self.post("/talep/1/ata", teknisyen_id=1).status_code, 409)
        self.assertEqual(self.post("/talep/1/teslim").status_code, 409)
        self.assertEqual(self.row(1)["teknisyen_id"], 2)

    def test_06_customer_ownership_and_input(self):
        """FR-01, FR-05 ve NFR-02: boş arıza ve başkasının cihazı engellenir."""
        self.login("musteri1")
        before = self.count("SELECT count(*) FROM Servis_Talebi")
        self.assertEqual(self.post("/talep/yeni", yeni_adres="Test teslimat adresi", adres_turu="Diğer", adres_secimi="yeni:0", marka="Apple", model="iPhone 15", ariza=" ").status_code, 400)
        self.assertEqual(self.post("/talep/yeni", yeni_adres="Test teslimat adresi", adres_turu="Diğer", adres_secimi="yeni:0", marka="Samsung", model="Galaxy S24", seri_numarasi="SR1003", ariza="Arıza").status_code, 403)
        self.assertEqual(self.client.get("/talep/3").status_code, 403)
        self.assertEqual(self.post("/talep/3/kabul").status_code, 403)
        self.assertEqual(self.post("/talep/yeni", yeni_adres="Test teslimat adresi", adres_turu="Diğer", adres_secimi="yeni:0", marka="Test", model="B", seri_numarasi="SR1001", ariza="Arıza").status_code, 400)
        self.assertEqual(self.count("SELECT count(*) FROM Servis_Talebi"), before)
        response = self.post("/talep/yeni", yeni_adres="Test teslimat adresi", adres_turu="Diğer", adres_secimi="yeni:0", marka="Apple", model="iPhone 15", seri_numarasi="SR1001", ariza="Kamera çalışmıyor")
        self.assertEqual(response.status_code, 409)
        self.assertIn("Bu cihaz için zaten açık bir servis talebi var.".encode(), response.data)
        self.assertEqual(self.count("SELECT count(*) FROM Servis_Talebi"), before)

    def test_07_role_access_matrix(self):
        """NFR-02: yetkisiz rol ve kimlik denemeleri (22 kontrol)."""
        cases = [
            ("musteri1", "/talep/1/cihaz_al"), ("teknisyen1", "/talep/1/cihaz_al"),
            ("musteri1", "/talep/7/iade"), ("teknisyen1", "/talep/7/iade"),
            ("musteri1", "/talep/1/ata"), ("musteri1", "/talep/2/incele"),
            ("musteri1", "/talep/2/teklif"), ("musteri1", "/talep/4/baslat"),
            ("musteri1", "/talep/5/tamamla"), ("musteri1", "/talep/6/teslim"),
            ("teknisyen1", "/talep/1/ata"), ("teknisyen1", "/talep/3/kabul"),
            ("teknisyen1", "/talep/3/ret"), ("teknisyen1", "/talep/6/teslim"),
            ("gorevli1", "/talep/2/incele"), ("gorevli1", "/talep/2/teklif"),
            ("gorevli1", "/talep/3/kabul"), ("gorevli1", "/talep/3/ret"),
            ("gorevli1", "/talep/4/baslat"), ("gorevli1", "/talep/5/tamamla"),
            ("teknisyen2", "/talep/2/incele"), ("musteri1", "/talep/3/ret")
        ]
        for user, path in cases:
            with self.subTest(user=user, path=path):
                self.login(user)
                self.assertEqual(self.post(path).status_code, 403)
        self.assertEqual(self.count("SELECT count(*) FROM Servis_Talebi"), 9)

    def test_08_login_and_csrf(self):
        """NFR-02: yanlış parola, oturumsuz erişim ve CSRF."""
        self.assertEqual(self.client.get("/talep/1").status_code, 302)
        self.client.get("/giris")
        self.assertEqual(self.post("/giris", kullanici="musteri1", parola="yanlis").status_code, 401)
        self.login("musteri1")
        self.assertEqual(self.client.post("/talep/yeni", data={"cihaz_id":1,"ariza":"test"}).status_code,400)
        self.assertEqual(self.client.get("/sorgular").status_code, 403)
        self.post("/cikis")
        self.assertEqual(self.client.get("/").status_code, 302)

    def test_09_queries(self):
        """Vize sorguları: 5 açık kayıt ve 2 bekleyen teklif."""
        self.login("gorevli1")
        page = self.client.get("/sorgular")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b'class="count">5</span>', page.data)
        self.assertIn(b'class="count">2</span>', page.data)
        self.assertEqual(self.client.get("/sorgular?teknisyen_id=2").status_code, 200)

    def test_10_database_constraints(self):
        """DB tetikleyicileri ve yabancı anahtarlar doğrudan SQL'de de işler."""
        with sqlite3.connect(self.path) as db:
            db.execute("PRAGMA foreign_keys=ON")
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
            for query in ("UPDATE Servis_Talebi SET durum='IN_REPAIR' WHERE talep_id=3",
                          "UPDATE Servis_Talebi SET teknisyen_id=2 WHERE talep_id=8",
                          "UPDATE Servis_Talebi SET teklif_tutari=123 WHERE talep_id=3",
                          "INSERT INTO Servis_Talebi (cihaz_id, ariza_aciklamasi) VALUES (999, 'Test')"):
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute(query)

    def test_11_performance_1000_requests(self):
        """NFR-01 ön ölçüm: sunucu yanıtı, 1000 kayıt, tek kullanıcı."""
        with sqlite3.connect(self.path) as db:
            db.executemany("INSERT INTO Servis_Talebi (cihaz_id, ariza_aciklamasi) VALUES (1, ?)",
                           [(f"Performans deneme kaydı {i}",) for i in range(991)])
        self.assertEqual(self.count("SELECT count(*) FROM Servis_Talebi"), 1000)
        self.login("gorevli1")
        elapsed = []
        for _ in range(5):
            start = perf_counter()
            response = self.client.get("/")
            elapsed.append(perf_counter() - start)
            self.assertEqual(response.status_code, 200)
        print(f"\n1000 kayıt / 5 listeleme (sn): {', '.join(f'{x:.4f}' for x in elapsed)}")
        self.assertLessEqual(max(elapsed), 2.0)


    def test_12_customer_registration_and_login(self):
        """Yeni müşterinin kayıt, parola hash'i, e-posta ile giriş ve kendi cihazı."""
        self.client.get("/kayit")
        data = dict(ad="Çağrı", soyad="Güneş", telefon="0555 123 45 67",
                    e_posta="test@example.test", parola="Parola123!",
                    parola_tekrar="Parola123!", rol="gorevli")
        response = self.post("/kayit", **data)
        self.assertEqual(response.status_code, 302)
        with self.client.session_transaction() as session:
            self.assertEqual(session["rol"], "musteri")
        with sqlite3.connect(self.path) as db:
            row = db.execute("SELECT e_posta, parola_hash FROM Musteri WHERE musteri_id=5").fetchone()
            self.assertEqual(row[0], "test@example.test")
            self.assertNotEqual(row[1], data["parola"])
            self.assertEqual(db.execute("SELECT count(*) FROM Musteri_Adresi WHERE musteri_id=5").fetchone()[0],0)
        self.assertEqual(self.client.get("/talep/3").status_code, 403)
        self.assertEqual(self.post("/talep/yeni", yeni_adres="Test teslimat adresi", adres_turu="Diğer", adres_secimi="yeni:0", marka="Apple", model="iPad Pro 11 inç", ariza="Ekran arızası").status_code, 302)
        self.post("/cikis")
        self.client.get("/giris")
        self.assertEqual(self.post("/giris", kullanici="TEST@example.test", parola="yanlis").status_code, 401)
        self.assertEqual(self.post("/giris", kullanici="TEST@example.test", parola="Parola123!").status_code, 302)
        page = self.client.get("/")
        self.assertIn("iPad Pro 11 inç".encode(), page.data)
        self.assertNotIn("iPad Pro 11 inç iPad Pro 11 inç".encode(), page.data)
        self.post("/cikis")
        self.client.get("/kayit")
        self.assertEqual(self.post("/kayit", **data).status_code, 400)
        self.assertEqual(self.count("SELECT count(*) FROM Musteri"), 5)

    def test_13_registration_validation(self):
        self.client.get("/kayit")
        valid = dict(ad="Ada", soyad="Test", telefon="05551234567", e_posta="ada@example.test",
                     parola="Parola123!", parola_tekrar="Parola123!")
        for changes in ({"telefon":"abc"}, {"e_posta":"yanlis"}, {"parola":"1","parola_tekrar":"1"}, {"parola_tekrar":"farkli"}):
            self.assertEqual(self.post("/kayit", **{**valid, **changes}).status_code, 400)
        self.assertEqual(self.count("SELECT count(*) FROM Musteri"), 4)

    def test_14_status_sorting_and_closed_section(self):
        """Açık talepler durum sırasına göre, kapalılar ayrı altta."""
        self.login("gorevli1")
        # Yeni ID, eski ID'den önce duruma göre görünmeli.
        with sqlite3.connect(self.path) as db:
            db.execute("INSERT INTO Servis_Talebi (cihaz_id,ariza_aciklamasi) VALUES (1,'Yeni kayıt')")
        page = self.client.get("/").data.decode()
        acik, kapali = page.split('id="kapali-talepler"', 1)
        self.assertEqual(re.findall(r'data-request-id="(\d+)"', acik), ["1","10","2","3","9","4","5","6"])
        self.assertEqual(re.findall(r'data-request-id="(\d+)"', kapali), ["8","7"])
        self.assertIn('Kapalı talepler', kapali)
        self.assertNotIn('data-request-id="8"', self.client.get("/?durum=open").data.decode())
        self.login("musteri2")
        page = self.client.get("/").data.decode()
        self.assertIn("Teklifi görüntüle", page)

    def test_15_technician_reports_privacy(self):
        """Teknisyen sorguları başka personelin kayıtlarını sızdırmaz."""
        self.login("teknisyen1")
        page = self.client.get("/sorgular")
        self.assertEqual(page.status_code, 200)
        self.assertNotIn(b'data-request-id="9"', page.data)
        self.assertIn(b'data-request-id="3"', page.data)
        self.assertEqual(self.client.get("/sorgular?teknisyen_id=2").status_code, 403)
        self.login("teknisyen2")
        page = self.client.get("/sorgular")
        self.assertEqual(page.status_code, 200)
        self.assertEqual(set(re.findall(rb'data-request-id="(\d+)"', page.data)), {b"9"})
        self.assertEqual(self.client.get("/sorgular?teknisyen_id=1").status_code, 403)

    def test_16_delivery_code_required(self):
        self.login("gorevli1")
        page = self.client.get("/talep/6")
        self.assertIn("Müşteriden alınan kodu giriniz".encode(), page.data)
        for value in ("", "000", "1234", "00000", "abcd"):
            self.assertEqual(self.post("/talep/6/teslim", teslim_kodu=value).status_code, 400)
            self.assertEqual(self.row(6)["durum"], "REPAIRED")
            self.assertIsNone(self.row(6)["teslim_tarihi"])
        self.step(6, "teslim", "DELIVERED", teslim_kodu="0000")
        self.assertEqual(self.post("/talep/6/teslim", teslim_kodu="0000").status_code, 409)


    def test_17_repair_note_required_and_visible(self):
        """FR-07: boş not engellenir, gerçek not saklanır ve müşteri görebilir."""
        self.login("teknisyen1")
        page = self.client.get("/talep/5")
        self.assertIn(b'name="onarim_sonucu"', page.data)
        for value in ("", "  ", "\t\n", "x" * 1001):
            self.assertEqual(self.post("/talep/5/tamamla", onarim_sonucu=value).status_code, 400)
            self.assertEqual(self.row(5)["durum"], "IN_REPAIR")
            self.assertIsNone(self.row(5)["onarim_sonucu"])
        note = "Fan değiştirildi. Çalışma ve sıcaklık kontrolleri yapıldı."
        self.step(5, "tamamla", "REPAIRED", onarim_sonucu=note)
        self.assertEqual(self.row(5)["onarim_sonucu"], note)
        self.login("musteri4")
        page = self.client.get("/talep/5").data
        self.assertIn(note.encode(), page)
        self.assertNotIn("Ahmet Aydın".encode(), page)
        self.assertNotIn(b"<dt>Teknisyen</dt>", page)
        self.login("gorevli1")
        self.assertIn(note.encode(), self.client.get("/talep/5").data)

    def test_18_reassignment_preserves_work_and_quote(self):
        """FR-02: sadece görevli atamayı değiştirir; teklif ve aşama korunur."""
        self.login("teknisyen1")
        self.assertEqual(self.post("/talep/5/yeniden_ata", teknisyen_id=2).status_code, 403)
        self.login("gorevli2")
        before = self.row(5)
        self.assertEqual(self.post("/talep/5/yeniden_ata", teknisyen_id=1).status_code, 400)
        self.assertEqual(self.post("/talep/5/yeniden_ata", teknisyen_id=999).status_code, 400)
        self.step(5, "yeniden_ata", "IN_REPAIR", teknisyen_id=2)
        after = self.row(5)
        self.assertEqual(after["teknisyen_id"], 2)
        self.assertEqual(after["atayan_gorevli_id"], 2)
        for col in ("inceleme_sonucu", "teklif_tutari", "teklif_tarihi", "teklif_karari", "teklif_teknisyen_id"):
            self.assertEqual(before[col], after[col])
        self.login("teknisyen1")
        self.assertEqual(self.client.get("/talep/5").status_code, 403)
        self.assertEqual(self.post("/talep/5/tamamla", onarim_sonucu="not").status_code, 403)
        page = self.client.get("/sorgular").data.decode()
        self.assertIn("Aktarıldı", page)
        self.login("teknisyen2")
        self.assertEqual(self.client.get("/talep/5").status_code, 200)
        report = self.client.get("/sorgular").data.decode()
        first, second = report.split("Verdiğim fiyat teklifleri", 1)
        self.assertIn('data-request-id="5"',first)
        self.assertNotIn('data-request-id="5"',second)
        self.step(5, "tamamla", "REPAIRED", onarim_sonucu="Fan yenilendi ve test edildi.")
        self.login("gorevli1")
        self.assertEqual(self.post("/talep/5/yeniden_ata", teknisyen_id=1).status_code, 409)
        self.assertEqual(self.row(5)["teknisyen_id"], 2)
        self.assertEqual(self.post("/talep/8/yeniden_ata", teknisyen_id=2).status_code, 409)
        self.assertEqual(self.post("/talep/7/yeniden_ata", teknisyen_id=2).status_code, 409)

    def test_19_reassignment_before_quote(self):
        self.login("gorevli1")
        self.step(2, "yeniden_ata", "ASSIGNED", teknisyen_id=2)
        self.login("teknisyen2")
        self.step(2, "incele", "ASSIGNED", inceleme="Bağlantı kontrolü gerekli.")
        self.step(2, "teklif", "AWAITING_APPROVAL", tutar="500")
        self.assertEqual(self.row(2)["teklif_teknisyen_id"], 2)
        self.login("gorevli1")
        self.step(2, "yeniden_ata", "AWAITING_APPROVAL", teknisyen_id=1)
        self.assertEqual(self.row(2)["teklif_teknisyen_id"], 2)
        self.assertEqual(self.row(2)["teklif_tutari"], 500)

    def test_21_address_selection_and_privacy(self):
        """Adres eklemeden kayıtlı adres yok; seçilen adres sadece yetkiliye görünür."""
        self.login("musteri1")
        page = self.client.get("/talep/yeni").data.decode()
        self.assertNotIn("Kayıtlı adresleriniz", page)
        self.assertIn("Sonraki işlemlerim için adresimi kaydet", page)
        self.assertIn("+ Yeni adres ekle", page)
        self.assertIn("Adresi kaydet", page)
        fields = dict(marka="Apple", model="iPad Pro 11 inç", ariza="Şarj olmuyor")
        self.assertEqual(self.post("/talep/yeni", **fields).status_code, 400)
        self.assertEqual(self.post("/talep/yeni", **fields, adres_secimi="yeni:0", yeni_adres=" ", adres_turu="Ev").status_code, 400)
        self.assertEqual(self.post("/talep/yeni", **fields, adres_secimi="yeni:0", yeni_adres="Geçici adres", adres_turu="Diğer").status_code, 302)
        self.assertEqual(self.row(10)["teslimat_adresi"], "Geçici adres")
        self.assertEqual(self.count("SELECT count(*) FROM Musteri_Adresi WHERE musteri_id=1"), 0)
        self.assertNotIn("Kayıtlı adresleriniz", self.client.get("/talep/yeni").data.decode())
        self.assertEqual(self.post("/talep/yeni", **fields, adres_secimi="yeni:0", yeni_adres="İş adresim", adres_turu="İş", adres_kaydet="0").status_code, 302)
        self.assertEqual(self.count("SELECT count(*) FROM Musteri_Adresi WHERE musteri_id=1"), 1)
        self.assertIn("Kayıtlı adresleriniz", self.client.get("/talep/yeni").data.decode())
        with sqlite3.connect(self.path) as db:
            aid = db.execute("SELECT adres_id FROM Musteri_Adresi WHERE musteri_id=1").fetchone()[0]
        self.assertEqual(self.post("/talep/yeni", **fields, adres_secimi=f"kayitli:{aid}").status_code, 302)
        self.assertEqual(self.row(12)["teslimat_adresi"], "İş adresim")
        self.assertEqual(self.row(12)["teslimat_adresi_turu"], "İş")
        with sqlite3.connect(self.path) as db:
            db.execute("UPDATE Musteri_Adresi SET adres='Değişen adres' WHERE adres_id=?", (aid,))
        self.assertEqual(self.row(12)["teslimat_adresi"], "İş adresim")
        self.assertIn("İş adresim".encode(), self.client.get("/talep/12").data)
        self.login("gorevli1")
        self.assertIn("Cihaz modeli".encode(), self.client.get("/talep/12").data)
        self.assertIn("İş adresim".encode(), self.client.get("/talep/12").data)
        self.step(12, "cihaz_al", "CREATED")
        self.step(12, "ata", "ASSIGNED", teknisyen_id=1)
        self.login("teknisyen1")
        self.assertNotIn("İş adresim".encode(), self.client.get("/talep/12").data)
        self.login("musteri2")
        self.assertEqual(self.post("/talep/yeni", **fields, adres_secimi=f"kayitli:{aid}").status_code, 400)

    def test_22_rejected_device_return(self):
        """Ret durumunu değiştirmeden fiziksel iade kaydedilir."""
        self.login("musteri2")
        self.step(3, "ret", "REJECTED")
        self.assertIn("Cihazın iadesi bekleniyor".encode(), self.client.get("/talep/3").data)
        self.assertEqual(self.post("/talep/3/iade", teslim_kodu="0000").status_code, 403)
        self.login("gorevli1")
        self.assertEqual(self.post("/talep/3/iade", teslim_kodu="1234").status_code, 400)
        self.assertIsNone(self.row(3)["iade_tarihi"])
        self.assertEqual(self.post("/talep/6/iade", teslim_kodu="0000").status_code, 409)
        self.step(3, "iade", "REJECTED", teslim_kodu="0000")
        self.assertIsNotNone(self.row(3)["iade_tarihi"])
        self.assertIsNone(self.row(3)["teslim_tarihi"])
        self.assertEqual(self.post("/talep/3/iade", teslim_kodu="0000").status_code, 409)
        self.login("musteri2")
        self.assertIn("Cihaz iade edildi".encode(), self.client.get("/talep/3").data)

    def test_23_device_receipt_sql_and_ui(self):
        self.login("gorevli1")
        self.assertIn("Cihaz servise ulaştı".encode(), self.client.get("/talep/1").data)
        self.assertNotIn(b"Teknisyen ata</button>", self.client.get("/talep/1").data)
        with sqlite3.connect(self.path) as db:
            db.execute("PRAGMA foreign_keys=ON")
            for query in (
                "UPDATE Servis_Talebi SET teknisyen_id=1, atayan_gorevli_id=1, durum='ASSIGNED' WHERE talep_id=1",
                "UPDATE Servis_Talebi SET cihaz_alindi=0 WHERE talep_id=2",
                "UPDATE Servis_Talebi SET iade_tarihi=CURRENT_TIMESTAMP WHERE talep_id=3"
            ):
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute(query)
        self.step(1, "cihaz_al", "CREATED")
        self.assertIn(b"Teknisyen ata</button>", self.client.get("/talep/1").data)
        self.step(1, "ata", "ASSIGNED", teknisyen_id=1)

    def test_24_registration_without_automatic_address(self):
        self.client.get("/kayit")
        data = dict(ad="Ada", soyad="Test", telefon="05551234567", e_posta="ada@example.test",
                    parola="Parola123!", parola_tekrar="Parola123!")
        self.assertEqual(self.post("/kayit", **data).status_code, 302)
        self.assertEqual(self.count("SELECT count(*) FROM Musteri_Adresi WHERE musteri_id=5"), 0)
        self.assertNotIn("Kayıtlı adresleriniz", self.client.get("/talep/yeni").data.decode())
        self.assertEqual(self.post("/talep/yeni", marka="Apple", model="iPad Air", ariza="Ses gelmiyor",
                                   adres_secimi="yeni:0", yeni_adres="Ev adresi", adres_turu="Ev").status_code, 302)
        self.assertEqual(self.count("SELECT count(*) FROM Musteri_Adresi WHERE musteri_id=5"), 0)

    def test_25_multiple_addresses_and_optional_save(self):
        self.login("musteri1")
        fields = dict(marka="Apple", model="iPad", ariza="Test", yeni_adres=["Ev adresim", "İş adresim", "Geçici adres"],
                      adres_turu=["Ev", "İş", "Diğer"], adres_secimi="yeni:2", adres_kaydet=["0","1"])
        self.assertEqual(self.post("/talep/yeni", **fields).status_code, 302)
        self.assertEqual(self.row(10)["teslimat_adresi"], "Geçici adres")
        self.assertEqual(self.row(10)["teslimat_adresi_turu"], "Diğer")
        self.assertEqual(self.count("SELECT count(*) FROM Musteri_Adresi WHERE musteri_id=1"), 2)
        page = self.client.get("/talep/yeni").data.decode()
        self.assertIn("Ev adresim", page)
        self.assertIn("İş adresim", page)
        self.assertNotIn("Geçici adres", page)
        self.assertEqual(self.post("/talep/yeni", **fields).status_code, 302)
        self.assertEqual(self.count("SELECT count(*) FROM Musteri_Adresi WHERE musteri_id=1"), 2)
        for changes in ({"adres_turu":["Ev"]}, {"adres_turu":["Ev","İş","Hatalı"]},
                        {"adres_secimi":"yeni:9"}, {"yeni_adres":["Ev adresim","İş adresim"," "]},
                        {"adres_secimi":"kayitli:999"}, {"yeni_adres":["x"]*11,"adres_turu":["Ev"]*11}):
            self.assertEqual(self.post("/talep/yeni", **{**fields, **changes}).status_code, 400)
        self.assertEqual(self.count("SELECT count(*) FROM Musteri_Adresi WHERE musteri_id=1"), 2)

    def test_26_internal_confirmation_dialogs(self):
        """Cihaz kabulü ve teklif reddi sitedeki onay formuyla gösterilir."""
        self.login("gorevli1")
        page = self.client.get("/talep/1").data.decode()
        self.assertIn('<dialog class="confirm-modal"', page)
        self.assertIn('data-open-confirm', page)
        self.assertIn('Vazgeç', page)
        self.assertIn('Teslim aldım', page)
        self.assertNotIn('return confirm(', page)
        self.assertEqual(self.row(1)["cihaz_alindi"], 0)
        self.login("musteri2")
        page = self.client.get("/talep/3").data.decode()
        self.assertIn('<dialog class="confirm-modal"', page)
        self.assertIn('Fiyat teklifini reddet', page)
        self.assertNotIn('return confirm(', page)
        self.assertEqual(self.row(3)["durum"], "AWAITING_APPROVAL")

    def test_27_demo_emails_and_duplicate_open_request(self):
        """Demo e-postaları ve aynı fiziksel cihaz için ikinci açık talep kontrolü."""
        self.login("gorevli1")
        self.assertIn(b"musteri1@example.test", self.client.get("/talep/1").data)
        self.login("musteri2")
        fields = dict(marka="Samsung", model="Galaxy S24", seri_numarasi="sr1003", ariza="Yeni arıza",
                      adres_secimi="yeni:0", yeni_adres="Test adresi", adres_turu="Ev", adres_kaydet="0")
        before = self.count("SELECT count(*) FROM Servis_Talebi")
        address_count = self.count("SELECT count(*) FROM Musteri_Adresi")
        response = self.post("/talep/yeni", **fields)
        self.assertEqual(response.status_code, 409)
        self.assertIn(b'href="/talep/3"', response.data)
        self.assertNotIn(b"alert(", response.data)
        self.assertEqual(self.count("SELECT count(*) FROM Servis_Talebi"), before)
        self.assertEqual(self.count("SELECT count(*) FROM Musteri_Adresi"), address_count)
        self.step(3, "ret", "REJECTED")
        self.assertEqual(self.post("/talep/yeni", **fields).status_code, 302)
        self.assertEqual(self.row(10)["cihaz_id"], 3)
        self.assertEqual(self.post("/talep/yeni", **fields).status_code, 409)
        self.assertEqual(self.post("/talep/yeni", **{**fields, "seri_numarasi":"SR-NEW"}).status_code, 302)
        self.assertNotEqual(self.row(11)["cihaz_id"], 3)

    def test_20_repair_and_reassignment_sql_constraints(self):
        with sqlite3.connect(self.path) as db:
            db.execute("PRAGMA foreign_keys=ON")
            for sql in (
                "UPDATE Servis_Talebi SET durum='REPAIRED' WHERE talep_id=5",
                "UPDATE Servis_Talebi SET durum='REPAIRED', onarim_sonucu='  ' WHERE talep_id=5",
                "UPDATE Servis_Talebi SET onarim_sonucu='degisti' WHERE talep_id=6",
                "UPDATE Servis_Talebi SET teknisyen_id=2 WHERE talep_id=6",
                "UPDATE Servis_Talebi SET teklif_teknisyen_id=2 WHERE talep_id=5"
            ):
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute(sql)
            db.execute("UPDATE Servis_Talebi SET teknisyen_id=2 WHERE talep_id=5")
            self.assertEqual(db.execute("SELECT teknisyen_id, teklif_teknisyen_id FROM Servis_Talebi WHERE talep_id=5").fetchone(), (2,1))


if __name__ == "__main__":
    unittest.main(verbosity=2)
