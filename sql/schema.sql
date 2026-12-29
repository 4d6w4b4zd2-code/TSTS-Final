PRAGMA foreign_keys = ON;

CREATE TABLE Musteri (
    musteri_id INTEGER PRIMARY KEY,
    ad TEXT NOT NULL,
    soyad TEXT NOT NULL,
    telefon TEXT NOT NULL,
    e_posta TEXT COLLATE NOCASE,
    adres TEXT,
    adres2 TEXT,
    parola_hash TEXT
);
CREATE UNIQUE INDEX musteri_eposta_unique ON Musteri(e_posta COLLATE NOCASE);

-- ADRES TABLOSU
CREATE TABLE IF NOT EXISTS Musteri_Adresi (
    adres_id INTEGER PRIMARY KEY,
    musteri_id INTEGER NOT NULL REFERENCES Musteri(musteri_id),
    adres TEXT NOT NULL CHECK (length(trim(adres)) BETWEEN 1 AND 500),
    tur TEXT NOT NULL CHECK (tur IN ('Ev','İş','Diğer')),
    UNIQUE (musteri_id, adres, tur)
);
-- ADRES TABLOSU SONU

CREATE TABLE Teknisyen (
    teknisyen_id INTEGER PRIMARY KEY,
    ad TEXT NOT NULL,
    soyad TEXT NOT NULL
);

CREATE TABLE Servis_Gorevlisi (
    gorevli_id INTEGER PRIMARY KEY,
    ad TEXT NOT NULL,
    soyad TEXT NOT NULL
);

CREATE TABLE Cihaz (
    cihaz_id INTEGER PRIMARY KEY,
    musteri_id INTEGER NOT NULL REFERENCES Musteri(musteri_id),
    cihaz_turu TEXT NOT NULL,
    marka TEXT NOT NULL,
    model TEXT NOT NULL,
    seri_numarasi TEXT UNIQUE
);

CREATE TABLE Servis_Talebi (
    talep_id INTEGER PRIMARY KEY,
    cihaz_id INTEGER NOT NULL REFERENCES Cihaz(cihaz_id),
    teknisyen_id INTEGER REFERENCES Teknisyen(teknisyen_id),
    atayan_gorevli_id INTEGER REFERENCES Servis_Gorevlisi(gorevli_id),
    ariza_aciklamasi TEXT NOT NULL,
    inceleme_sonucu TEXT,
    onarim_sonucu TEXT,
    durum TEXT NOT NULL DEFAULT 'CREATED'
        CHECK (durum IN ('CREATED','ASSIGNED','AWAITING_APPROVAL','APPROVED',
                         'IN_REPAIR','REPAIRED','DELIVERED','REJECTED')),
    olusturma_tarihi TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    teslim_tarihi TEXT,
    cihaz_alindi INTEGER NOT NULL DEFAULT 0 CHECK (cihaz_alindi IN (0,1)),
    teslimat_adresi TEXT,
    teslimat_adresi_turu TEXT CHECK (teslimat_adresi_turu IN ('Ev','İş','Diğer')),
    iade_tarihi TEXT,
    teklif_tutari REAL CHECK (teklif_tutari IS NULL OR
        (typeof(teklif_tutari) IN ('integer','real') AND teklif_tutari >= 0)),
    teklif_tarihi TEXT,
    teklif_teknisyen_id INTEGER REFERENCES Teknisyen(teknisyen_id),
    teklif_karari TEXT CHECK (teklif_karari IN ('PENDING','ACCEPTED','REJECTED')),
    karar_tarihi TEXT,

    -- Atama ve inceleme kontrolu
    CHECK ((durum = 'CREATED' AND teknisyen_id IS NULL AND atayan_gorevli_id IS NULL
            AND inceleme_sonucu IS NULL)
        OR (durum <> 'CREATED' AND teknisyen_id IS NOT NULL AND atayan_gorevli_id IS NOT NULL)),
    CHECK (durum IN ('CREATED','ASSIGNED') OR
           (inceleme_sonucu IS NOT NULL AND length(trim(inceleme_sonucu)) > 0)),

    -- Teklif ve musteri karari, talep durumuyla uyumlu olmali.
    CHECK (
        (durum IN ('CREATED','ASSIGNED') AND teklif_tutari IS NULL
         AND teklif_tarihi IS NULL AND teklif_karari IS NULL AND karar_tarihi IS NULL)
        OR (durum = 'AWAITING_APPROVAL' AND teklif_tutari IS NOT NULL
            AND teklif_tarihi IS NOT NULL AND teklif_karari IS 'PENDING' AND karar_tarihi IS NULL)
        OR (durum IN ('APPROVED','IN_REPAIR','REPAIRED','DELIVERED')
            AND teklif_tutari IS NOT NULL AND teklif_tarihi IS NOT NULL
            AND teklif_karari IS 'ACCEPTED' AND karar_tarihi IS NOT NULL)
        OR (durum = 'REJECTED' AND teklif_tutari IS NOT NULL AND teklif_tarihi IS NOT NULL
            AND teklif_karari IS 'REJECTED' AND karar_tarihi IS NOT NULL)
    ),
    CHECK ((durum = 'DELIVERED' AND teslim_tarihi IS NOT NULL)
        OR (durum <> 'DELIVERED' AND teslim_tarihi IS NULL))
);

-- Yeni talepler olusturuldu durumundan baslar.
CREATE TRIGGER yeni_talep_kontrol
BEFORE INSERT ON Servis_Talebi
WHEN NEW.durum <> 'CREATED'
BEGIN
    SELECT RAISE(ABORT, 'Yeni talep CREATED olmalidir.');
END;

-- Durumlarin sirasi ve musteri onayi olmadan onarim yapilmamasi.
CREATE TRIGGER durum_gecisi_kontrol
BEFORE UPDATE OF durum ON Servis_Talebi
WHEN NEW.durum <> OLD.durum AND NOT (
    (OLD.durum = 'CREATED' AND NEW.durum = 'ASSIGNED') OR
    (OLD.durum = 'ASSIGNED' AND NEW.durum = 'AWAITING_APPROVAL') OR
    (OLD.durum = 'AWAITING_APPROVAL' AND NEW.durum IN ('APPROVED','REJECTED')) OR
    (OLD.durum = 'APPROVED' AND NEW.durum = 'IN_REPAIR') OR
    (OLD.durum = 'IN_REPAIR' AND NEW.durum = 'REPAIRED') OR
    (OLD.durum = 'REPAIRED' AND NEW.durum = 'DELIVERED')
)
BEGIN
    SELECT RAISE(ABORT, 'Gecersiz durum gecisi.');
END;

-- Olusturulan teklifin tutari ve tarihi degistirilemez.
CREATE TRIGGER teklif_kontrol
BEFORE UPDATE ON Servis_Talebi
WHEN OLD.teklif_tutari IS NOT NULL AND
    (NEW.teklif_tutari IS NOT OLD.teklif_tutari OR NEW.teklif_tarihi IS NOT OLD.teklif_tarihi)
BEGIN
    SELECT RAISE(ABORT, 'Fiyat teklifi degistirilemez.');
END;

-- SON SURUM KURALLARI
-- Teslime hazir olmadan once ayni durumda teknisyen degistirilebilir.
CREATE TRIGGER atama_kontrol
BEFORE UPDATE ON Servis_Talebi
WHEN OLD.teknisyen_id IS NOT NULL AND
     (NEW.teknisyen_id IS NOT OLD.teknisyen_id OR
      NEW.atayan_gorevli_id IS NOT OLD.atayan_gorevli_id)
     AND NOT (OLD.durum IN ('ASSIGNED','AWAITING_APPROVAL','APPROVED','IN_REPAIR')
          AND NEW.durum = OLD.durum AND NEW.teknisyen_id IS NOT NULL
          AND NEW.teknisyen_id IS NOT OLD.teknisyen_id
          AND NEW.atayan_gorevli_id IS NOT NULL)
BEGIN
    SELECT RAISE(ABORT, 'Bu durumda teknisyen degistirilemez.');
END;

-- Teklifi hazirlayan teknisyenin kimligi sonradan degismez.
CREATE TRIGGER teklif_sahibi_kontrol
BEFORE UPDATE ON Servis_Talebi
WHEN (NEW.teklif_tutari IS NULL AND NEW.teklif_teknisyen_id IS NOT NULL)
     OR (OLD.teklif_tutari IS NULL AND NEW.teklif_tutari IS NOT NULL
         AND (NEW.teklif_teknisyen_id IS NULL OR NEW.teklif_teknisyen_id IS NOT NEW.teknisyen_id))
     OR (OLD.teklif_tutari IS NOT NULL
         AND NEW.teklif_teknisyen_id IS NOT OLD.teklif_teknisyen_id)
BEGIN
    SELECT RAISE(ABORT, 'Teklif sahibi degistirilemez.');
END;

-- Onarim tamamlandiginda bos olmayan sonuc notu zorunludur.
CREATE TRIGGER onarim_sonucu_kontrol
BEFORE UPDATE ON Servis_Talebi
WHEN (OLD.durum = 'IN_REPAIR' AND NEW.durum = 'REPAIRED'
      AND (NEW.onarim_sonucu IS NULL OR
           length(trim(NEW.onarim_sonucu, char(9)||char(10)||char(13)||' ')) = 0
           OR length(NEW.onarim_sonucu) > 1000))
     OR (NEW.onarim_sonucu IS NOT OLD.onarim_sonucu
         AND NOT (OLD.durum = 'IN_REPAIR' AND NEW.durum = 'REPAIRED'))
BEGIN
    SELECT RAISE(ABORT, 'Onarim sonucu kaydedilmelidir.');
END;

-- Cihaz servise fiziksel olarak ulasmadan teknisyen atanamaz.
CREATE TRIGGER cihaz_kabul_kontrol
BEFORE UPDATE ON Servis_Talebi
WHEN (NEW.durum <> 'CREATED' AND NEW.cihaz_alindi <> 1)
     OR (OLD.cihaz_alindi = 1 AND NEW.cihaz_alindi <> 1)
     OR (OLD.cihaz_alindi = 0 AND NEW.cihaz_alindi = 1 AND OLD.durum <> 'CREATED')
BEGIN
    SELECT RAISE(ABORT, 'Cihaz kabul edilmeden atama yapilamaz.');
END;

-- Reddedilen talep kapali kalir. Fiziksel iade ayri bir bilgi olarak saklanir.
CREATE TRIGGER iade_kontrol
BEFORE UPDATE ON Servis_Talebi
WHEN (NEW.iade_tarihi IS NOT OLD.iade_tarihi
      AND (OLD.durum <> 'REJECTED' OR NEW.durum <> 'REJECTED'
           OR OLD.iade_tarihi IS NOT NULL OR NEW.iade_tarihi IS NULL))
BEGIN
    SELECT RAISE(ABORT, 'Iade yalnizca reddedilen talebe bir kez kaydedilebilir.');
END;
