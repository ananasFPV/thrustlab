"""Composite transparent Blender render on a studio gradient, add title and numbered call-outs.
Usage: python annotate.py in.png out.png "Title" "Subtitle" [labels:0/1]"""
import json, sys
from PIL import Image, ImageDraw, ImageFont

CALLOUTS = [  # part name -> legend text (curated, one per real component)
    ("propeller", "Пропелер, що тестується (до 10\")"),
    ("motor_bell", "Мотор, що тестується (1103…2810)"),
    ("motor_plate", "Універсальна плита мотора 9–32 мм"),
    ("shaft", "Вал Ø8 мм — передає тягу і момент"),
    ("bearing_front", "Підшипники 608ZZ ×2"),
    ("carriage", "Каретка з корпусом підшипників"),
    ("torque_arm", "Важіль моменту (плече 40 мм)"),
    ("torque_cell", "Тензодатчик моменту 1 кг"),
    ("mlx90614", "ІЧ-термометр мотора MLX90614"),
    ("accel_pcb", "Акселерометр ADXL345 (вібрації)"),
    ("thrust_cell", "Тензодатчик тяги 5 кг"),
    ("pillar", "Стійка з ребрами жорсткості"),
    ("esc", "ESC 60 A, AM32, DShot + телеметрія RPM"),
    ("shunt_base", "Шунт 100 A / 75 мВ (вимір струму)"),
    ("pcb_main", "Плата: ESP32-S3, 2×HX711, INA226"),
    ("oled_pcb", "OLED-дисплей 1.3\""),
    ("estop_dome", "Аварійна кнопка STOP"),
    ("arm_switch", "Ключ ARM — захист від запуску"),
    ("lid", "Кришка з енкодером"),
    ("ebox", "Корпус електроніки"),
    ("xt60_in", "Вхід живлення XT60, 2–6S"),
    ("rail_right", "Алюмінієві профілі 2020 ×2"),
    ("rubber_pad_0L", "Опори з пазами для струбцин"),
]
ORANGE = (232, 86, 12)
INK = (28, 30, 36)

src, dst, title, sub = sys.argv[1:5]
use_labels = len(sys.argv) > 5 and sys.argv[5] == "1"
im = Image.open(src).convert("RGBA")
W, H = im.size
bg = Image.new("RGBA", (W, H))
d = ImageDraw.Draw(bg)
for y in range(H):
    t = y / H
    d.line([(0, y), (W, y)], fill=(int(247 - 20 * t), int(247 - 19 * t), int(249 - 16 * t), 255))
bg.alpha_composite(im)
dr = ImageDraw.Draw(bg, "RGBA")
F = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FB = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
s = W / 1920
dr.text((60 * s, 46 * s), title, font=ImageFont.truetype(FB, int(44 * s)), fill=INK)
dr.text((62 * s, 104 * s), sub, font=ImageFont.truetype(F, int(23 * s)), fill=(96, 100, 110))
dr.rectangle([60 * s, 144 * s, 140 * s, 150 * s], fill=ORANGE)
if use_labels:
    L = json.load(open(src + ".labels.json"))
    font = ImageFont.truetype(F, int(20 * s))
    fnum = ImageFont.truetype(FB, int(17 * s))
    rr = 14 * s
    placed = []
    items = [(n, txt) for n, txt in CALLOUTS if n in L]
    # legend panel on the right
    px0 = W - 560 * s
    dr.rounded_rectangle([px0, 170 * s, W - 40 * s, 170 * s + (len(items) * 37 + 70) * s], radius=18 * s,
                         fill=(255, 255, 255, 215), outline=(220, 222, 228, 255), width=max(1, int(2 * s)))
    dr.text((px0 + 28 * s, 196 * s), "Склад стенда", font=ImageFont.truetype(FB, int(24 * s)), fill=INK)
    for i, (name, txt) in enumerate(items):
        v = L[name]
        x, y = v["x"], v["y"]
        # avoid badge collisions
        for _ in range(40):
            hit = [p for p in placed if (p[0] - x) ** 2 + (p[1] - y) ** 2 < (2.3 * rr) ** 2]
            if not hit:
                break
            y -= 1.2 * rr
            x += 0.6 * rr
        placed.append((x, y))
        dr.ellipse([x - rr, y - rr, x + rr, y + rr], fill=ORANGE + (255,), outline="white", width=max(1, int(3 * s)))
        dr.text((x, y), str(i + 1), font=fnum, fill="white", anchor="mm")
        ly = 250 * s + i * 37 * s
        bx = px0 + 42 * s
        dr.ellipse([bx - rr, ly - rr, bx + rr, ly + rr], fill=ORANGE)
        dr.text((bx, ly), str(i + 1), font=fnum, fill="white", anchor="mm")
        dr.text((bx + rr + 12 * s, ly), txt, font=font, fill=INK, anchor="lm")
bg.convert("RGB").save(dst, quality=95)
print("saved", dst)
