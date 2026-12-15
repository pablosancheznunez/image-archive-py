"""Build the validation image set: the 20 example photographs and altered copies of four of them."""

from pathlib import Path

from PIL import Image

import archive_image as aimg

out = Path(__file__).parent / "images"
out.mkdir(exist_ok=True)
ex = aimg.example()
for f in ex["image_local"]:
    Image.open(f).convert("RGB").save(out / Path(f).name, quality=95)
altered = {
    "met-265967.jpg": ("rot90", lambda im: im.transpose(Image.Transpose.ROTATE_270)),
    "aic-145681.jpg": ("mirror", lambda im: im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)),
    "cma-154825.jpg": (
        "smaller",
        lambda im: im.resize((im.width * 2 // 3, im.height * 2 // 3), Image.LANCZOS),
    ),
    "aic-38930.jpg": ("cropped", lambda im: im.crop((4, 4, im.width - 4, im.height - 4))),
}
for name, (tag, fn) in altered.items():
    src = Path(ex.loc[ex["image_local"].str.endswith(name), "image_local"].iloc[0])
    fn(Image.open(src).convert("RGB")).save(out / f"zz-{tag}-{name}", quality=70)
print(len(list(out.glob("*.jpg"))), "images in", out)
