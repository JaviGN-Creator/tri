import io

from PIL import Image

from tri.exports.images import THUMB_PX, make_thumbnail, thumb_name


def test_thumbnail_is_small_webp_and_keeps_transparency():
    src = Image.new("RGBA", (1200, 800), (74, 203, 214, 0))
    buf = io.BytesIO(); src.save(buf, "PNG")
    out = Image.open(io.BytesIO(make_thumbnail(buf.getvalue())))
    assert out.format == "WEBP"
    assert max(out.size) == THUMB_PX and out.size == (320, 213)
    assert out.mode == "RGBA"


def test_thumb_name_is_stable_per_url():
    a = thumb_name("https://static.tp-link.com/a.png")
    assert a == thumb_name("https://static.tp-link.com/a.png") and a.endswith(".webp")
    assert a != thumb_name("https://static.tp-link.com/b.png")
