# -*- coding: utf-8 -*-
"""Генерация встроенных PNG-стикеров Aiva в src/assets/stickers."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

SIZE = 1024
OUT_SIZE = 256
OUT_DIR = Path(__file__).resolve().parents[1] / "src" / "assets" / "stickers"


def heart(draw, cx, cy, size, color):
    r = size * 0.28
    draw.ellipse((cx - size * 0.5, cy - size * 0.42, cx - size * 0.5 + 2 * r, cy - size * 0.42 + 2 * r), fill=color)
    draw.ellipse((cx + size * 0.5 - 2 * r, cy - size * 0.42, cx + size * 0.5, cy - size * 0.42 + 2 * r), fill=color)
    draw.polygon(
        [
            (cx - size * 0.5 + 2, cy - size * 0.12),
            (cx + size * 0.5 - 2, cy - size * 0.12),
            (cx, cy + size * 0.55),
        ],
        fill=color,
    )


def sparkle(draw, cx, cy, r, color):
    draw.polygon(
        [
            (cx, cy - r),
            (cx + r * 0.28, cy - r * 0.28),
            (cx + r, cy),
            (cx + r * 0.28, cy + r * 0.28),
            (cx, cy + r),
            (cx - r * 0.28, cy + r * 0.28),
            (cx - r, cy),
            (cx - r * 0.28, cy - r * 0.28),
        ],
        fill=color,
    )


def z_letter(draw, left, top, w, h, color, width=28):
    points = [
        (left, top),
        (left + w, top),
        (left, top + h),
        (left + w, top + h),
    ]
    draw.line(points, fill=color, width=width, joint="curve")


def base_cat(color, ear_inner, outline_color="#FFFFFF"):
    layer = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    # Уши
    draw.polygon([(245, 390), (285, 120), (485, 315)], fill=color)
    draw.polygon([(779, 390), (739, 120), (539, 315)], fill=color)
    draw.polygon([(300, 330), (315, 185), (430, 305)], fill=ear_inner)
    draw.polygon([(724, 330), (709, 185), (594, 305)], fill=ear_inner)
    # Голова
    draw.ellipse((170, 260, 854, 900), fill=color)
    # Контур
    mask = layer.getchannel("A").filter(ImageFilter.MaxFilter(49))
    outline = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    outline.putalpha(mask)
    colored_outline = Image.new("RGBA", (SIZE, SIZE), outline_color)
    colored_outline.putalpha(mask)
    result = Image.alpha_composite(colored_outline, layer)
    return result, ImageDraw.Draw(result)


def finish(image, name):
    down = image.resize((OUT_SIZE, OUT_SIZE), Image.Resampling.LANCZOS)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    down.save(OUT_DIR / f"{name}.png", format="PNG", optimize=True)


def face_open_eyes(draw, cy=575, color="#2B2D42"):
    for cx in (405, 619):
        draw.ellipse((cx - 55, cy - 68, cx + 55, cy + 68), fill=color)
        draw.ellipse((cx - 26, cy - 38, cx - 2, cy - 14), fill="#FFFFFF")
        draw.ellipse((cx + 10, cy + 8, cx + 26, cy + 24), fill="#FFFFFF")


def face_happy_eyes(draw, color="#2B2D42"):
    for cx in (405, 619):
        draw.arc((cx - 62, 515, cx + 62, 635), 200, 340, fill=color, width=30)


def blush(draw):
    overlay = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    d.ellipse((255, 650, 365, 720), fill=(255, 105, 135, 120))
    d.ellipse((659, 650, 769, 720), fill=(255, 105, 135, 120))
    return overlay


def smile(draw, width=34, color="#2B2D42", cy=715):
    draw.arc((415, cy - 80, 609, cy + 80), 20, 160, fill=color, width=width)


def frown(draw, width=34, color="#2B2D42", cy=760):
    draw.arc((420, cy - 70, 604, cy + 70), 200, 340, fill=color, width=width)


def open_mouth(draw, color="#2B2D42", tongue="#FF7B9C", cy=745):
    draw.ellipse((438, cy - 80, 586, cy + 92), fill=color)
    draw.ellipse((473, cy + 18, 551, cy + 82), fill=tongue)


def whiskers(draw, color="#5C4A3D"):
    for y in (690, 750):
        draw.line((205, y, 320, y + 18), fill=color, width=12)
        draw.line((704, y + 18, 819, y), fill=color, width=12)


def make_stickers():
    # 1. Привет
    img, d = base_cat("#FFD166", "#FF8FA3")
    face_open_eyes(d)
    smile(d)
    whiskers(d)
    d.ellipse((700, 700, 860, 860), fill="#FFD166")
    d.arc((700, 700, 860, 860), 20, 160, fill="#2B2D42", width=28)
    img = Image.alpha_composite(img, blush(d))
    finish(img, "cat_hello")

    # 2. Любовь
    img, d = base_cat("#FF8FA3", "#FFC2D1")
    for cx in (405, 619):
        heart(d, cx, 585, 120, "#E63963")
    smile(d, color="#7A1F3D")
    whiskers(d, "#7A1F3D")
    heart(d, 810, 255, 105, "#FF4D79")
    heart(d, 220, 290, 72, "#FF4D79")
    img = Image.alpha_composite(img, blush(d))
    finish(img, "cat_love")

    # 3. Смех
    img, d = base_cat("#FFB347", "#FFD08A")
    face_happy_eyes(d)
    open_mouth(d)
    whiskers(d)
    # Слёзы смеха
    d.ellipse((300, 610, 348, 690), fill="#4CC9F0")
    d.ellipse((676, 610, 724, 690), fill="#4CC9F0")
    img = Image.alpha_composite(img, blush(d))
    finish(img, "cat_laugh")

    # 4. Вау
    img, d = base_cat("#7B9BFF", "#B7C8FF")
    for cx in (405, 619):
        d.ellipse((cx - 74, 490, cx + 74, 665), fill="#FFFFFF")
        d.ellipse((cx - 42, 540, cx + 42, 660), fill="#2B2D42")
        d.ellipse((cx - 18, 560, cx + 4, 582), fill="#FFFFFF")
    d.ellipse((468, 720, 556, 830), fill="#2B2D42")
    sparkle(d, 190, 215, 68, "#FFE066")
    sparkle(d, 840, 370, 52, "#FFE066")
    img = Image.alpha_composite(img, blush(d))
    finish(img, "cat_wow")

    # 5. Грусть
    img, d = base_cat("#8EA9C1", "#B8CCDE")
    for cx in (405, 619):
        d.ellipse((cx - 48, 555, cx + 48, 650), fill="#2B2D42")
        d.ellipse((cx - 22, 575, cx - 4, 595), fill="#FFFFFF")
        d.arc((cx - 68, 505, cx + 68, 570), 200, 340, fill="#2B2D42", width=24)
    frown(d)
    whiskers(d, "#3D566E")
    d.polygon([(640, 650), (690, 720), (668, 790), (620, 735)], fill="#4CC9F0")
    d.ellipse((610, 735, 680, 800), fill="#4CC9F0")
    img = Image.alpha_composite(img, blush(d))
    finish(img, "cat_sad")

    # 6. Злость
    img, d = base_cat("#FF6B6B", "#FFB3B3")
    for cx in (405, 619):
        d.ellipse((cx - 48, 565, cx + 48, 660), fill="#2B2D42")
        d.ellipse((cx - 22, 585, cx - 4, 603), fill="#FFFFFF")
    d.line((330, 505, 460, 560), fill="#2B2D42", width=34)
    d.line((694, 505, 564, 560), fill="#2B2D42", width=34)
    frown(d)
    whiskers(d, "#6B2020")
    d.arc((730, 240, 880, 390), 0, 120, fill="#FF3B3B", width=32)
    d.arc((730, 240, 880, 390), 180, 300, fill="#FF3B3B", width=32)
    d.arc((730, 240, 880, 390), 60, 180, fill="#FF3B3B", width=32)
    d.arc((730, 240, 880, 390), 240, 360, fill="#FF3B3B", width=32)
    finish(img, "cat_angry")

    # 7. Ок
    img, d = base_cat("#8CE99A", "#C4F5CC")
    # Подмигивание
    d.ellipse((352, 505, 462, 645), fill="#2B2D42")
    d.ellipse((378, 548, 404, 574), fill="#FFFFFF")
    d.arc((555, 515, 683, 635), 200, 340, fill="#2B2D42", width=30)
    smile(d)
    whiskers(d, "#2F6B3A")
    img = Image.alpha_composite(img, blush(d))
    finish(img, "cat_ok")

    # 8. Спасибо
    img, d = base_cat("#B197FC", "#D7C8FF")
    face_happy_eyes(d, "#3B2A63")
    smile(d, color="#3B2A63")
    heart(d, 512, 815, 105, "#FF6B9A")
    whiskers(d, "#4B3A73")
    img = Image.alpha_composite(img, blush(d))
    finish(img, "cat_thanks")

    # 9. Сплю
    img, d = base_cat("#5C7CFA", "#A5B8FF")
    face_happy_eyes(d, "#FFFFFF")
    d.ellipse((474, 735, 550, 790), fill="#2B2D42")
    z_letter(d, 745, 185, 86, 86, "#FFFFFF", width=26)
    z_letter(d, 835, 290, 58, 58, "#FFE066", width=20)
    z_letter(d, 650, 125, 54, 54, "#FFE066", width=18)
    img = Image.alpha_composite(img, blush(d))
    finish(img, "cat_sleep")

    # 10. Ура
    img, d = base_cat("#F783AC", "#FFD0E0")
    face_happy_eyes(d, "#5A1E3C")
    open_mouth(d, color="#5A1E3C", tongue="#FFD166")
    whiskers(d, "#7A2A4A")
    # Колпак и конфетти
    d.polygon([(420, 290), (512, 80), (604, 290)], fill="#7B61FF")
    d.ellipse((495, 50, 545, 100), fill="#FFE066")
    d.ellipse((450, 150, 485, 185), fill="#FFE066")
    d.ellipse((540, 180, 580, 220), fill="#4CC9F0")
    sparkle(d, 215, 430, 46, "#FFE066")
    sparkle(d, 820, 500, 40, "#4CC9F0")
    img = Image.alpha_composite(img, blush(d))
    finish(img, "cat_party")

    # 11. Думаю
    img, d = base_cat("#D0BFFF", "#EBDDFF")
    for cx in (405, 619):
        d.ellipse((cx - 52, 545, cx + 52, 655), fill="#FFFFFF")
        d.ellipse((cx - 12, 555, cx + 40, 625), fill="#2B2D42")
        d.ellipse((cx + 6, 572, cx + 22, 588), fill="#FFFFFF")
    d.line((557, 760, 615, 760), fill="#2B2D42", width=28)
    d.line((330, 495, 445, 520), fill="#2B2D42", width=24)
    d.line((575, 520, 690, 480), fill="#2B2D42", width=24)
    d.ellipse((760, 450, 810, 500), fill="#FFFFFF")
    d.ellipse((820, 390, 850, 420), fill="#FFFFFF")
    d.ellipse((858, 345, 875, 362), fill="#FFFFFF")
    img = Image.alpha_composite(img, blush(d))
    finish(img, "cat_think")

    # 12. Пока
    img, d = base_cat("#FFC078", "#FFE0BD")
    d.arc((342, 515, 468, 635), 200, 340, fill="#2B2D42", width=30)
    d.ellipse((560, 510, 670, 650), fill="#2B2D42")
    d.ellipse((585, 548, 611, 574), fill="#FFFFFF")
    smile(d, color="#6B3D12")
    whiskers(d, "#7A4A1E")
    # Лапка
    d.ellipse((700, 675, 880, 845), fill="#FFC078")
    d.arc((700, 675, 880, 845), 200, 340, fill="#6B3D12", width=24)
    d.ellipse((750, 725, 790, 765), fill="#6B3D12")
    d.ellipse((810, 735, 850, 775), fill="#6B3D12")
    img = Image.alpha_composite(img, blush(d))
    finish(img, "cat_bye")


if __name__ == "__main__":
    make_stickers()
    files = sorted(OUT_DIR.glob("*.png"))
    print("Generated", len(files), "stickers:", ", ".join(p.name for p in files))
