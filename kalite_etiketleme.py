# -*- coding: utf-8 -*-
"""
Kaça Gider — Kalite Etiketleme Oyunu (Tinder / Smash-Pass mantığı)
------------------------------------------------------------------
Oda fotoğraflarını tek tuşla Kötü / Normal / İyi olarak etiketler ve
ilgili klasörlere taşır (veya kopyalar).

KULLANIM:
  1) pip install flask
  2) python kalite_etiketleme.py
  3) İlk çalıştırmada yanına bir config.json oluşur. Yolları düzenle.
  4) Tekrar çalıştır, tarayıcıda http://127.0.0.1:5000 açılır.

KLAVYE:
  1 = Kötü     2 = Normal     3 = İyi
  Z = Geri al (Undo)          Boşluk / S = Atla (desteyi sona at)
"""

import os
import io
import json
import shutil
import random
import webbrowser
import threading
from pathlib import Path

try:
    from flask import (Flask, request, jsonify, send_from_directory,
                       render_template_string, abort)
except ImportError:
    raise SystemExit(
        "\nFlask kurulu degil. Once sunu calistir:\n\n    pip install flask\n"
    )

# --------------------------------------------------------------------------
# Yapilandirma (config.json)
# --------------------------------------------------------------------------
HERE = Path(__file__).resolve().parent
CONFIG_PATH = HERE / "config.json"

DEFAULT_CONFIG = {
  "_aciklama": "Yollari kendi bilgisayarina gore duzenle. Windows'ta duz slash (/) kullanabilirsin. mode: 'move' = tasi (deste kuculur, otomatik devam), 'copy' = orijinalleri koru.",
  "source_dir": "C:\\Users\\gozde\\OneDrive\\Masaüstü\\KacaGider\\altin_veri",
  "output_dir": "C:\\Users\\gozde\\OneDrive\\Masaüstü\\KacaGider\\kalite_etiketli",
  "categories": ["mutfak", "banyo", "salon"],
  "labels": [
    {"key": "1", "name": "Kotu",   "tr": "Kotu",   "color": "#e23b3b"},
    {"key": "2", "name": "Normal", "tr": "Normal", "color": "#d9a221"},
    {"key": "3", "name": "Iyi",    "tr": "Iyi",    "color": "#2faa55"}
  ],
  "mode": "move",
  "shuffle": True,
  "target_per_label": 900,
  "image_extensions": [".jpg", ".jpeg", ".png", ".webp", ".bmp"]
}



def load_config():
    if not CONFIG_PATH.exists():
        CONFIG_PATH.write_text(
            json.dumps(DEFAULT_CONFIG, indent=2, ensure_ascii=False),
            encoding="utf-8"
        )
        print("=" * 60)
        print(f"config.json olusturuldu:\n  {CONFIG_PATH}")
        print("Lutfen 'source_dir' ve 'output_dir' yollarini duzenleyip")
        print("programi tekrar calistir.")
        print("=" * 60)
        raise SystemExit(0)
    with open(CONFIG_PATH, encoding="utf-8") as f:
        return json.load(f)


CFG = load_config()
SOURCE_DIR = Path(CFG["source_dir"])
OUTPUT_DIR = Path(CFG["output_dir"])
CATEGORIES = CFG["categories"]
LABELS = CFG["labels"]
LABEL_NAMES = [l["name"] for l in LABELS]
MODE = CFG.get("mode", "move").lower()
SHUFFLE = bool(CFG.get("shuffle", True))
TARGET = int(CFG.get("target_per_label", 900))
EXTS = {e.lower() for e in CFG.get("image_extensions", DEFAULT_CONFIG["image_extensions"])}

LEDGER_PATH = OUTPUT_DIR / "_etiketleme_kaydi.json"

# --------------------------------------------------------------------------
# Kayit defteri (ledger) — neyi nereye koyduk + geri-al gecmisi
# --------------------------------------------------------------------------
def load_ledger():
    if LEDGER_PATH.exists():
        with open(LEDGER_PATH, encoding="utf-8") as f:
            data = json.load(f)
    else:
        data = {}
    data.setdefault("ledger", {})     # {kategori: {dosya: etiket}}
    data.setdefault("history", [])    # [{cat, file, label}]  (geri al icin)
    for c in CATEGORIES:
        data["ledger"].setdefault(c, {})
    return data


def save_ledger(data):
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    tmp = LEDGER_PATH.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    tmp.replace(LEDGER_PATH)


LEDGER = load_ledger()


# --------------------------------------------------------------------------
# Yardimcilar
# --------------------------------------------------------------------------
def list_source_images(category):
    """Kaynak kategorisindeki, henuz etiketlenmemis goruntuleri dondurur."""
    src = SOURCE_DIR / category
    if not src.exists():
        return []
    done = LEDGER["ledger"].get(category, {})
    out = []
    for p in sorted(src.iterdir()):
        if p.is_file() and p.suffix.lower() in EXTS and p.name not in done:
            out.append(p.name)
    return out


def counts(category):
    tally = {name: 0 for name in LABEL_NAMES}
    for label in LEDGER["ledger"].get(category, {}).values():
        if label in tally:
            tally[label] += 1
    return tally


def apply_label(category, filename, label):
    """Dosyayi ilgili kalite klasorune tasir/kopyalar ve kayda yazar."""
    if label not in LABEL_NAMES:
        return False, "Gecersiz etiket"
    src = SOURCE_DIR / category / filename
    if not src.exists():
        # Belki kopyalama modunda zaten islenmis; yine de kayda al
        if MODE == "copy" and filename in LEDGER["ledger"].get(category, {}):
            return True, "zaten islenmis"
        return False, "Dosya bulunamadi"

    dest_dir = OUTPUT_DIR / category / label
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / filename
    # ayni isimde dosya varsa ezme, sirala
    if dest.exists():
        stem, suf = dest.stem, dest.suffix
        i = 1
        while (dest_dir / f"{stem}_{i}{suf}").exists():
            i += 1
        dest = dest_dir / f"{stem}_{i}{suf}"

    if MODE == "copy":
        shutil.copy2(src, dest)
    else:  # move
        shutil.move(str(src), str(dest))

    LEDGER["ledger"].setdefault(category, {})[filename] = label
    LEDGER["history"].append({
        "cat": category, "file": filename, "label": label,
        "dest": str(dest)
    })
    save_ledger(LEDGER)
    return True, "ok"


def undo_last(category=None):
    """Son etiketleme islemini geri alir."""
    # Kategori verildiyse o kategorideki son islemi bul
    idx = None
    for i in range(len(LEDGER["history"]) - 1, -1, -1):
        if category is None or LEDGER["history"][i]["cat"] == category:
            idx = i
            break
    if idx is None:
        return None
    item = LEDGER["history"].pop(idx)
    cat, fn, dest = item["cat"], item["file"], Path(item["dest"])
    src = SOURCE_DIR / cat / fn
    try:
        if MODE == "copy":
            if dest.exists():
                dest.unlink()
        else:  # move -> geri tasi
            if dest.exists():
                src.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(dest), str(src))
    except Exception as e:
        print("Undo hatasi:", e)
    LEDGER["ledger"].get(cat, {}).pop(fn, None)
    save_ledger(LEDGER)
    return item


# --------------------------------------------------------------------------
# Flask uygulamasi
# --------------------------------------------------------------------------
app = Flask(__name__)

PAGE = r"""
<!doctype html>
<html lang="tr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Kaca Gider — Kalite Etiketleme</title>
<style>
  :root{
    --bg:#0d0f14; --bg2:#12151c; --panel:#191d26; --panel2:#1f2430;
    --line:#2a3140; --text:#eef1f6; --muted:#8b95a7; --accent:#5b8cff;
    --radius:16px; --shadow:0 10px 30px rgba(0,0,0,.35);
  }
  *{box-sizing:border-box}
  html,body{height:100%}
  body{margin:0;overflow:hidden;color:var(--text);
       font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;
       display:flex;flex-direction:column;
       background:
         radial-gradient(1200px 600px at 80% -10%, #1a2030 0%, transparent 60%),
         radial-gradient(900px 500px at 0% 110%, #161b26 0%, transparent 55%),
         var(--bg);}

  /* ---------- HEADER ---------- */
  header{display:flex;align-items:center;gap:18px;padding:14px 24px;
         border-bottom:1px solid var(--line);
         background:linear-gradient(180deg,var(--bg2),rgba(18,21,28,.6));
         backdrop-filter:blur(6px);flex-wrap:wrap}
  .brand{display:flex;align-items:center;gap:10px;font-size:19px;font-weight:700;
         letter-spacing:.2px}
  .brand .logo{font-size:22px}
  .catwrap{display:flex;align-items:center;gap:9px}
  .catwrap label{font-size:13px;color:var(--muted);text-transform:uppercase;
                 letter-spacing:.12em}
  select{background:var(--panel2);color:var(--text);border:1px solid var(--line);
         border-radius:10px;padding:10px 14px;font-size:16px;font-weight:600;
         cursor:pointer;outline:none}
  select:focus{border-color:var(--accent)}

  .counts{display:flex;gap:12px;margin-left:auto;flex-wrap:wrap}
  .pill{background:var(--panel);border:1px solid var(--line);border-radius:14px;
        padding:9px 14px;min-width:118px}
  .pill .top{display:flex;align-items:center;gap:8px;font-size:14px}
  .pill .dot{width:11px;height:11px;border-radius:50%;flex:none}
  .pill .nm{font-weight:600}
  .pill .num{margin-left:auto;font-variant-numeric:tabular-nums}
  .pill .num b{font-size:16px}
  .pill .num .of{color:var(--muted);font-size:13px}
  .pill .bar{height:6px;border-radius:999px;background:#0c0f15;margin-top:8px;overflow:hidden}
  .pill .bar>i{display:block;height:100%;border-radius:999px;transition:width .25s ease}

  /* ---------- MAIN ---------- */
  main{flex:1;min-height:0;display:flex;flex-direction:column;gap:14px;
       width:100%;max-width:1240px;margin:0 auto;padding:18px 24px 22px}

  .stage{flex:1;min-height:0;position:relative;border-radius:var(--radius);
         border:1px solid var(--line);box-shadow:var(--shadow);overflow:hidden;
         background:
           linear-gradient(180deg,#0f1218,#0b0d12),
           repeating-linear-gradient(45deg,#0e1117 0 12px,#0c0f14 12px 24px);
         display:flex;align-items:center;justify-content:center}
  .stage img{max-width:100%;max-height:100%;object-fit:contain;display:block}
  .badge-cat{position:absolute;top:14px;left:14px;background:rgba(10,12,17,.72);
             border:1px solid var(--line);border-radius:999px;padding:6px 14px;
             font-size:14px;font-weight:600;letter-spacing:.04em;backdrop-filter:blur(4px)}
  .done{font-size:24px;text-align:center;padding:40px;color:var(--muted);line-height:1.6}

  .fname{font-size:13px;color:var(--muted);text-align:center;
         white-space:nowrap;overflow:hidden;text-overflow:ellipsis}

  /* ---------- BUTTONS ---------- */
  .btns{display:flex;gap:16px;width:100%}
  .btn{flex:1;border:none;border-radius:18px;padding:22px 14px;cursor:pointer;
       color:#fff;display:flex;align-items:center;justify-content:center;gap:14px;
       font-size:24px;font-weight:800;letter-spacing:.3px;position:relative;
       box-shadow:0 8px 20px rgba(0,0,0,.30);
       transition:transform .07s ease,filter .15s ease,box-shadow .15s ease}
  .btn .key{display:inline-flex;align-items:center;justify-content:center;
            width:38px;height:38px;border-radius:11px;background:rgba(0,0,0,.22);
            font-size:20px;font-weight:800;flex:none}
  .btn:hover{filter:brightness(1.07);box-shadow:0 12px 26px rgba(0,0,0,.40)}
  .btn:active{transform:translateY(2px) scale(.985)}

  .toolbar{display:flex;gap:12px;justify-content:center}
  .ghost{background:var(--panel2);color:var(--text);border:1px solid var(--line);
          border-radius:12px;padding:12px 22px;font-size:15px;font-weight:600;
          cursor:pointer;transition:background .15s ease}
  .ghost:hover{background:#28303d}

  .hint{font-size:14px;color:var(--muted);text-align:center;line-height:1.9}
  .hint kbd{background:var(--panel2);border:1px solid var(--line);border-radius:7px;
            padding:2px 9px;font-size:13px;font-weight:600;color:var(--text)}
  .hint b{color:var(--text)}

  .flash{position:fixed;inset:0;pointer-events:none;opacity:0;z-index:50;
         transition:opacity .12s ease}

  @media (max-width:680px){
    .btn{font-size:19px;padding:18px 8px;gap:8px}
    .btn .key{width:30px;height:30px;font-size:16px}
    .counts{width:100%;margin-left:0}
    .pill{flex:1;min-width:0}
  }
</style>
</head>
<body>
<div class="flash" id="flash"></div>

<header>
  <div class="brand"><span class="logo">🏠</span> Kalite Etiketleme</div>
  <div class="catwrap">
    <label>Kategori</label>
    <select id="cat"></select>
  </div>
  <div class="counts" id="counts"></div>
</header>

<main>
  <div class="stage" id="stage">
    <div class="badge-cat" id="badgeCat" style="display:none"></div>
    <div class="done">Yukleniyor…</div>
  </div>
  <div class="fname" id="fname"></div>
  <div class="btns" id="btns"></div>
  <div class="toolbar">
    <button class="ghost" id="undo">↩︎ Geri al (Z)</button>
    <button class="ghost" id="skip">⏭ Atla (Boşluk)</button>
  </div>
  <div class="hint" id="hint"></div>
</main>

<script>
const LABELS = {{ labels|tojson }};
const TARGET = {{ target }};
const MODE   = "{{ mode }}";

let category = null;
let deck = [];       // sirada bekleyen dosyalar
let current = null;  // gosterilen dosya
let busy = false;

const $ = s => document.querySelector(s);

function imgUrl(cat, fn){ return `/img/${encodeURIComponent(cat)}/${encodeURIComponent(fn)}`; }

function renderButtons(){
  const b = $("#btns"); b.innerHTML = "";
  LABELS.forEach(l=>{
    const el = document.createElement("button");
    el.className = "btn"; el.style.background = l.color;
    el.innerHTML = `<span class="key">${l.key}</span><span>${l.tr}</span>`;
    el.onclick = ()=> label(l.name);
    b.appendChild(el);
  });
  $("#hint").innerHTML =
    `<kbd>1</kbd> ${LABELS[0].tr} &nbsp; <kbd>2</kbd> ${LABELS[1].tr} &nbsp; <kbd>3</kbd> ${LABELS[2].tr} `+
    `&nbsp;•&nbsp; <kbd>Z</kbd> Geri al &nbsp; <kbd>Boşluk</kbd>/<kbd>S</kbd> Atla &nbsp;•&nbsp; mod: <b>${MODE}</b>`;
}

function renderCounts(c, remaining){
  const box = $("#counts"); box.innerHTML = "";
  LABELS.forEach(l=>{
    const n = c[l.name] || 0;
    const pct = Math.min(100, Math.round(n/TARGET*100));
    const wrap = document.createElement("div");
    wrap.className = "pill";
    wrap.innerHTML =
      `<div class="top">
         <span class="dot" style="background:${l.color}"></span>
         <span class="nm">${l.tr}</span>
         <span class="num"><b>${n}</b><span class="of"> / ${TARGET}</span></span>
       </div>
       <div class="bar"><i style="width:${pct}%;background:${l.color}"></i></div>`;
    box.appendChild(wrap);
  });
  // kalan sayisini kategori secimine yansit
  const opt = [...$("#cat").options].find(o=>o.value===category);
  if(opt) opt.textContent = `${category} (kalan ${remaining})`;
}

function show(fn){
  const stage = $("#stage");
  const badge = `<div class="badge-cat" id="badgeCat">${category||""}</div>`;
  if(!fn){
    stage.innerHTML = badge +
      `<div class="done">🎉 Bu kategori bitti!<br>Üstten başka kategori seç.</div>`;
    $("#fname").textContent = "";
    current = null; return;
  }
  current = fn;
  stage.innerHTML = badge + `<img src="${imgUrl(category, fn)}" alt="">`;
  $("#fname").textContent = fn;
  // sonrakini onceden yukle (akici gecis)
  if(deck[0]){ const p = new Image(); p.src = imgUrl(category, deck[0]); }
}

function flash(color){
  const f = $("#flash");
  f.style.background = color; f.style.opacity = "0.20";
  setTimeout(()=>{ f.style.opacity = "0"; }, 120);
}

async function loadDeck(reset=true){
  const r = await fetch(`/api/deck?category=${encodeURIComponent(category)}`);
  const d = await r.json();
  deck = d.items;
  renderCounts(d.counts, d.remaining);
  if(reset){ current = deck.shift() || null; show(current); }
}

async function label(name){
  if(busy || !current) return;
  busy = true;
  const lbl = LABELS.find(l=>l.name===name);
  flash(lbl ? lbl.color : "#888");
  const sending = current;
  // arayuzu hemen ilerlet (optimistik), sunucu arkada hallediyor
  current = deck.shift() || null;
  show(current);
  try{
    const r = await fetch("/api/label", {
      method:"POST", headers:{"Content-Type":"application/json"},
      body: JSON.stringify({category, filename: sending, label: name})
    });
    const d = await r.json();
    if(d.counts) renderCounts(d.counts, d.remaining ?? deck.length);
  }catch(e){ console.error(e); }
  busy = false;
}

function skip(){
  if(busy || !current) return;
  deck.push(current);
  current = deck.shift() || null;
  show(current);
}

async function undo(){
  if(busy) return; busy = true;
  try{
    const r = await fetch("/api/undo", {
      method:"POST", headers:{"Content-Type":"application/json"},
      body: JSON.stringify({category})
    });
    const d = await r.json();
    if(d.file){
      if(current) deck.unshift(current); // mevcutu kaybetme
      current = d.file; show(current);
      renderCounts(d.counts, d.remaining);
    }
  }catch(e){ console.error(e); }
  busy = false;
}

document.addEventListener("keydown", e=>{
  if(e.repeat) return;
  const k = e.key.toLowerCase();
  const hit = LABELS.find(l=>l.key === e.key);
  if(hit){ e.preventDefault(); label(hit.name); }
  else if(k === "z"){ e.preventDefault(); undo(); }
  else if(k === " " || k === "s"){ e.preventDefault(); skip(); }
});

$("#undo").onclick = undo;
$("#skip").onclick = skip;
$("#cat").onchange = e=>{ category = e.target.value; loadDeck(true); };

async function init(){
  renderButtons();
  const r = await fetch("/api/categories");
  const cats = await r.json();
  const sel = $("#cat");
  cats.forEach(c=>{
    const o = document.createElement("option");
    o.value = c.name; o.textContent = `${c.name} (kalan ${c.remaining})`;
    sel.appendChild(o);
  });
  category = cats.length ? cats[0].name : null;
  if(category){ sel.value = category; await loadDeck(true); }
}
init();
</script>
</body>
</html>
"""


@app.route("/")
def index():
    return render_template_string(
        PAGE, labels=LABELS, target=TARGET, mode=MODE
    )


@app.route("/api/categories")
def api_categories():
    out = []
    for c in CATEGORIES:
        out.append({"name": c, "remaining": len(list_source_images(c))})
    return jsonify(out)


@app.route("/api/deck")
def api_deck():
    cat = request.args.get("category", "")
    if cat not in CATEGORIES:
        abort(400)
    items = list_source_images(cat)
    if SHUFFLE:
        random.shuffle(items)
    return jsonify({
        "items": items,
        "remaining": len(items),
        "counts": counts(cat),
        "target": TARGET
    })


@app.route("/api/label", methods=["POST"])
def api_label():
    data = request.get_json(force=True)
    cat = data.get("category")
    fn = data.get("filename")
    label = data.get("label")
    if cat not in CATEGORIES:
        abort(400)
    ok, msg = apply_label(cat, fn, label)
    return jsonify({
        "ok": ok, "msg": msg,
        "counts": counts(cat),
        "remaining": len(list_source_images(cat))
    })


@app.route("/api/undo", methods=["POST"])
def api_undo():
    data = request.get_json(force=True)
    cat = data.get("category")
    item = undo_last(cat)
    if not item:
        return jsonify({"file": None})
    return jsonify({
        "file": item["file"],
        "label": item["label"],
        "counts": counts(item["cat"]),
        "remaining": len(list_source_images(item["cat"]))
    })


@app.route("/img/<category>/<path:filename>")
def serve_image(category, filename):
    if category not in CATEGORIES:
        abort(404)
    folder = SOURCE_DIR / category
    return send_from_directory(folder, filename)


def open_browser():
    webbrowser.open("http://127.0.0.1:5000")


if __name__ == "__main__":
    print("=" * 60)
    print("Kaca Gider — Kalite Etiketleme")
    print(f"  Kaynak : {SOURCE_DIR}")
    print(f"  Cikti  : {OUTPUT_DIR}")
    print(f"  Mod    : {MODE}   (move=tasi, copy=kopyala)")
    print(f"  Hedef  : etiket basina {TARGET}")
    print("  Tarayici: http://127.0.0.1:5000")
    print("  Durdurmak icin: Ctrl + C")
    print("=" * 60)
    if not SOURCE_DIR.exists():
        print(f"\n!!! UYARI: Kaynak klasor bulunamadi: {SOURCE_DIR}")
        print("    config.json icindeki 'source_dir' yolunu duzelt.\n")
    threading.Timer(1.0, open_browser).start()
    app.run(host="127.0.0.1", port=5000, debug=False)