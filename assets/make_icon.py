import math
from PIL import Image, ImageDraw

S = 1024
img = Image.new("RGBA", (S, S))
d = ImageDraw.Draw(img)
d.rounded_rectangle((32, 32, S - 32, S - 32), 230, fill="#081622", outline="#3A4F62", width=26)


def star(r, waist, color, dy=0):
    pts = []
    for i in range(8):
        a, k = math.pi / 4 * i - math.pi / 2, r if i % 2 == 0 else waist
        pts.append((S / 2 + k * math.cos(a), S / 2 + dy + k * math.sin(a)))
    d.polygon(pts, fill=color)


d.arc((196, 196, S - 196, S - 196), 20, 250, fill="#6B97C2", width=46)
star(400, 84, "#C5D1DD")
img.save("assets/icon.png")
img.save("assets/icon.ico", sizes=[(s, s) for s in (16, 20, 24, 32, 40, 48, 64, 128, 256)])
