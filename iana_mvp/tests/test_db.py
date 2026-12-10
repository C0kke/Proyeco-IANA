"""
Pruebas unitarias para app/db.py (cliente Supabase, autenticación, proyectos, documentos y fallback local).
Todas las interacciones con Supabase se simulan con mocks aislados sin usar credenciales reales.
"""

import os
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from app import db


def _make_mock_client():
    client = MagicMock()
    client.storage.session.headers = {}
    client.storage._headers = {}
    return client


def test_get_supabase_client_with_and_without_jwt(monkeypatch):
    mock_client = _make_mock_client()
    monkeypatch.setattr(db, "SUPABASE_URL", "https://mock.supabase.local")
    monkeypatch.setattr(db, "SUPABASE_PUBLISHABLE_KEY", "mock_pub_key")
    monkeypatch.setattr(db, "SUPABASE_SECRET_KEY", "mock_sec_key")

    with patch("app.db.create_client", return_value=mock_client) as mock_create:
        c1 = db.get_supabase_client("access_tok:::refresh_tok")
        assert c1 is mock_client
        mock_create.assert_called_with("https://mock.supabase.local", "mock_pub_key")
        mock_client.postgrest.auth.assert_called_with("access_tok")
        assert mock_client.storage.session.headers["Authorization"] == "Bearer access_tok"
        assert mock_client.storage._headers["Authorization"] == "Bearer access_tok"

        c2 = db.get_supabase_client(None)
        assert c2 is mock_client
        mock_create.assert_called_with("https://mock.supabase.local", "mock_sec_key")


def test_sign_in_user_success_failure_and_exception():
    mock_client = _make_mock_client()
    fake_session = SimpleNamespace(access_token="acc1", refresh_token="ref1")
    fake_user = SimpleNamespace(id="u1", email="user@example.com")

    with patch("app.db.get_supabase_client", return_value=mock_client):
        mock_client.auth.sign_in_with_password.return_value = SimpleNamespace(session=fake_session, user=fake_user)
        res = db.sign_in_user("user@example.com", "dummy_input")
        assert res["success"] is True
        assert res["jwt_token"] == "acc1:::ref1"
        assert res["user"] == fake_user

        mock_client.auth.sign_in_with_password.return_value = SimpleNamespace(session=None, user=None)
        res_fail = db.sign_in_user("user@example.com", "dummy_input")
        assert res_fail["success"] is False

        mock_client.auth.sign_in_with_password.side_effect = RuntimeError("Auth down")
        res_err = db.sign_in_user("user@example.com", "dummy_input")
        assert res_err["success"] is False
        assert "Auth down" in res_err["error"]


def test_sign_up_user_success_failure_and_exception():
    mock_client = _make_mock_client()
    fake_user = SimpleNamespace(id="u2", email="new@example.com")

    with patch("app.db.get_supabase_client", return_value=mock_client):
        mock_client.auth.sign_up.return_value = SimpleNamespace(user=fake_user)
        res = db.sign_up_user("new@example.com", "dummy_input", "Test", "+56900000000", "1-9", "architect")
        assert res["success"] is True
        assert res["user"] == fake_user

        mock_client.auth.sign_up.return_value = SimpleNamespace(user=None)
        res_fail = db.sign_up_user("new@example.com", "dummy_input", "Test", "", "1-9", "architect")
        assert res_fail["success"] is False

        mock_client.auth.sign_up.side_effect = RuntimeError("Signup error")
        res_err = db.sign_up_user("new@example.com", "dummy_input", "Test", "", "1-9", "architect")
        assert res_err["success"] is False


def test_verify_jwt_session_valid_refresh_invalid_and_exception():
    mock_client = _make_mock_client()
    fake_user = SimpleNamespace(id="u1")

    with patch("app.db.get_supabase_client", return_value=mock_client):
        # 1. Valid access token
        mock_client.auth.get_user.return_value = SimpleNamespace(user=fake_user)
        res = db.verify_jwt_session("valid_acc:::valid_ref")
        assert res["success"] is True
        assert res["user"] == fake_user

        # 2. Expired access token -> refreshed successfully
        mock_client.auth.get_user.side_effect = RuntimeError("Expired")
        mock_client.auth.refresh_session.return_value = SimpleNamespace(
            session=SimpleNamespace(access_token="new_acc", refresh_token="new_ref"),
            user=fake_user,
        )
        res_ref = db.verify_jwt_session("old_acc:::valid_ref")
        assert res_ref["success"] is True
        assert res_ref["refreshed"] is True
        assert res_ref["jwt_token"] == "new_acc:::new_ref"

        # 3. Expired access token with no refresh token -> invalid
        res_inv = db.verify_jwt_session("old_acc_only")
        assert res_inv["success"] is False

        # 4. Refresh fails with exception
        mock_client.auth.refresh_session.side_effect = RuntimeError("Refresh failed")
        res_exc = db.verify_jwt_session("old_acc:::bad_ref")
        assert res_exc["success"] is False
        assert "Refresh failed" in res_exc["error"]


def test_create_and_list_projects():
    mock_client = _make_mock_client()

    with patch("app.db.get_supabase_client", return_value=mock_client):
        mock_client.table.return_value.insert.return_value.execute.return_value = SimpleNamespace(data=[{"id": "p1"}])
        assert db.create_project({"name": "P1"}, "tok")["success"] is True

        mock_client.table.return_value.insert.return_value.execute.return_value = SimpleNamespace(data=[])
        assert db.create_project({"name": "P1"}, "tok")["success"] is False

        mock_client.table.return_value.insert.return_value.execute.side_effect = RuntimeError("DB err")
        assert db.create_project({"name": "P1"}, "tok")["success"] is False

        mock_client.table.return_value.select.return_value.order.return_value.execute.return_value = SimpleNamespace(
            data=[{"id": "p1"}]
        )
        assert db.list_user_projects("tok") == [{"id": "p1"}]

        mock_client.table.return_value.select.return_value.order.return_value.execute.side_effect = RuntimeError("Err")
        assert db.list_user_projects("tok") == []


def test_upload_project_document_supabase_success():
    mock_client = _make_mock_client()
    mock_client.table.return_value.insert.return_value.execute.return_value = SimpleNamespace(
        data=[{"id": "d1", "file_name": "plano.pdf"}]
    )

    with patch("app.db.get_supabase_client", return_value=mock_client):
        res = db.upload_project_document("u1", "p1", "../plano.pdf", b"%PDF-1.4", "site_plan", "tok")
        assert res["success"] is True
        assert res["storage_location"] == "supabase"
        assert res["document"]["id"] == "d1"


def test_upload_project_document_fallback_paths(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATA_DIR", str(tmp_path))
    user_client = _make_mock_client()
    admin_client = _make_mock_client()

    user_client.storage.from_.return_value.upload.side_effect = RuntimeError("Bucket offline")

    # 1. Unauthorized project check
    user_client.table.return_value.select.return_value.eq.return_value.execute.return_value = SimpleNamespace(data=[])
    with patch("app.db.get_supabase_client", return_value=user_client):
        res_unauth = db.upload_project_document("u1", "p1", "..", b"pdf", "cip", "tok")
        assert res_unauth["success"] is False

    # 2. Project check raises error
    user_client.table.return_value.select.return_value.eq.return_value.execute.side_effect = RuntimeError("Check err")
    with patch("app.db.get_supabase_client", return_value=user_client):
        res_chk_err = db.upload_project_document("u1", "p1", "doc.pdf", b"pdf", "cip", "tok")
        assert res_chk_err["success"] is False

    # 3. Local fallback succeeds and DB metadata saves
    user_client.table.return_value.select.return_value.eq.return_value.execute.side_effect = None
    user_client.table.return_value.select.return_value.eq.return_value.execute.return_value = SimpleNamespace(
        data=[{"id": "p1"}]
    )
    admin_client.table.return_value.insert.return_value.execute.return_value = SimpleNamespace(
        data=[{"id": "d_local", "bucket_path": "local://fallback/p1_doc.pdf"}]
    )

    def _client_factory(tok=None):
        return user_client if tok else admin_client

    with patch("app.db.get_supabase_client", side_effect=_client_factory):
        res_fb = db.upload_project_document("u1", "p1", "doc.pdf", b"pdfbytes", "cip", "tok")
        assert res_fb["success"] is True
        assert res_fb["storage_location"] == "local_fallback"
        assert os.path.exists(res_fb["local_path"])

    # 4. Local fallback succeeds but DB metadata insert fails (offline mode)
    admin_client.table.return_value.insert.return_value.execute.side_effect = RuntimeError("DB offline")
    with patch("app.db.get_supabase_client", side_effect=_client_factory):
        res_offline = db.upload_project_document("u1", "p1", "doc2.pdf", b"pdfbytes", "cip", "tok")
        assert res_offline["success"] is True
        assert res_offline["document"]["is_db_offline"] is True

    # 5. Double failure (local write fails too)
    with patch("app.db.get_supabase_client", side_effect=_client_factory), \
         patch("builtins.open", side_effect=OSError("Disk full")):
        res_double = db.upload_project_document("u1", "p1", "doc3.pdf", b"pdfbytes", "cip", "tok")
        assert res_double["success"] is False


def test_save_analysis_update_context_and_list_docs():
    mock_client = _make_mock_client()

    with patch("app.db.get_supabase_client", return_value=mock_client):
        mock_client.table.return_value.insert.return_value.execute.return_value = SimpleNamespace(data=[{"id": "a1"}])
        assert db.save_document_analysis({"document_id": "d1"}, "tok")["success"] is True

        mock_client.table.return_value.insert.return_value.execute.return_value = SimpleNamespace(data=[])
        assert db.save_document_analysis({"document_id": "d1"}, "tok")["success"] is False

        mock_client.table.return_value.insert.return_value.execute.side_effect = RuntimeError("Err")
        assert db.save_document_analysis({"document_id": "d1"}, "tok")["success"] is False

        mock_client.table.return_value.update.return_value.eq.return_value.execute.return_value = SimpleNamespace(
            data=[{"id": "p1"}]
        )
        assert db.update_project_context_db("p1", {"success_probability": 90.0}, "tok")["success"] is True

        mock_client.table.return_value.update.return_value.eq.return_value.execute.return_value = SimpleNamespace(data=[])
        assert db.update_project_context_db("p1", {}, "tok")["success"] is False

        mock_client.table.return_value.update.return_value.eq.return_value.execute.side_effect = RuntimeError("Err")
        assert db.update_project_context_db("p1", {}, "tok")["success"] is False

        mock_client.table.return_value.select.return_value.eq.return_value.execute.return_value = SimpleNamespace(
            data=[{"id": "d1"}]
        )
        assert db.list_project_documents("p1", "tok") == [{"id": "d1"}]

        mock_client.table.return_value.select.return_value.eq.return_value.execute.side_effect = RuntimeError("Err")
        assert db.list_project_documents("p1", "tok") == []


def test_delete_project_document_and_delete_project(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATA_DIR", str(tmp_path))
    fb_dir = tmp_path / "uploads" / "fallback"
    fb_dir.mkdir(parents=True)
    fb_file = fb_dir / "p1_a.pdf"
    fb_file.write_bytes(b"abc")

    mock_client = _make_mock_client()

    with patch("app.db.get_supabase_client", return_value=mock_client):
        # Not found
        mock_client.table.return_value.select.return_value.eq.return_value.execute.return_value = SimpleNamespace(data=[])
        assert db.delete_project_document("d_missing", "tok")["success"] is False

        # Local fallback delete
        mock_client.table.return_value.select.return_value.eq.return_value.execute.return_value = SimpleNamespace(
            data=[{"id": "d1", "bucket_path": "local://fallback/p1_a.pdf"}]
        )
        res_local = db.delete_project_document("d1", "tok")
        assert res_local["success"] is True
        assert not fb_file.exists()

        # Remote storage delete
        mock_client.table.return_value.select.return_value.eq.return_value.execute.return_value = SimpleNamespace(
            data=[{"id": "d2", "bucket_path": "u1/p1/cip/a.pdf"}]
        )
        res_remote = db.delete_project_document("d2", "tok")
        assert res_remote["success"] is True
        mock_client.storage.from_.return_value.remove.assert_called_with(["u1/p1/cip/a.pdf"])

        # delete_project with both local and remote docs
        fb_file2 = fb_dir / "p1_b.pdf"
        fb_file2.write_bytes(b"xyz")
        mock_client.table.return_value.select.return_value.eq.return_value.execute.return_value = SimpleNamespace(
            data=[
                {"id": "d1", "bucket_path": "local://fallback/p1_b.pdf"},
                {"id": "d2", "bucket_path": "u1/p1/ett/b.pdf"},
            ]
        )
        res_proj = db.delete_project("p1", "tok")
        assert res_proj["success"] is True
        assert not fb_file2.exists()

        # delete_project exception
        mock_client.table.return_value.select.return_value.eq.return_value.execute.side_effect = RuntimeError("Del err")
        assert db.delete_project("p1", "tok")["success"] is False


def test_get_document_file_bytes(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DATA_DIR", str(tmp_path))
    fb_dir = tmp_path / "uploads" / "fallback"
    fb_dir.mkdir(parents=True)
    fb_file = fb_dir / "doc.pdf"
    fb_file.write_bytes(b"LOCAL_BYTES")

    assert db.get_document_file_bytes({}, "tok") is None
    assert db.get_document_file_bytes({"bucket_path": "local://fallback/doc.pdf"}, "tok") == b"LOCAL_BYTES"
    assert db.get_document_file_bytes({"bucket_path": "local://fallback/missing.pdf"}, "tok") is None

    mock_client = _make_mock_client()
    mock_client.storage.from_.return_value.download.return_value = b"REMOTE_BYTES"
    with patch("app.db.get_supabase_client", return_value=mock_client):
        assert db.get_document_file_bytes({"bucket_path": "u1/p1/cip/doc.pdf"}, "tok") == b"REMOTE_BYTES"

        mock_client.storage.from_.return_value.download.side_effect = RuntimeError("Download err")
        assert db.get_document_file_bytes({"bucket_path": "u1/p1/cip/doc.pdf"}, "tok") is None
