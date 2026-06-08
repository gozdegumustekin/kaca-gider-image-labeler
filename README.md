# Kalite Etiketleme Aracı 🏠

Oda fotoğraflarını **Tinder / smash-pass mantığıyla** tek tuşla
**Kötü / Normal / İyi** olarak etiketleyip ilgili klasörlere taşıyan
yerel (localhost) bir araç.

[Kaça Gider](#) emlak değerleme projesinin görsel kalite-puanlama
aşaması için geliştirildi: pipeline'dan çıkan ~85.000 temiz oda
fotoğrafını ResNet kalite modelini eğitmek üzere hızlıca el ile
etiketlemek için.

## Neden?

85.000 fotoğrafı klasik dosya yöneticisiyle tek tek ayırmak saatler
sürer ve hata yapmaya çok açıktır. Bu araç labeling işini bir oyuna
çevirir: büyük görsel ekrana gelir, tek tuşla karar verirsin, deste
küçülür. Klavyeden saniyede birkaç fotoğraf etiketlenebilir.

## Özellikler

- **Tek tuş etiketleme:** `1` Kötü, `2` Normal, `3` İyi
- **Geri al (Undo):** `Z` — yanlış etiketi dosyayı kaynağa iade ederek geri alır
- **Atla:** `Boşluk` / `S` — kararsız kaldığın fotoğrafı destenin sonuna atar
- **Otomatik devam:** Program kapansa bile kaldığın yerden devam eder
  (her işlem `_etiketleme_kaydi.json`'a yazılır)
- **İlerleme takibi:** Her etikette `kaç / hedef` sayacı ve renkli ilerleme
- **Çok kategori:** Mutfak, banyo, salon arası açılır menüyle geçiş
- **Esnek yapı:** Klasör isimleri, etiketler, renkler, hedefler `config.json`'dan
- **İki mod:** `move` (taşı, deste küçülür) veya `copy` (orijinalleri koru)

## Kurulum

```bash
pip install -r requirements.txt
```

## Kullanım

1. `config.example.json` dosyasını `config.json` olarak kopyala
   (veya programı bir kez çalıştır, otomatik oluşturur).
2. İçindeki `source_dir` ve `output_dir` yollarını düzenle.
3. Çalıştır:

```bash
python kalite_etiketleme.py
```

Tarayıcı otomatik olarak `http://127.0.0.1:5000` açılır.

### Klasör yapısı

```
source_dir/                output_dir/   (program otomatik açar)
  ├── mutfak/                ├── mutfak/
  ├── banyo/                 │     ├── Iyi/
  └── salon/                 │     ├── Normal/
                             │     └── Kotu/
                             ├── banyo/ ...
                             └── salon/ ...
```

> `source_dir` içindeki klasör isimleri `config.json`'daki `categories`
> listesiyle birebir aynı olmalı.

### Klavye kısayolları

| Tuş | İşlem |
|-----|-------|
| `1` | Kötü olarak etiketle |
| `2` | Normal olarak etiketle |
| `3` | İyi olarak etiketle |
| `Z` | Son işlemi geri al |
| `Boşluk` / `S` | Atla (sona at) |

## Yapılandırma (config.json)

| Anahtar | Açıklama |
|---------|----------|
| `source_dir` | Etiketlenecek fotoğrafların ana klasörü |
| `output_dir` | Etiketli fotoğrafların gideceği klasör (boş olmalı) |
| `categories` | Kategori (= alt klasör) isimleri |
| `labels` | Etiketler, tuşları ve renkleri |
| `mode` | `move` (taşı) veya `copy` (kopyala) |
| `target_per_label` | Etiket başına hedef adet (ilerleme çubuğu için) |
| `image_extensions` | Taranacak dosya uzantıları |

## Teknolojiler

Python · Flask · vanilla JavaScript (bağımlılıksız ön yüz)

## Lisans

MIT
