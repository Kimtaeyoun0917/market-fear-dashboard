#!/usr/bin/env python3
"""시장 공포 신호등 PWA 아이콘 생성.

아이콘은 다크 네이비 배경 위에 빨강·노랑·초록 3색 신호등을 그린다.
- icons/icon-192.png, icons/icon-512.png   : 목적 any (가장자리까지 배경)
- icons/icon-maskable-192.png, -512.png    : 목적 maskable (가운데 안전 영역 안쪽에만 그림)

실행: python3 scripts/make_icons.py   (저장소 루트 기준)
"""
import os
from PIL import Image, ImageDraw, ImageFilter

BG_TOP = (28, 37, 50)      # #1c2532
BG_BOTTOM = (10, 14, 20)   # #0a0e14
HOUSING = (32, 40, 52)     # #202834
HOUSING_EDGE = (64, 76, 92)
LAMP_OFF = (36, 43, 53)
RED = (255, 74, 58)
AMBER = (255, 176, 32)
GREEN = (20, 212, 136)

SS = 4  # 슈퍼샘플링 배율


def lerp(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def vertical_gradient(size, top, bottom):
    w, h = size
    strip = Image.new("RGB", (1, h))
    px = strip.load()
    for y in range(h):
        px[0, y] = lerp(top, bottom, y / max(1, h - 1))
    return strip.resize((w, h), Image.BILINEAR).convert("RGBA")


def lamp(canvas_size, cx, cy, r, color):
    """램프 하나(글로우 + 원 + 하이라이트)를 RGBA 레이어로."""
    layer = Image.new("RGBA", canvas_size, (0, 0, 0, 0))
    glow = Image.new("RGBA", canvas_size, (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse(
        [cx - r * 1.35, cy - r * 1.35, cx + r * 1.35, cy + r * 1.35], fill=color + (62,))
    layer = Image.alpha_composite(layer, glow.filter(ImageFilter.GaussianBlur(r * 0.5)))

    body = Image.new("RGBA", canvas_size, (0, 0, 0, 0))
    bd = ImageDraw.Draw(body)
    bd.ellipse([cx - r, cy - r, cx + r, cy + r], fill=color + (255,))
    # 아래쪽 살짝 어둡게
    shade = Image.new("RGBA", canvas_size, (0, 0, 0, 0))
    ImageDraw.Draw(shade).ellipse(
        [cx - r, cy - r * 0.10, cx + r, cy + r], fill=(0, 0, 0, 70))
    shade = shade.filter(ImageFilter.GaussianBlur(r * 0.45))
    mask = Image.new("L", canvas_size, 0)
    ImageDraw.Draw(mask).ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
    body = Image.composite(Image.alpha_composite(body, shade), body, mask)

    # 하이라이트
    hi = Image.new("RGBA", canvas_size, (0, 0, 0, 0))
    ImageDraw.Draw(hi).ellipse(
        [cx - r * 0.55, cy - r * 0.68, cx + r * 0.10, cy - r * 0.16],
        fill=(255, 255, 255, 135))
    hi = hi.filter(ImageFilter.GaussianBlur(r * 0.15))
    return Image.alpha_composite(Image.alpha_composite(layer, body), hi)


def draw_icon(size, inset_ratio):
    """inset_ratio: 아이콘 한 변 대비 바깥 여백 비율 (maskable은 크게)."""
    S = size * SS
    img = vertical_gradient((S, S), BG_TOP, BG_BOTTOM)

    inner = S * (1 - inset_ratio * 2)
    off = S * inset_ratio
    hw = inner * 0.50            # 하우징 폭
    hh = inner * 0.92            # 하우징 높이
    x0 = off + (inner - hw) / 2
    y0 = off + (inner - hh) / 2
    x1, y1 = x0 + hw, y0 + hh
    radius = hw * 0.42

    # 그림자
    shadow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle(
        [x0 - hw * 0.02, y0 + hh * 0.02, x1 + hw * 0.02, y1 + hh * 0.06],
        radius=radius, fill=(0, 0, 0, 185))
    img = Image.alpha_composite(img, shadow.filter(ImageFilter.GaussianBlur(inner * 0.03)))

    d = ImageDraw.Draw(img)
    # 하우징
    d.rounded_rectangle([x0, y0, x1, y1], radius=radius, fill=HOUSING + (255,))
    # 안쪽 위 하이라이트 (금속 느낌)
    hl = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(hl).rounded_rectangle(
        [x0 + hw * 0.03, y0 + hh * 0.02, x1 - hw * 0.03, y0 + hh * 0.30],
        radius=radius * 0.7, fill=(255, 255, 255, 16))
    img = Image.alpha_composite(img, hl)

    # 램프 3개 (하우징 모양으로 잘라 안쪽에만 그린다)
    cx = (x0 + x1) / 2
    r = hw * 0.195
    step = hh * 0.295
    cy_mid = (y0 + y1) / 2

    lamps = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    sockets = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sockets)
    for cy in (cy_mid - step, cy_mid, cy_mid + step):
        sd.ellipse([cx - r * 1.16, cy - r * 1.16, cx + r * 1.16, cy + r * 1.16],
                   fill=LAMP_OFF + (255,))
    lamps = Image.alpha_composite(lamps, sockets)
    for cy, color in ((cy_mid - step, RED), (cy_mid, AMBER), (cy_mid + step, GREEN)):
        lamps = Image.alpha_composite(lamps, lamp((S, S), cx, cy, r, color))

    clip = Image.new("L", (S, S), 0)
    ImageDraw.Draw(clip).rounded_rectangle(
        [x0 + hw * 0.02, y0 + hw * 0.02, x1 - hw * 0.02, y1 - hw * 0.02],
        radius=radius * 0.92, fill=255)
    clipped = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    clipped.paste(lamps, (0, 0), Image.composite(clip, Image.new("L", (S, S), 0),
                                                 lamps.split()[3].point(lambda v: 255 if v else 0)))
    img = Image.alpha_composite(img, clipped)

    d = ImageDraw.Draw(img)
    # 테두리
    d.rounded_rectangle([x0, y0, x1, y1], radius=radius,
                        outline=HOUSING_EDGE + (255,), width=max(1, int(S * 0.007)))

    return img.resize((size, size), Image.LANCZOS)


def main():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out = os.path.join(root, "icons")
    os.makedirs(out, exist_ok=True)
    jobs = [
        ("icon-192.png", 192, 0.055),
        ("icon-512.png", 512, 0.055),
        ("icon-maskable-192.png", 192, 0.15),
        ("icon-maskable-512.png", 512, 0.15),
    ]
    for name, size, inset in jobs:
        img = draw_icon(size, inset)
        path = os.path.join(out, name)
        img.convert("RGB").save(path, "PNG", optimize=True)
        print("wrote", path, img.size)


if __name__ == "__main__":
    main()
