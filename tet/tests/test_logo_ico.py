from PIL import Image

import make_logo_ico


def test_make_logo_ico_exports_png_like_256_icon(tmp_path, monkeypatch):
    png_path = tmp_path / "tet_logo.png"
    ico_path = tmp_path / "tet_logo.ico"

    source = Image.new("RGBA", (512, 512), (255, 0, 0, 255))
    source.save(png_path)

    monkeypatch.setattr(make_logo_ico, "PNG_PATH", png_path)
    monkeypatch.setattr(make_logo_ico, "ICO_PATH", ico_path)

    make_logo_ico.main()

    with Image.open(ico_path) as ico:
        assert ico.size == (256, 256)
