# İki yön

Denemek için `settings.json` içine `"identity_direction": "A"` ya da `"B"` yaz (veya `SHINEUP_IDENTITY=A`).
Yazmazsan uygulama bugünkü gibi kalır. Yalnızca bar, açılış ekranı, ana ekranın başı, sekmeler ve sayfa zemini değişir.

## A · Baskı
Sıcak kâğıt zemin, mürekkep siyahı, tek renk sinyal turuncusu (#e2531d). Başlıklar serif (Georgia), metin Segoe UI.
Gölge yok, ince çizgiler, köşeler neredeyse düz (3 px). Simgeler tek çizgi, açık sayfa turuncu.

- Açılış: kâğıt kart, büyük serif "Shine Up", sağda üst üste üç sayfa; açılış ilerledikçe en üstteki sayfaya satır satır yazılıyor, altta turuncu çizgi uzuyor.
- Bar: düz kâğıt şerit, üstünde tek kıl çizgi. Açık sayfa simgesinin altında küçük turuncu kare (sayfa kenarına konmuş işaret gibi).
- Ana ekran: kart yok, desen yok; büyük serif başlık ve üstünde kısa turuncu çizgi.
- Sekmeler: barın üstünde kâğıt fişler; üzerine gelince üst kenarları turuncu olur (dosya ayracı gibi).

İlham:
- Pitch.com: sunum aracının cesur, dergi gibi başlık kullanımı.
- Apple Keynote: her ekranda tek bir ana öğe, sadelik.
- Things 3: sıcak tonlar ve sakin ayrıntılar.
- Craft / Notion: yazının tasarımı taşıması.
- Braun / Dieter Rams: az renk, dürüst malzeme (kâğıt ve mürekkep).

## B · Hassas alet
Soğuk griler, tek renk kobalt (#2747ff). Başlıklar dar geometrik grotesk (Bahnschrift), metin Segoe UI.
Gölge yok, 1 px çizgiler, kare köşeler. Simgeler tek çizgi, açık sayfa kobalt.

- Açılış: kare kart, "SHINE UP / 3.0.0" etiketi, büyük grotesk ad; altta bir cetvel, açılış ilerledikçe çentikleri kobalt oluyor ve yüzde sayısı yazıyor.
- Bar: düz şerit, 1 px çizgi. Açık sayfa, düğmenin tüm genişliğinde 2 px kobalt çizgi (seçili kanal gibi).
- Ana ekran: kart yok; grotesk başlık ve altında tam genişlikte 1 px çizgi.
- Sekmeler: 1 px çerçeveli düz hücreler; üzerine gelince altlarında kobalt şerit.

İlham:
- Linear: keskin, net hiyerarşi.
- Raycast: sıkı, alet gibi arayüz.
- Teenage Engineering / Nothing: donanım gibi karakter, tek vurgu rengi, tek çizgi simgeler.
- Arc: sekmeleri bir efekt değil, bir ürün kararı olarak ele alma.

## A2 · Baskı, beyaz zemin
A'nın serif başlıkları, ince çizgileri, gölgesiz düz yüzeyleri, açılıştaki sayfa yığını ve kâğıt fiş sekmeleri aynen kalıyor. Kâğıt rengi yerine temiz beyaz zemin, soğuk açık gri çizgiler ve nötr kömür grisi koyu tema var.
Üç renk seçeneği: `A2-1` kırmızı-turuncu, `A2-2` zümrüt yeşili, `A2-3` mürekkep mavisi (`"identity_direction": "A2-1"` gibi).

- Logo: aynı iki damla, seçilen renkte (öndeki damla tam renk, öbürü onun açığı). Asıl logo dosyası değişmedi.
- Ana ekran: şablonlar artık birbirinin aynısı bir kart ızgarası değil. Solda iki sıra yüksekliğinde büyük, renkli bir "Boş sunum" bloğu var, şablonlar yanında iki sıra hâlinde. Boş hâldeki ayrı "Yeni sunum" düğmesi kalktı; bu iş artık büyük bloğun.

Görüntüler: `compare_A2_home_tabs_*.png`, `compare_A2_splash_*.png`, `compare_A2_home_empty_*.png`.

## Henüz yapılmayanlar
- Editör ekranı, ayarlar ve diğer sayfalar bu yönleri henüz almadı; biri seçilince onlara da yayılır.
- Logo (iki damla) olduğu gibi duruyor; seçilen yöne göre renkleri tek renge indirilebilir.
- Yazı tipleri Windows'ta zaten olanlardan seçildi (Georgia, Bahnschrift); ayrı yazı tipi paketlenmedi.
