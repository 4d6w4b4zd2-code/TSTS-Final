"""Final rapor modülü: önceden belirlenen TC06-TC12."""
import re
import sqlite3
import tempfile
import unittest
from pathlib import Path
from app import create_app, veritabani_olustur


class RaporTestleri(unittest.TestCase):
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

    def snapshot(self):
        with sqlite3.connect(self.path) as db:
            return db.execute("SELECT * FROM Servis_Talebi ORDER BY talep_id").fetchall()

    def rapor(self, **filters):
        return self.client.get("/rapor", query_string=filters)

    def check_report(self, response, expected_ids, tc):
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        ids = [int(i) for i in re.findall(r'data-request-id="(\d+)"', html)]
        count = int(re.search(r'id="rapor-sayi">(\d+) kayıt', html).group(1))
        print(f"{tc}: HTTP {response.status_code}; ID={ids}; kayıt={count}", flush=True)
        self.assertEqual(set(ids), set(expected_ids))
        self.assertEqual(count, len(expected_ids))
        self.assertEqual(len(ids), count)
        if not expected_ids:
            self.assertIn('id="rapor-bos"', html)

    def test_TC06_combined_filters(self):
        self.login("gorevli1")
        self.check_report(self.rapor(durum="AWAITING_APPROVAL", baslangic="2026-12-01",
                          bitis="2026-12-03"), [3], "TC06")

    def test_TC07_empty(self):
        self.login("gorevli1")
        self.check_report(self.rapor(durum="DELIVERED", baslangic="2026-12-01",
                          bitis="2026-12-03"), [], "TC07")

    def test_TC08_inclusive_day(self):
        with sqlite3.connect(self.path) as db:
            db.execute("UPDATE Servis_Talebi SET olusturma_tarihi=? WHERE talep_id=9",
                       ("2026-12-05 23:59:59",))
        self.login("gorevli1")
        self.check_report(self.rapor(durum="AWAITING_APPROVAL", baslangic="2026-12-05",
                          bitis="2026-12-05"), [9], "TC08")

    def test_TC09_invalid_filters(self):
        self.login("gorevli1")
        before = self.snapshot()
        for filters in ({"durum": "invalid"}, {"durum": "' OR 1=1 --"},
                        {"baslangic": "2026-02-30"}, {"baslangic": "2026-12-05", "bitis": "2026-12-01"}):
            with self.subTest(filters=filters):
                r = self.rapor(**filters)
                print(f"TC09: {filters} -> HTTP {r.status_code}; hata alanı: {'id="rapor-hata"' in r.get_data(as_text=True)}", flush=True)
                self.assertEqual(r.status_code, 400)
                self.assertIn('id="rapor-hata"', r.get_data(as_text=True))
        self.assertEqual(before, self.snapshot())

    def test_TC10_role_access(self):
        r = self.rapor()
        print(f"TC10: oturumsuz {r.status_code}", flush=True)
        self.assertEqual(r.status_code, 302)
        for user in ("musteri1", "teknisyen1"):
            self.login(user)
            r = self.rapor()
            print(f"TC10: {user} {r.status_code}", flush=True)
            self.assertEqual(r.status_code, 403)

    def test_TC11_approval_changes_report(self):
        filters = dict(durum="AWAITING_APPROVAL", baslangic="2026-12-01", bitis="2026-12-05")
        self.login("gorevli1")
        self.check_report(self.rapor(**filters), [3, 9], "TC11 önce")
        self.login("musteri2")
        self.assertEqual(self.post("/talep/3/kabul").status_code, 302)
        with sqlite3.connect(self.path) as db:
            state = db.execute("SELECT durum FROM Servis_Talebi WHERE talep_id=3").fetchone()[0]
        self.assertEqual(state, "APPROVED")
        self.login("gorevli1")
        self.check_report(self.rapor(**filters), [9], "TC11 sonra")
        print(f"TC11: DB talep 3={state}", flush=True)

    def test_TC12_unfiltered_read_only(self):
        self.login("gorevli1")
        before = self.snapshot()
        self.check_report(self.rapor(), list(range(1, 10)), "TC12")
        self.assertEqual(before, self.snapshot())
        print("TC12: DB kayıtları aynı", flush=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
