# Teknik Servis ve Tamir Takip Sistemi

SE342 – Yazılım Testi ve Doğrulama
Teknik Servis ve Tamir Takip Sistemi
Final sürümü – 29.12.2026

1. Proje
9 Aralık'ta hazırlanan vize projesinin çalışan uygulama sürümüdür.
Servis talebi oluşturma, teknisyen atama, inceleme, fiyat teklifi, müşteri
kararı, onarım ve teslim işlemlerini içerir. Bireysel proje olduğu için
durum değişikliği geçmişi kapsam dışıdır.

2. Kurulum ve çalıştırma
Python 3.10 veya üzeri gerekir. Python ile gelen sqlite3 kütüphanesi
kullanılır. Ayrıca SQLite programı kurmak gerekmez.

Windows: ZIP dosyasını tamamen çıkartın. TSTS klasöründeki Baslat.bat
dosyasına çift tıklayın. İlk açılışta Flask kurulumu için internet gerekebilir.
Terminal açıkken http://127.0.0.1:5000 adresini tarayıcıda açın.
Uygulamayı kapatmak için terminalde Ctrl+C tuşlarına basın.

Alternatif (Windows):
    python -m venv .venv
    .venv\Scripts\python -m pip install -r requirements.txt
    .venv\Scripts\python app.py

macOS/Linux:
    python3 -m venv .venv
    .venv/bin/python -m pip install -r requirements.txt
    .venv/bin/python app.py

Önceki sürümden geçiş:
Önce eski uygulamayı kapatın. Yeni ZIP'i ayrı bir klasöre çıkartın.
Eski sürümde yaptığınız deneme kayıtlarını korumak istiyorsanız eski
TeknikServis.db dosyasını önce yedekleyin, sonra yeni TSTS klasöründeki
TeknikServis.db yerine kopyalayın. Yeni uygulama mevcut DB'yi otomatik
günceller; taleplerinizi ve cihazlarınızı silmez. Temiz demo için veritabanı olmadan başlatın; örnek kayıtlar oluşturulur.

3. Örnek kullanıcılar
Kullanıcı adı         Parola                Rol
musteri1             Tsts-musteri1!          Müşteri (Ali Yılmaz)
musteri2             Tsts-musteri2!          Müşteri (Ayşe Kaya)
musteri3             Tsts-musteri3!          Müşteri (Deniz Demir)
musteri4             Tsts-musteri4!          Müşteri (Ece Çelik)
teknisyen1           Tsts-teknisyen1!        Teknisyen (Ahmet Aydın)
teknisyen2           Tsts-teknisyen2!        Teknisyen (Mehmet Koç)
gorevli1             Tsts-gorevli1!          Servis görevlisi (Elif Arslan)
gorevli2             Tsts-gorevli2!          Servis görevlisi (Burak Yıldız)

Yeni müşteriler giriş ekranındaki Müşteri hesabı oluştur bağlantısından
kayıt olabilirler. Kayıtta ad, soyad, telefon, e-posta ve parola alınır.
Adres, yeni servis talebi sırasında istenir ve hesap açılırken otomatik
kaydedilmez. Parola düz metin olarak değil, hash olarak saklanır.
Müşteri yeni kaydıyla e-posta ve parola kullanarak tekrar giriş yapabilir.
Hazır demo hesapları da çalışmaya devam eder.

Bu sürüm yerel bir eğitim demosudur. Demo personel ve örnek müşteri
parolaları bilinir; uygulama internette yayınlanmak veya gerçek müşteri
bilgilerinin saklanması için tasarlanmamıştır. E-posta/telefon sahipliği
doğrulaması ve parola sıfırlama kapsam dışındadır.

4. Hızlı demo
- musteri1 ile girin veya yeni bir müşteri hesabı oluşturun.
- Yeni servis talebi düğmesiyle marka, model, isteğe bağlı seri numarası ve
  arıza açıklamasını girin. Kayıtlı adresiniz varsa seçebilirsiniz.
  Yoksa Yeni adres ekle düğmesine basın. Açık adresi, türünü belirleyip
  Adresi kaydet düğmesine basın. Aynı formda birden fazla adres
  eklenebilir; teslimat için tek adres seçilir. Sonraki işlemlerim için
  adresimi kaydet kutusu işaretlenmiş adresler talep oluşturulduğunda
  hesabınıza eklenir; işaretlenmemiş seçili adres sadece talepte saklanır.
  Teslimat adresi olmadan talep oluşturulamaz.
  Bildirilen cihazın modeli talep başlığıdır.
- Cihazın servise fiziksel olarak ulaşması beklenir. Çıkış yapıp gorevli1
  ile girin. Talebi açıp Cihaz servise ulaştı düğmesine basın. Ardından
  Ahmet Aydın'ı atayın. Cihaz kabul edilmeden atama yapılamaz.
- teknisyen1 ile girin. İnceleme sonucunu yazın, kaydedin, teklif oluşturun.
- Talebi oluşturan müşteri hesabıyla giriş yapın. Fiyat verildi durumunda
  Teklifi görüntüle bağlantısına basın ve teklifi kabul edin.
- teknisyen1 ile girip onarımı başlatın. Onarım sonucu alanında yapılan
  işlemleri yazın ve onarımı tamamlayın. Boş notla tamamlanamaz.
- Gerekirse gorevli1 ile talebi açıp Teknisyeni değiştir düğmesiyle başka
  bir teknisyene aktarın. Teslime hazır ve kapalı taleplerde atama değişmez.
- gorevli1 ile girin. Teslime hazır talebi açın, Teslimi kaydet düğmesine
  basın ve müşteriden alınan dört haneli kodu girin. Demo kodu: 0000.
  Yanlış veya boş kod teslimatı gerçekleştirmez.
- Teslim edilen ve reddedilen talepler Kapalı talepler altında yer alır.
- Ret yolunu denemek için musteri2 ile 3 numaralı bekleyen talebi reddedin.
  Talep kapanır. gorevli1 ile Kapalı talepler bölümünden cihazın
  iadesini kaydedin; yine 0000 demo kodu kullanılır. Durum REJECTED kalır.
- gorevli1 ile Sorgular sayfasında açık talepleri ve müşteri kararı bekleyen
  teklifleri görebilirsiniz. Başlangıçta Ahmet Aydın için 5 açık talep,
  toplam 2 bekleyen teklif bulunmaktadır.
- teknisyen1/2 ile aynı ekran yalnızca ilgili teknisyenin kendi taleplerini
  ve hazırladığı teklifleri gösterir.

5. Dosyalar
app.py: Flask uygulaması, oturum, rol ve durum kontrolleri, SQL işlemleri.
templates/: Jinja HTML sayfaları.
static/style.css: Arayüz.
TeknikServis.db: İlk açılışta SQL dosyalarından otomatik oluşturulur; depoda kişisel kayıt veya veritabanı dosyası yer almaz.
sql/schema.sql: Tablolar, kısıtlar ve tetikleyiciler.
sql/seed.sql: Örnek kayıtlar.
sql/queries.sql: Vizede istenen iki sorgu.
test_app.py: Ayrı geçici veritabanında çalışan otomatik ön kontroller.
test_final.py: Yeni filtreli rapor modülü için yedi otomatik test.
Guncelleme_Notlari.txt: Vize tasarımından sonraki değişiklikler.
Baslat.bat: Windows'ta kurulum ve başlatma yardımcısı.

6. Veritabanı ve iş kuralları
Musteri, Cihaz, Teknisyen, Servis_Gorevlisi, Servis_Talebi olmak üzere
beş ana tablo korunmuştur. Musteri tablosuna e_posta ve parola_hash
eklenmiştir; eski adres ve adres2 sütunları geriye uyumluluk için
korunmaktadır. Musteri_Adresi tablosu müşterinin birden fazla kayıtlı
adresini saklar (adres_id, musteri_id, adres, tur). Eski adresler yeni
tabloya bir kez aktarılır; türü bilinmeyen eski adresler Diğer olur. E-posta benzersizdir. Demo müşterilerinde musteri1@example.test gibi
temsili e-posta adresleri vardır; demo girişleri hâlâ kullanıcı adı/parolayla yapılır.
Yeni demo hesaplarında kayıtlı teslimat adresi yoktur. Örnek eski
taleplerin teslimat adresleri talep kayıtlarında korunur.
Her talep bir cihazla ilişkilidir. Cihaz türü ekranda sorulmaz; eski
veritabanının zorunlu alanı olduğu için yeni cihazlarda Belirtilmedi yazılır.
Kendi cihazının aynı seri numarası ile tekrar bildirilmesi durumunda
marka/model eşleşiyorsa aynı cihaz kaydı kullanılır. Başka müşterinin
cihazı kullanılamaz. Aynı seri numaralı cihazın açık talebi varsa ikinci
talep oluşturulmaz; sayfa içi uyarı mevcut talebe bağlantı verir. Seri
numarası olmadan cihazın fiziksel kimliği doğrulanamadığı için bu kontrol
uygulanmaz. Seri numarası girilmemiş yeni cihaz ayrı kaydedilir. Önceki
sürümde oluşmuş açık mükerrer talepler otomatik silinmez.

Servis görevlisi, ASSIGNED, AWAITING_APPROVAL, APPROVED ve IN_REPAIR
durumlarında teknisyeni değiştirebilir. Teknisyen, teslime hazır veya
kapalı taleplerde değiştirilemez. İnceleme sonucu, teklif ve mevcut durum
korunur. Bir talebe aynı anda tek teknisyen atanır. Müşteri atanan
teknisyenin adını göremez.
Teklif bir kez oluşturulur ve sıfır TL olabilir. İlk teklifin sahibi
teklif_teknisyen_id alanında korunur; teknisyen sorgusunda kendi teklifini
görür, ancak devredilmiş talebin detayına erişemez.
Cihaz fiziken teslim alınmadan teknisyen atanamaz. Servis görevlisi
cihaz_alindi alanını işaretler; yeni talep durumu eklenmez.
Talep oluşturulurken seçilen adres ve türü Servis_Talebi.teslimat_adresi
ve teslimat_adresi_turu alanlarında saklanır; sonradan profil adresi değişse
bile eski talebin adresi değişmez. Yeni talepte birden fazla adres
girilebilir ancak teslimat için yalnızca bir tanesi seçilir. Hesaba sadece
kaydet kutusu işaretlenen adresler eklenir. Bir formda en fazla 10 yeni
adres girilebilir. Aynı türde aynı adres tekrar kaydedilmez.
İade tarihi (iade_tarihi) yalnızca reddedilmiş taleplerde kaydedilebilir.
Reddedilen talep kapalı kalır; iade bilgisi ayrı gösterilir. Teslimat adresi
yalnızca ilgili müşteri ve servis görevlisi tarafından görüntülenebilir.
Kargo ve SMS entegrasyonu yoktur; teslimat adresleri ve kabul/iade işlemleri
yerel ders demosunun parçasıdır. Eski demo taleplerindeki adresler temsilidir.
Eski DB yükseltilirken önceden atanmış cihazlar kabul edilmiş varsayılır;
eskiden seçilmemiş teslimat adresi veya kaydedilmemiş iade tarihi uydurulmaz.
Müşteri kabul ettikten sonra teknisyen onarımı manuel başlatır.
Onarım tamamlanırken onarim_sonucu alanına boş olmayan sonuç yazılır.
Eski sürümde tamamlanan taleplere hayali onarım notu eklenmez; eski not
yoksa bu bilgisi gösterilir. Paketteki seed kayıtları örnek verilerdir.
Teslim kodu demo için sabit 0000'dır. SMS entegrasyonu YOKTUR. Bu kod
gerçek müşteri doğrulaması sunmaz; yalnızca ileride entegre edilecek
teslim doğrulama adımını gösterir.

Durumlar:
CREATED, ASSIGNED, AWAITING_APPROVAL, APPROVED, IN_REPAIR, REPAIRED açıktır.
DELIVERED ve REJECTED kapalıdır. Açık ve kapalı talepler ayrı bölümlerdedir.
Açık talepler durum sırasına, aynı durumda oluşturulma tarihine göre
sıralanır. Tarihler SQLite CURRENT_TIMESTAMP ile UTC kaydedilir.
Veriler kalıcıdır. Temiz örnek veri için sunucuyu durdurun, DB'yi yedekleyip
yeniden adlandırın; sonraki başlangıçta SQL dosyalarından yeniden oluşturulur.

7. Testler
    python -m unittest -v test_app
Windows başlatma dosyasıyla kurulduysa:
    .venv\Scripts\python -m unittest -v test_app
Testler teslim verilerini değiştirmez. Final modülü için:
    python -m unittest -v test_final
Tüm otomatik testler: python -m unittest -v test_app test_final
Modül öncesi ve sonrası gerçek çıktı dosyaları Blackboard teslim paketindeki evidence/ klasöründedir.
NFR-03 gerçek kullanıcı ölçümü henüz yapılmamıştır.

8. Katkılar ve Jira
Jira: https://bahayetim.atlassian.net/jira/software/projects/TSTS/list
Vize tasarımı ve gereksinimleri temel alınmıştır. Uygulama kodu, testler ve
kılavuz için ChatGPT desteği alınmış, tasarım ve iyileştirme kararları proje
sahibi tarafından belirlenmiştir.
Araçlar: Python, Flask, SQLite, HTML/CSS, Jira, ChatGPT.

9. Final modülü: filtreli rapor
Servis görevlisi Raporlar sayfasında durum ve oluşturulma tarihi aralığını
birlikte veya ayrı seçebilir. Sonuçlar gerçek veritabanından okunur; kayıt
sayısı ve sonuç listesi gösterilir. Başlangıç/bitiş tarihi dahildir (UTC).
Filtre boşsa tüm talepler, eşleşme yoksa 0 kayıt gösterilir.
Demo: gorevli1 ile girin, Fiyat verildi ve 01.12.2026–03.12.2026 seçin: 1 kayıt (#3).
Teslim edildi ve aynı tarihler: 0 kayıt. Temizle: 9 kayıt.
FR-12 ve FR-13 yeni gereksinimlerdir; mevcut SQL şeması değişmemiştir.

