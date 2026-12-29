-- 1. Ahmet Aydin'a (teknisyen_id = 1) atanmis acik servis talepleri
-- DELIVERED ve REJECTED disindaki durumlar aciktir.
SELECT s.talep_id, m.ad || ' ' || m.soyad AS musteri,
       c.marka || ' ' || c.model AS cihaz, s.ariza_aciklamasi, s.durum
FROM Servis_Talebi s
JOIN Cihaz c ON s.cihaz_id = c.cihaz_id
JOIN Musteri m ON c.musteri_id = m.musteri_id
WHERE s.teknisyen_id = 1 AND s.durum NOT IN ('DELIVERED', 'REJECTED')
ORDER BY s.talep_id;

-- 2. Musteri karari bekleyen fiyat teklifleri
SELECT s.talep_id, m.ad || ' ' || m.soyad AS musteri,
       c.marka || ' ' || c.model AS cihaz, s.teklif_tutari, s.teklif_tarihi
FROM Servis_Talebi s
JOIN Cihaz c ON s.cihaz_id = c.cihaz_id
JOIN Musteri m ON c.musteri_id = m.musteri_id
WHERE s.durum = 'AWAITING_APPROVAL' AND s.teklif_karari = 'PENDING'
ORDER BY s.talep_id;
