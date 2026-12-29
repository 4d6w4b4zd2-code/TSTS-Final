PRAGMA foreign_keys = ON;
BEGIN TRANSACTION;

-- Temsili demo e-postalari; hesapta baslangicta kayitli adres yoktur.
INSERT INTO Musteri (musteri_id, ad, soyad, telefon, e_posta) VALUES
    (1, 'Ali', 'Yılmaz', '05000000001', 'musteri1@example.test'),
    (2, 'Ayşe', 'Kaya', '05000000002', 'musteri2@example.test'),
    (3, 'Deniz', 'Demir', '05000000003', 'musteri3@example.test'),
    (4, 'Ece', 'Çelik', '05000000004', 'musteri4@example.test');

INSERT INTO Teknisyen VALUES
    (1, 'Ahmet', 'Aydın'),
    (2, 'Mehmet', 'Koç');

INSERT INTO Servis_Gorevlisi VALUES
    (1, 'Elif', 'Arslan'),
    (2, 'Burak', 'Yıldız');

INSERT INTO Cihaz VALUES
    (1, 1, 'Telefon', 'Apple', 'iPhone 15', 'SR1001'),
    (2, 1, 'Laptop', 'Lenovo', 'IdeaPad', 'SR1002'),
    (3, 2, 'Telefon', 'Samsung', 'Galaxy S24', 'SR1003'),
    (4, 3, 'Tablet', 'Apple', 'iPad Air', 'SR1004'),
    (5, 4, 'Laptop', 'Asus', 'Vivobook', 'SR1005'),
    (6, 2, 'Telefon', 'Xiaomi', 'Redmi Note 13', 'SR1006'),
    (7, 2, 'Telefon', 'Samsung', 'Galaxy S24', 'SR1007');

-- Once talepler acilir.
INSERT INTO Servis_Talebi (talep_id, cihaz_id, ariza_aciklamasi, olusturma_tarihi) VALUES
    (1, 1, 'Ekran kırık', '2026-12-01'),
    (2, 2, 'Bilgisayar açılmıyor', '2026-12-01'),
    (3, 3, 'Şarj olmuyor', '2026-12-02'),
    (4, 4, 'Ses gelmiyor', '2026-12-02'),
    (5, 5, 'Fan gürültüsü', '2026-12-03'),
    (6, 6, 'Batarya çabuk bitiyor', '2026-12-03'),
    (7, 1, 'Kamera arızası', '2026-12-04'),
    (8, 2, 'Klavye çalışmıyor', '2026-12-04'),
    (9, 7, 'Hoparlör arızası', '2026-12-05');

-- Eski demo taleplerinin teslimat adresi temsili olarak talepte tutulur;
-- Musteri_Adresi tablosuna otomatik adres eklenmez.
UPDATE Servis_Talebi SET teslimat_adresi_turu='Ev', teslimat_adresi='Örnek ev adresi, İstanbul';
-- Ornek kayitlarda 2-9 numarali cihazlar servise ulasmistir.
UPDATE Servis_Talebi SET cihaz_alindi=1 WHERE talep_id BETWEEN 2 AND 9;

-- 1 numarali talep CREATED olarak kalir.
UPDATE Servis_Talebi SET teknisyen_id = 1, atayan_gorevli_id = 1,
    durum = 'ASSIGNED' WHERE talep_id BETWEEN 2 AND 8;
UPDATE Servis_Talebi SET teknisyen_id = 2, atayan_gorevli_id = 2,
    durum = 'ASSIGNED' WHERE talep_id = 9;

-- 2 numarali talep ASSIGNED olarak kalir.
UPDATE Servis_Talebi SET inceleme_sonucu = CASE talep_id
    WHEN 3 THEN 'Şarj soketi arızalı'
    WHEN 4 THEN 'Ses ayarları düzeltilmeli'
    WHEN 5 THEN 'Fan değişmeli'
    WHEN 6 THEN 'Batarya değişmeli'
    WHEN 7 THEN 'Kamera modülü arızalı'
    WHEN 8 THEN 'Klavye değişmeli'
    WHEN 9 THEN 'Hoparlör değişmeli' END
WHERE talep_id BETWEEN 3 AND 9;

UPDATE Servis_Talebi SET teklif_tutari = CASE talep_id
    WHEN 3 THEN 850 WHEN 4 THEN 0 WHEN 5 THEN 1200 WHEN 6 THEN 1500
    WHEN 7 THEN 2500 WHEN 8 THEN 1000 WHEN 9 THEN 750 END,
    teklif_tarihi = '2026-12-06', teklif_teknisyen_id = teknisyen_id, teklif_karari = 'PENDING', durum = 'AWAITING_APPROVAL'
WHERE talep_id BETWEEN 3 AND 9;

-- 3 ve 9 numarali talepler musteri karari bekler.
UPDATE Servis_Talebi SET teklif_karari = 'ACCEPTED', karar_tarihi = '2026-12-07',
    durum = 'APPROVED' WHERE talep_id IN (4,5,6,8);
UPDATE Servis_Talebi SET teklif_karari = 'REJECTED', karar_tarihi = '2026-12-07',
    durum = 'REJECTED' WHERE talep_id = 7;
UPDATE Servis_Talebi SET durum = 'IN_REPAIR' WHERE talep_id IN (5,6,8);
-- Ornek demo onarim sonuclari.
UPDATE Servis_Talebi SET durum = 'REPAIRED', onarim_sonucu = CASE talep_id
    WHEN 6 THEN 'Batarya değiştirildi ve şarj kontrolü yapıldı.'
    WHEN 8 THEN 'Klavye değiştirildi. Tuşların çalışması kontrol edildi.' END
WHERE talep_id IN (6,8);
UPDATE Servis_Talebi SET durum = 'DELIVERED', teslim_tarihi = '2026-12-08' WHERE talep_id = 8;

COMMIT;
