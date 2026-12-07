import numpy as np
import pytest
from PIL import Image, ImageDraw

from altyazi.overlay import OverlayRenderer, RenderedBand, _load_font, find_font, wrap_text


def _contains(outer, inner) -> bool:
    return (
        outer[0] <= inner[0]
        and outer[1] <= inner[1]
        and outer[2] >= inner[2]
        and outer[3] >= inner[3]
    )


@pytest.fixture(scope="module")
def renderer() -> OverlayRenderer:
    return OverlayRenderer()


def test_band_covers_english_text_and_stays_in_frame(renderer):
    cover = (500, 900, 1400, 950)
    band = renderer.prepare("Yakınımda kal.", (1920, 1080), cover)
    assert band.text == "Yakınımda kal."
    assert _contains(band.rect, cover)
    x0, y0, x1, y1 = band.rect
    assert x0 >= 0 and y0 >= 0 and x1 <= 1920 and y1 <= 1080
    # Centred on the English line.
    assert abs((x0 + x1) / 2 - 950) <= 1
    assert band.image.dtype == np.uint8 and band.image.shape[2] == 3


def test_band_is_black_with_bright_text(renderer):
    band = renderer.prepare("Şimdi gidiyoruz, çabuk ol!", (1280, 720), (300, 600, 980, 640))
    img = band.image
    assert img[0, 0].tolist() == [0, 0, 0]  # corner is background
    assert (img.max(axis=2) > 200).sum() > 100  # glyphs were drawn


def test_long_text_wraps_within_max_lines(renderer):
    text = " ".join(["çok uzun bir Türkçe cümle"] * 12)
    band = renderer.prepare(text, (1280, 720), (400, 620, 880, 650))
    x0, y0, x1, y1 = band.rect
    assert x1 - x0 <= 1280
    assert y1 - y0 < 720 * 0.5  # font shrank instead of filling the screen


def test_band_near_bottom_edge_is_shifted_inside(renderer):
    band = renderer.prepare("Merhaba", (640, 360), (200, 340, 440, 360))
    assert band.rect[3] <= 360


def test_band_is_wider_than_short_english_line(renderer):
    band = renderer.prepare("Evet.", (1920, 1080), (930, 950, 990, 990))
    x0, _, x1, _ = band.rect
    assert x1 - x0 >= 990 - 930


def test_apply_pastes_band_in_place():
    frame = np.full((100, 200, 3), 50, np.uint8)
    image = np.full((20, 40, 3), 200, np.uint8)
    band = RenderedBand(10, 70, image, "x")
    out = OverlayRenderer.apply(frame, band)
    assert out is frame
    assert (frame[70:90, 10:50] == 200).all()
    assert (frame[:70] == 50).all()
    assert (frame[:, 50:] == 50).all()


def test_apply_clips_bands_outside_frame():
    frame = np.zeros((50, 50, 3), np.uint8)
    band = RenderedBand(40, 40, np.full((20, 20, 3), 255, np.uint8), "x")
    OverlayRenderer.apply(frame, band)
    assert (frame[40:, 40:] == 255).all()
    assert frame[:40].max() == 0
    gone = RenderedBand(60, 60, np.full((5, 5, 3), 255, np.uint8), "x")
    before = frame.copy()
    OverlayRenderer.apply(frame, gone)
    assert (frame == before).all()


def test_wrap_text():
    draw = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    font = _load_font(find_font(), 20)
    assert wrap_text("", font, 100, draw) == []
    lines = wrap_text("bir iki üç dört beş altı yedi sekiz", font, 80, draw)
    assert len(lines) > 1
    assert " ".join(lines) == "bir iki üç dört beş altı yedi sekiz"
    for line in lines:
        assert draw.textlength(line, font=font) <= 80 or " " not in line


def test_find_font_falls_back_when_missing(tmp_path, capsys):
    fallback = find_font(str(tmp_path / "missing.ttf"))
    assert "Font not found" in capsys.readouterr().err
    assert fallback == find_font()
    real = tmp_path / "x.ttf"
    real.write_bytes(b"")
    assert find_font(str(real)) == str(real)


def test_band_colors_follow_settings():
    r = OverlayRenderer(text_color=(255, 255, 0), band_color=(0, 0, 128))
    band = r.prepare("Sarı yazı", (1280, 720), (400, 600, 880, 640))
    assert band.image[0, 0].tolist() == [128, 0, 0]  # BGR of the band colour
    assert band.alpha is None
    yellowish = (
        (band.image[:, :, 0] < 60) & (band.image[:, :, 1] > 200) & (band.image[:, :, 2] > 200)
    )
    assert yellowish.sum() > 50


def test_see_through_band_blends_background_but_keeps_text_solid():
    r = OverlayRenderer(band_opacity=0.5)
    band = r.prepare("Yarı saydam", (640, 360), (200, 300, 440, 330))
    assert band.alpha is not None
    assert band.alpha[0, 0] == 128  # background at half opacity
    assert band.alpha.max() == 255  # glyphs fully opaque
    frame = np.full((360, 640, 3), 200, np.uint8)
    OverlayRenderer.apply(frame, band)
    x0, y0, _, _ = band.rect
    assert frame[y0, x0].tolist() == [100, 100, 100]  # 50% black over 200


def test_from_settings():
    from altyazi.config import Settings

    r = OverlayRenderer.from_settings(
        Settings(text_color="#00FF00", band_color="#102030", band_opacity=0.8, max_font_size=30)
    )
    assert r.text_color == (0, 255, 0)
    assert r.band_color == (16, 32, 48)
    assert r.band_opacity == 0.8
    assert r.max_font_size == 30
