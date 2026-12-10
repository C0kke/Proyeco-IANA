"""
Pruebas unitarias para app/assets.py (resolución de rutas de assets y codificación Base64).
"""

import os
from unittest.mock import patch
from app import assets


def test_get_public_asset_path_primary_dir(tmp_path, monkeypatch):
    public_dir = tmp_path / "public"
    public_dir.mkdir()
    img = public_dir / "logo.png"
    img.write_bytes(b"\x89PNG\r\n")

    monkeypatch.setattr(assets, "PUBLIC_DIR", str(public_dir))
    monkeypatch.setattr(assets, "BASE_DIR", str(tmp_path / "other"))

    assert assets.get_public_asset_path("logo.png") == str(img)


def test_get_public_asset_path_cwd_fallback(tmp_path, monkeypatch):
    cwd_public = tmp_path / "public"
    cwd_public.mkdir()
    img = cwd_public / "icon.ico"
    img.write_bytes(b"ICO")

    monkeypatch.setattr(assets, "PUBLIC_DIR", str(tmp_path / "missing_primary"))
    monkeypatch.setattr(assets, "BASE_DIR", str(tmp_path / "missing_base"))
    monkeypatch.chdir(tmp_path)

    assert assets.get_public_asset_path("icon.ico") == str(img)


def test_get_public_asset_path_base_dir_fallback(tmp_path, monkeypatch):
    base_dir = tmp_path / "app_base"
    base_public = base_dir / "public"
    base_public.mkdir(parents=True)
    img = base_public / "banner.jpg"
    img.write_bytes(b"JPG")

    empty_cwd = tmp_path / "empty_cwd"
    empty_cwd.mkdir()

    monkeypatch.setattr(assets, "PUBLIC_DIR", str(tmp_path / "missing_primary"))
    monkeypatch.setattr(assets, "BASE_DIR", str(base_dir))
    monkeypatch.chdir(empty_cwd)

    assert assets.get_public_asset_path("banner.jpg") == str(img)


def test_get_public_asset_path_not_found(tmp_path, monkeypatch):
    monkeypatch.setattr(assets, "PUBLIC_DIR", str(tmp_path / "no1"))
    monkeypatch.setattr(assets, "BASE_DIR", str(tmp_path / "no2"))
    monkeypatch.chdir(tmp_path)

    assert assets.get_public_asset_path("does_not_exist.png") == ""


def test_get_asset_base64_png_and_ico_and_jpg(tmp_path, monkeypatch):
    public_dir = tmp_path / "public"
    public_dir.mkdir()
    (public_dir / "logo.png").write_bytes(b"pngdata")
    (public_dir / "favicon.ico").write_bytes(b"icodata")
    (public_dir / "photo.jpeg").write_bytes(b"jpgdata")

    monkeypatch.setattr(assets, "PUBLIC_DIR", str(public_dir))

    png_uri = assets.get_asset_base64("logo.png")
    assert png_uri is not None and png_uri.startswith("data:image/png;base64,")

    ico_uri = assets.get_asset_base64("favicon.ico")
    assert ico_uri is not None and ico_uri.startswith("data:image/x-icon;base64,")

    jpg_uri = assets.get_asset_base64("photo.jpeg")
    assert jpg_uri is not None and jpg_uri.startswith("data:image/jpeg;base64,")


def test_get_asset_base64_missing_and_read_error(tmp_path, monkeypatch):
    public_dir = tmp_path / "public"
    public_dir.mkdir()
    broken = public_dir / "broken.png"
    broken.write_bytes(b"data")

    monkeypatch.setattr(assets, "PUBLIC_DIR", str(public_dir))
    monkeypatch.setattr(assets, "BASE_DIR", str(tmp_path / "no_base"))
    monkeypatch.chdir(tmp_path)

    assert assets.get_asset_base64("nonexistent.png") is None

    with patch("builtins.open", side_effect=OSError("Permission denied")):
        assert assets.get_asset_base64("broken.png") is None
