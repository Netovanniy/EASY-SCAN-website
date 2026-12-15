# -*- coding: utf-8 -*-
"""Import the Bamboo Land 3D map into the site.

Source  : ~/Desktop/EASY SCAN/BAMBOO LAND SOURCE/web-map/   (the artifact's working folder, Russian UI)
Output  : assets/models/bamboo-land/map/   en.html ru.html th.html + shared data

What it does
  * land.json (12 MB, mesh packed as base64) -> land.json (meta) + land.bin (raw bytes, -33 %)
  * restyles the map to the site (black frame, Tactic Sans / Andale Mono, mint accent)
  * builds three language versions by dictionary substitution (same idea as gen_thai / gen_ru)
  * fetches data with a ?v= cache-buster (/assets is cached immutable for a year)

Re-run it whenever the source map changes:   python3 _build/import_bamboo_map.py
It fails loudly if a patch no longer matches the source or if Cyrillic is left in en/th.
"""
import json, re, shutil, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = Path.home() / "Desktop/EASY SCAN/BAMBOO LAND SOURCE/web-map"
DST = ROOT / "assets/models/bamboo-land/map"
VER = "1"            # bump when data files change (cache-buster for fetches)

COPY = ["three.min.js", "OrbitControls.js", "lines.js", "contours.json", "scan0.webp", "scan0-s.webp",
        "scan1.webp", "scan1-s.webp", "sauna.webp", "ground.webp", "patch.json"]

# ---------------------------------------------------------------- translations (ru -> en, th)
D = [
    # titles / chrome
    ("3704,36 м² между рекой и дорогой", "3,704.36 m² between the river and the road", "3,704.36 ตร.ม. ระหว่างแม่น้ำและถนน"),
    ("Bamboo Land — карта", "Bamboo Land — 3D map", "Bamboo Land — แผนที่ 3 มิติ"),
    ("Найти в легенде", "Search the legend", "ค้นหาในคำอธิบาย"),
    ("Легенда", "Legend", "คำอธิบาย"),
    ("Сверху", "Top", "มุมบน"),
    ("С реки", "River", "จากแม่น้ำ"),
    ("Линейка", "Ruler", "ไม้บรรทัด"),
    ("Контуры, шаг 0,5 м", "Contours, 0.5 m step", "เส้นชั้นความสูง ทุก 0.5 ม."),
    ("Контуры", "Contours", "เส้นชั้นความสูง"),
    ("Слои", "Layers", "เลเยอร์"),
    ("Приблизить", "Zoom in", "ซูมเข้า"),
    ("Отдалить", "Zoom out", "ซูมออก"),
    ("Угол обзора ", "Field of view ", "มุมมอง "),
    ("Вернуть угол 35°", "Reset to 35°", "รีเซ็ตเป็น 35°"),
    ("Убрать точку", "Undo point", "ลบจุดล่าสุด"),
    ("Очистить", "Clear", "ล้าง"),
    ("Готово", "Done", "เสร็จ"),
    ("Загружаю 3D-скан участка, ", "Loading the 3D scan, ", "กำลังโหลดสแกน 3 มิติ "),
    ("Загружаю 3D-скан участка", "Loading the 3D scan", "กำลังโหลดสแกน 3 มิติ"),
    ("Браузер не смог включить WebGL, без него 3D-карта не откроется. Попробуйте другой браузер или включите аппаратное ускорение.",
     "Your browser could not start WebGL, which the 3D map needs. Try another browser or turn on hardware acceleration.",
     "เบราว์เซอร์ไม่สามารถเปิด WebGL ซึ่งจำเป็นต่อแผนที่ 3 มิติ ลองใช้เบราว์เซอร์อื่นหรือเปิดการเร่งด้วยฮาร์ดแวร์"),
    ("Не удалось загрузить скан. Проверьте соединение и обновите страницу.",
     "Could not load the scan. Check your connection and reload the page.",
     "โหลดสแกนไม่สำเร็จ ตรวจสอบการเชื่อมต่อแล้วรีโหลดหน้า"),
    # groups
    ("Бунгало на холме", "Hill bungalows", "บังกะโลบนเนิน"),
    ("Бунгало в долине", "Valley bungalows", "บังกะโลในหุบเขา"),
    ("Баня и практики", "Sauna & practices", "ซาวน่าและกิจกรรม"),
    ("Инфраструктура", "Infrastructure", "สิ่งอำนวยความสะดวก"),
    ("Кемпинг на холме", "Hill camping", "แคมป์บนเนิน"),
    ("Кемпинг у реки", "River camping", "แคมป์ริมแม่น้ำ"),
    ("Кемпинг", "Camping", "แคมป์ปิ้ง"),
    ("Дома", "Houses", "บ้านพัก"),
    # sites
    ("Большой дом", "Big house", "บ้านหลังใหญ่"),
    ("Малый дом", "Small house", "บ้านหลังเล็ก"),
    ("Типи", "Tipi", "ทีปี"),
    ("Холм 1", "Hill 1", "เนิน 1"), ("Холм 2", "Hill 2", "เนิน 2"), ("Холм 3", "Hill 3", "เนิน 3"), ("Холм 4", "Hill 4", "เนิน 4"),
    ("Долина 1", "Valley 1", "หุบเขา 1"), ("Долина 2", "Valley 2", "หุบเขา 2"), ("Долина 3", "Valley 3", "หุบเขา 3"),
    ("6 площадок", "6 pads", "6 ลาน"),
    ("3 настила", "3 decks", "3 แท่นไม้"),
    ("2 яруса", "2 levels", "2 ชั้น"),
    ("Баня", "Sauna", "ซาวน่า"),
    ("Хамам", "Hamam", "ฮัมมัม"),
    ("Ледяная купель", "Ice bath", "อ่างน้ำแข็ง"),
    ("Подвесной, на опорах", "Suspended, on supports", "ยกพื้นบนเสา"),
    ("Чан", "Hot tub", "อ่างแช่น้ำร้อน"),
    ("Йога-платформа", "Yoga platform", "ลานโยคะ"),
    ("Инипи", "Inipi", "อินิปิ"),
    ("Качели", "Swing", "ชิงช้า"),
    ("Склад", "Warehouse", "โกดัง"),
    ("Туалет и душ", "Toilet + shower", "ห้องน้ำและห้องอาบน้ำ"),
    ("Туалет", "Toilet", "ห้องน้ำ"),
    ("Бамбуковые ворота", "Bamboo gate", "ประตูไม้ไผ่"),
    ("Парковка", "Parking", "ที่จอดรถ"),
    ("Дорога, заезд", "Road & entrance", "ถนนและทางเข้า"),
    # landmarks / legend
    ("← Вид на море", "← Sea view", "← วิวทะเล"),
    ("Водопад", "Waterfall", "น้ำตก"),
    ("Река", "River", "แม่น้ำ"),
    ("Ориентиры", "Landmarks", "จุดสังเกต"),
    ("Обозначения", "Symbols", "สัญลักษณ์"),
    ("Горизонталь, каждые 2,5 м", "Contour, every 2.5 m", "เส้นชั้นความสูง ทุก 2.5 ม."),
    ("Горизонталь, каждые 0,5 м", "Contour, every 0.5 m", "เส้นชั้นความสูง ทุก 0.5 ม."),
    ("Восстановленный участок", "Reconstructed section", "ช่วงที่สร้างขึ้นใหม่"),
    ("Замер границы", "Boundary measurement", "ระยะแนวเขต"),
    ("Настилы и конструкции", "Decks and structures", "แท่นไม้และโครงสร้าง"),
    ("Такого объекта на карте нет.", "No such object on the map.", "ไม่พบวัตถุนี้บนแผนที่"),
    ("48,37 м", "48.37 m", "48.37 ม."),
    ("31,78 м", "31.78 m", "31.78 ม."),
    # card
    ("Состав", "Includes", "ประกอบด้วย"),
    ("Один элемент", "One unit", "หน่วยละ"),
    ("Размер", "Size", "ขนาด"),
    ("До реки по прямой", "Straight line to the river", "ระยะตรงถึงแม่น้ำ"),
    ("у воды", "at the water", "ติดน้ำ"),
    ("Выше реки", "Above the river", "สูงกว่าแม่น้ำ"),
    ("вровень", "level", "ระดับเดียวกัน"),
    ("около ", "about ", "ประมาณ "),
    ("До заезда по прямой", "Straight line to the entrance", "ระยะตรงถึงทางเข้า"),
    ("На плане отмечено место, модели пока нет.", "The spot is marked on the plan; there is no model yet.", "ทำเครื่องหมายตำแหน่งบนแผนผังแล้ว ยังไม่มีโมเดล"),
    ("Здание есть на скане, навес крыши добавлен моделью.", "The building is in the scan; the roof canopy was added as a model.", "อาคารอยู่ในสแกน ส่วนหลังคาเพิ่มเป็นโมเดล"),
    ("Модель, поставленная поверх скана.", "A model placed over the scan.", "โมเดลที่วางทับบนสแกน"),
    ("Снято сканером на месте.", "Captured by the scanner on site.", "สแกนจากสถานที่จริง"),
    ("Закрыть", "Close", "ปิด"),
    ("← Назад", "← Back", "← ย้อนกลับ"),
    ("Дальше →", "Next →", "ถัดไป →"),
    # layers
    ("Заделка пробелов скана", "Scan gap fill", "เติมช่องว่างของสแกน"),
    ("Добавленные модели", "Added models", "โมเดลที่เพิ่ม"),
    ("Граница и замеры", "Boundary and measurements", "แนวเขตและระยะ"),
    ("Подписи", "Labels", "ป้ายชื่อ"),
    ("Подложка", "Base", "พื้นผิว"),
    ("Фото-скан", "Photo scan", "สแกนภาพถ่าย"),
    ("Схема рельефа", "Relief diagram", "แผนภาพภูมิประเทศ"),
    ("Высоты от нижней точки съёмки. Бледные участки линий восстановлены: там постройки или пробелы в скане. Земля на месте пробелов тоже достроена.",
     "Heights are measured from the lowest surveyed point. Pale stretches of the lines are reconstructed: there are buildings or gaps in the scan. The ground in the gaps is filled in too.",
     "ความสูงวัดจากจุดต่ำสุดของการสำรวจ ช่วงเส้นที่จางคือส่วนที่สร้างขึ้นใหม่ เพราะมีอาคารหรือช่องว่างในสแกน พื้นดินตรงช่องว่างก็ถูกเติมให้ด้วย"),
    # ruler
    ("Отметьте следующую точку.", "Mark the next point.", "คลิกเพื่อทำจุดถัดไป"),
    ("Нажмите на карту, чтобы отметить первую точку.", "Click the map to mark the first point.", "คลิกบนแผนที่เพื่อทำจุดแรก"),
    ("Длина по линии", "Length along the line", "ความยาวตามเส้น"),
    ("В плане", "In plan", "ในแนวราบ"),
    ("Перепад высот", "Height difference", "ความต่างระดับ"),
    ("Площадь контура в плане", "Area of the outline in plan", "พื้นที่ภายในเส้นรอบรูป (แนวราบ)"),
]
UNITS = {  # leftover unit tokens after the phrase pass
    "en": {"m": "m", "m2": "m²", "mb": "MB", "loc": "en-US"},
    "th": {"m": "ม.", "m2": "ตร.ม.", "mb": "MB", "loc": "th-TH-u-nu-latn"},
    "ru": {"m": "м", "m2": "м²", "mb": "МБ", "loc": "ru-RU"},
}
TITLE_LANG = {"en": "en", "th": "th", "ru": "ru"}


def must_sub(s, old, new, count=1):
    n = s.count(old)
    if n < 1 or (count and n != count):
        sys.exit("PATCH MISMATCH (%d found, expected %s): %r" % (n, count, old[:90]))
    return s.replace(old, new)


def build_base(src):
    """language independent patches (still Russian text)"""
    s = src
    # drop search-engine blurb and google font
    s = re.sub(r'<meta name="claude:search"[^>]*>\n', '', s)
    s = re.sub(r'<link rel="stylesheet" href="https://fonts\.googleapis\.com[^>]*>\n', '', s)
    # --- look: site palette + fonts
    fonts = ('@font-face{font-family:"Tactic Sans";src:url("/design-system/assets/fonts/TacticSans-Reg.otf") format("opentype");font-weight:400;font-display:swap}'
             '@font-face{font-family:"Tactic Sans";src:url("/design-system/assets/fonts/TacticSans-Med.otf") format("opentype");font-weight:500;font-display:swap}'
             '@font-face{font-family:"Andale Mono ES";src:url("/design-system/assets/fonts/AndaleMono.ttf") format("truetype");font-weight:400;font-display:swap}\n')
    s = must_sub(s, '<style>\n', '<style>\n' + fonts)
    s = must_sub(s, ':root{color-scheme:dark;--bg:#0c100e;--pan:#161c18;--line:#2d3730;--ink:#f1f3ea;--dim:#aab5a9;--acc:#f3ee4a}',
                 ':root{color-scheme:dark;--bg:#07090a;--pan:#0d1011;--line:#262b2e;--ink:#fff;--dim:#aab0b3;--acc:#3de3a6;'
                 '--fs:"Tactic Sans","Helvetica Neue",Arial,sans-serif;--fi:"Andale Mono ES",ui-monospace,Menlo,monospace}')
    s = must_sub(s, 'font:17px/1.4 "Alegreya Sans","Gill Sans",system-ui,sans-serif;', 'font:15px/1.45 var(--fi);')
    s = must_sub(s, 'button,input{font:inherit;color:inherit}',
                 'button,input{font:inherit;color:inherit}button{font-family:var(--fs);font-weight:500;font-size:13px;letter-spacing:.06em;text-transform:uppercase}')
    s = must_sub(s, 'h1{font-size:36px;line-height:1.05;margin:0 0 6px;font-weight:700}',
                 'h1{font:500 26px/1.1 var(--fs);letter-spacing:.02em;text-transform:uppercase;margin:0 0 8px}')
    s = must_sub(s, 'h1{font-size:32px}', 'h1{font-size:24px}')
    s = must_sub(s, 'font:700 14px/22px "Alegreya Sans",system-ui,sans-serif;', 'font:500 13px/22px var(--fs);')
    s = must_sub(s, '#card h3{margin:0 40px 0 0;font-size:26px;line-height:1.1}',
                 '#card h3{margin:0 40px 0 0;font:500 22px/1.15 var(--fs);letter-spacing:.02em;text-transform:uppercase}')
    s = must_sub(s, 'h2{font-size:16px;font-weight:500;color:var(--dim);margin:10px 0 0}',
                 'h2{font:500 12px var(--fs);letter-spacing:.1em;text-transform:uppercase;color:var(--dim);margin:10px 0 0}')
    s = must_sub(s, '#list h2 button{font-weight:500;color:var(--dim)}', '#list h2 button{color:var(--dim)}')
    s = s.replace('#0c100e', '#07090a')          # map / pin background = frame colour
    s = must_sub(s, '#tools{top:14px;right:14px}', '#tools{top:14px;right:66px}')   # room for the site's fullscreen button
    # --- smaller type in the legend list and the drop-down panels (Layers, object card, ruler)
    s = must_sub(s, '</style>', (
        '#list button{font-size:10px;min-height:32px;gap:8px}#list h2{font-size:10px}#list h2:not(:has(button)){margin:16px 12px 4px}'
        '#list i{width:18px;height:18px;font:500 10px/18px var(--fs)}#list .none{font-size:11px}'
        '#q{font-size:11px;min-height:36px}'
        '#layers{font-size:11px;max-width:230px}#layers p{font-size:10px}#layers label{min-height:32px;gap:8px}'
        'input[type=radio],input[type=checkbox]{width:15px;height:15px}'
        '#card,#meas{font-size:11px;width:min(300px,calc(100% - 86px))}#card h3{font-size:16px}#card .en,#meas p{font-size:10px}'
        # fonts: Andale Mono for all running text (legend items, pins, badges); Tactic Sans only for buttons + headings
        '#list button:not([data-t]){font-family:var(--fi);font-weight:400;letter-spacing:0;text-transform:none;font-size:12px}'
        '#list i{font-family:var(--fi);font-weight:400}'
        '.pin{font-family:var(--fi);font-weight:400;letter-spacing:0;text-transform:none}.pin i{font-family:var(--fi)}'
        # accordion headers
        '#list h2{margin:0;border-top:1px solid var(--line)}#list h2:first-child{border-top:0}'
        '#list h2 button{justify-content:space-between;min-height:38px;font-size:11px;color:var(--ink)}'
        '#list h2 button::after{content:"";flex:none;width:6px;height:6px;margin:0 3px 3px 0;border:solid currentColor;border-width:0 1.5px 1.5px 0;transform:rotate(-45deg);transition:transform .2s}'
        '#list h2 button[aria-expanded=true]::after{transform:rotate(45deg);margin-bottom:5px}'
        '#list ul{padding:4px 12px 10px;font-size:11px}#list li{min-height:26px}'
        '</style>'))
    # --- legend accordion
    s = must_sub(s, "let grp=null;const drawList=()=>{", "let grp=null,lastSel=null;const op=new Set();const drawList=()=>{if(sel&&sel!==lastSel){const n=G.findIndex(g=>g[1].includes(sel));if(n>=0)op.add('g'+n)}lastSel=sel;")
    s = must_sub(s, 'if(f.length)h+=`<h2><button data-g="${n}" aria-current="${grp===n}">${g}</button></h2>`+f.map(',
                 'if(f.length){const o=!!q||op.has(\'g\'+n);h+=`<h2><button data-t="g${n}" aria-expanded="${o}">${g}</button></h2>`+(o?f.map(')
    s = must_sub(s, "${s.t}</button>`).join('')});", "${s.t}</button>`).join(''):'')}});")
    s = must_sub(s, "if(m.length)h+='<h2>Ориентиры</h2>'+m.map(",
                 "if(m.length){const o=!!q||op.has('o');h+=`<h2><button data-t=\"o\" aria-expanded=\"${o}\">Ориентиры</button></h2>`+(o?m.map(")
    s = must_sub(s, "${s.t.replace('← ','')}</button>`).join('');", "${s.t.replace('← ','')}</button>`).join(''):'')};")
    s = must_sub(s, "h+='<h2>Обозначения</h2><ul>", "h+=`<h2><button data-t=\"k\" aria-expanded=\"${op.has('k')}\">Обозначения</button></h2>`+(op.has('k')?'<ul>")
    s = must_sub(s, "Настилы и конструкции</li></ul>';", "Настилы и конструкции</li></ul>':'');")
    s = must_sub(s, "const g=e.target.closest('[data-g]'),o=e.target.closest('[data-o]');",
                 "const tg=e.target.closest('[data-t]');if(tg){const k=tg.dataset.t;op.has(k)?op.delete(k):op.add(k);drawList();return}const g=null,o=e.target.closest('[data-o]');")
    # --- no separate Contours button: it is already a checkbox in the Layers panel
    s = must_sub(s, '<button id="cont" aria-pressed="true">Контуры</button>', '')
    s = must_sub(s, "$('#cont').setAttribute('aria-pressed',v);", '')
    s = must_sub(s, "$('#cont').onclick=()=>showC(!L.cont.visible);", '')
    # --- data: land.json meta + land.bin
    s = must_sub(s, "const files=['land.json','contours.json',`scan0${sf}.webp`,`scan1${sf}.webp`,'sauna.webp','ground.webp','patch.json'],total=(small?16.5:22.6)*1e6;",
                 "const files=['land.json','contours.json',`scan0${sf}.webp`,`scan1${sf}.webp`,'sauna.webp','ground.webp','patch.json','land.bin'],total=(small?__TS__:__TL__)*1e6;")
    s = must_sub(s, "const r=await fetch(f);", "const r=await fetch(f+'?v=" + VER + "');")
    s = must_sub(s, "bs=atob(D.data),by=new Uint8Array(bs.length);for(let i=0;i<by.length;i++)by[i]=bs.charCodeAt(i);const buf=by.buffer;D.data='';",
                 "buf=await B[7].arrayBuffer();")
    # --- card: hide the second line when it repeats the title
    s = must_sub(s, '<p class="en">${s.e}</p>', "${s.e===s.t?'':`<p class=\"en\">${s.e}</p>`}")
    return s


def translate(base, lang):
    s = base
    idx = {"en": 1, "th": 2}.get(lang)
    if idx:
        for row in sorted(D, key=lambda r: -len(r[0])):
            s = s.replace(row[0], row[idx])
    u = UNITS[lang]
    if lang != "ru":
        # stray unit tokens
        s = s.replace(" м²", " " + u["m2"]).replace(" МБ", " " + u["mb"])
        s = re.sub(r" м(?![а-яёА-ЯЁ])", " " + u["m"], s)
    s = s.replace("'ru-RU'", "'%s'" % u["loc"])
    s = must_sub(s, '<html lang="ru">', '<html lang="%s">' % TITLE_LANG[lang])
    return s


def main():
    if not SRC.is_dir():
        sys.exit("source folder not found: %s" % SRC)
    DST.mkdir(parents=True, exist_ok=True)
    for f in COPY:
        shutil.copy2(SRC / f, DST / f)
    # land.json -> meta + raw bin
    import base64
    d = json.loads((SRC / "land.json").read_text())
    raw = base64.b64decode(d.pop("data"))
    (DST / "land.bin").write_bytes(raw)
    d["data"] = ""
    (DST / "land.json").write_text(json.dumps(d, separators=(",", ":")))
    # loading-bar totals (MB) from the real file sizes
    sz = lambda n: (DST / n).stat().st_size / 1e6
    common = sz("land.bin") + sz("land.json") + sz("contours.json") + sz("sauna.webp") + sz("ground.webp") + sz("patch.json")
    tl = round(common + sz("scan0.webp") + sz("scan1.webp"), 1)
    ts = round(common + sz("scan0-s.webp") + sz("scan1-s.webp"), 1)
    base = build_base((SRC / "index.html").read_text(encoding="utf-8")).replace("__TL__", str(tl)).replace("__TS__", str(ts))
    for lang in ("en", "th", "ru"):
        out = translate(base, lang)
        if lang != "ru":
            # keep only Cyrillic that lives in JS comments
            live = re.sub(r"//[^\n]*", "", out)
            left = sorted(set(re.findall(r"[^'\"`<>{}\[\]\n]*[А-Яа-яЁё][^'\"`<>{}\[\]\n]*", live)))
            if left:
                sys.exit("untranslated (%s): %r" % (lang, left[:8]))
        (DST / (lang + ".html")).write_text(out, encoding="utf-8")
    print("ok  land.bin %.1f MB  total(normal) %.1f MB  total(small) %.1f MB" % (sz("land.bin"), tl, ts))


if __name__ == "__main__":
    main()
