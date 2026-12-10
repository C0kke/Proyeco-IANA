"""
Pruebas de Integración y Endpoints para el Backend FastAPI (app/main.py).
Utiliza TestClient de FastAPI para simular peticiones HTTP sin necesidad de levantar el servidor web real.
"""

import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


# ==============================================================================
# 1. PRUEBAS DE SALUD Y VERSIÓN DE LA API
# ==============================================================================

def test_api_version_endpoint():
    """
    CASO COMÚN: Verificar que el endpoint de salud/versión /api/version retorne HTTP 200
    y devuelva el número de versión correcto del backend.
    """
    response = client.get("/api/version")
    assert response.status_code == 200
    data = response.json()
    assert "version" in data
    assert isinstance(data["version"], str)


# ==============================================================================
# 2. PRUEBAS DE RUTAS Y CORD / CABECERAS (edge cases)
# ==============================================================================

def test_non_existent_route_returns_404():
    """
    / ERROR: Petición a una ruta no registrada.
    Debe responder con un estado HTTP 404 Not Found estandarizado.
    """
    response = client.get("/api/endpoint_inexistente_123")
    assert response.status_code == 404


# ==============================================================================
# 3. PRUEBAS DE AUTENTICACIÓN Y ENDPOINTS PROTEGIDOS (MOCKED)
# ==============================================================================

def _auth_headers():
    return {"Authorization": "Bearer dummy_jwt_token"}


def test_auth_login_and_register_endpoints(mocker):
    from types import SimpleNamespace

    fake_user = SimpleNamespace(id="u1", email="user@example.com", user_metadata={"name": "Ana"})

    mocker.patch(
        "app.main.sign_in_user",
        return_value={"success": True, "jwt_token": "tok123", "user": fake_user},
    )
    r_ok = client.post("/api/auth/login", json={"email": "user@example.com", "password": "dummy_input"})
    assert r_ok.status_code == 200
    assert r_ok.json()["jwt_token"] == "tok123"

    mocker.patch("app.main.sign_in_user", return_value={"success": False, "error": "Credenciales inválidas"})
    r_fail = client.post("/api/auth/login", json={"email": "user@example.com", "password": "wrong"})
    assert r_fail.status_code == 400

    mocker.patch("app.main.sign_up_user", return_value={"success": True, "user": fake_user})
    r_reg = client.post(
        "/api/auth/register",
        json={"email": "new@example.com", "password": "dummy_input", "name": "Ana", "rut": "1-9"},
    )
    assert r_reg.status_code == 200
    assert r_reg.json()["user_id"] == "u1"

    mocker.patch("app.main.sign_up_user", return_value={"success": False, "error": "Correo duplicado"})
    r_reg_fail = client.post(
        "/api/auth/register",
        json={"email": "new@example.com", "password": "dummy_input", "name": "Ana", "rut": "1-9"},
    )
    assert r_reg_fail.status_code == 400


def test_protected_endpoint_auth_errors(mocker):
    # Sin header Authorization
    r_no_hdr = client.get("/api/projects")
    assert r_no_hdr.status_code == 401

    # Token inválido
    mocker.patch("app.main.verify_jwt_session", return_value={"success": False, "error": "Expirado"})
    r_bad_tok = client.get("/api/projects", headers=_auth_headers())
    assert r_bad_tok.status_code == 401


def test_projects_endpoints(mocker):
    from types import SimpleNamespace

    fake_user = SimpleNamespace(id="u1", email="user@example.com")
    mocker.patch("app.main.verify_jwt_session", return_value={"success": True, "user": fake_user})
    mocker.patch("app.main.list_user_projects", return_value=[{"id": "p1", "name": "Casa 1"}])

    r_list = client.get("/api/projects", headers=_auth_headers())
    assert r_list.status_code == 200
    assert len(r_list.json()) == 1

    mocker.patch("app.main.create_project", return_value={"success": True, "project": {"id": "p2", "name": "Casa 2"}})
    r_create = client.post(
        "/api/projects",
        headers=_auth_headers(),
        json={"name": "Casa 2", "region": "Coquimbo", "commune": "Coquimbo"},
    )
    assert r_create.status_code == 200
    assert r_create.json()["id"] == "p2"

    mocker.patch("app.main.create_project", return_value={"success": False, "error": "Error DB"})
    r_create_err = client.post(
        "/api/projects",
        headers=_auth_headers(),
        json={"name": "Casa 2", "region": "Coquimbo", "commune": "Coquimbo"},
    )
    assert r_create_err.status_code == 400


def test_upload_status_result_report_jobs_and_pdf(tmp_path, monkeypatch, mocker, sample_pdf):
    import json
    from types import SimpleNamespace
    from app import main as app_main
    from app.ai_verifier import ProjectEvaluation

    uploads_dir = tmp_path / "uploads"
    results_dir = tmp_path / "results"
    uploads_dir.mkdir()
    results_dir.mkdir()
    monkeypatch.setattr(app_main, "UPLOADS", str(uploads_dir))
    monkeypatch.setattr(app_main, "RESULTS", str(results_dir))

    fake_user = SimpleNamespace(id="u_test_1", email="u@example.com")
    mocker.patch("app.main.verify_jwt_session", return_value={"success": True, "user": fake_user})

    # 1. Extensión no soportada -> 400
    r_ext = client.post(
        "/api/upload",
        headers=_auth_headers(),
        files={"file": ("virus.exe", b"data", "application/octet-stream")},
    )
    assert r_ext.status_code == 400

    # 2. Archivo vacío -> 400
    r_empty = client.post(
        "/api/upload",
        headers=_auth_headers(),
        files={"file": ("vacio.pdf", b"", "application/pdf")},
    )
    assert r_empty.status_code == 400

    # 3. Subida exitosa con análisis IA mockeado
    mock_eval = ProjectEvaluation(
        project_name="Proyecto Test",
        success_probability=90.0,
        infractions=[],
        summary_notes="Todo en orden.",
    )
    mocker.patch("app.main.evaluate_project_with_ai", return_value=mock_eval)

    with open(sample_pdf, "rb") as f:
        pdf_bytes = f.read()

    r_up = client.post(
        "/api/upload",
        headers=_auth_headers(),
        files={"file": ("plano.pdf", pdf_bytes, "application/pdf")},
        data={"observaciones": "Prueba"},
    )
    assert r_up.status_code == 200
    job_id = r_up.json()["job_id"]

    # Status / Result / HTML Report / PDF Report / Jobs
    assert client.get(f"/api/status/{job_id}", headers=_auth_headers()).json()["status"] == "DONE"
    assert client.get("/api/status/no_existe", headers=_auth_headers()).json()["status"] == "NOT_FOUND"

    r_res = client.get(f"/api/result/{job_id}", headers=_auth_headers())
    assert r_res.status_code == 200
    assert r_res.json()["project_name"] == "Proyecto Test"
    assert client.get("/api/result/no_existe", headers=_auth_headers()).status_code == 404

    r_html = client.get(f"/api/report/{job_id}", headers=_auth_headers())
    assert r_html.status_code == 200
    assert "Proyecto Test" in r_html.text
    assert client.get("/api/report/no_existe", headers=_auth_headers()).status_code == 404

    r_pdf = client.get(f"/api/report/{job_id}/pdf", headers=_auth_headers())
    assert r_pdf.status_code == 200
    assert r_pdf.content.startswith(b"%PDF")
    assert client.get("/api/report/no_existe/pdf", headers=_auth_headers()).status_code == 404

    # Regeneración de PDF al vuelo si no existe en disco
    pdf_file = results_dir / f"{job_id}.pdf"
    if pdf_file.exists():
        pdf_file.unlink()
    r_pdf_regen = client.get(f"/api/report/{job_id}/pdf", headers=_auth_headers())
    assert r_pdf_regen.status_code == 200

    # Listado de jobs paginado + manejo de JSON corrupto
    (results_dir / "corrupt.json").write_text("{invalid json", encoding="utf-8")
    r_jobs = client.get("/api/jobs?page=0&page_size=0", headers=_auth_headers())
    assert r_jobs.status_code == 200
    assert r_jobs.json()["total_jobs"] == 1


def test_delete_document_endpoint(mocker):
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    fake_user = SimpleNamespace(id="u1", email="u@example.com")
    mocker.patch("app.main.verify_jwt_session", return_value={"success": True, "user": fake_user})

    mock_db = MagicMock()
    mocker.patch("app.db.get_supabase_client", return_value=mock_db)

    # 404 documento no existe
    mock_db.table.return_value.select.return_value.eq.return_value.execute.return_value = SimpleNamespace(data=[])
    assert client.delete("/api/documents/d1", headers=_auth_headers()).status_code == 404

    # 403 otro usuario
    mock_db.table.return_value.select.return_value.eq.return_value.execute.return_value = SimpleNamespace(
        data=[{"id": "d1", "project_id": "p1", "projects": {"user_id": "other_user"}}]
    )
    assert client.delete("/api/documents/d1", headers=_auth_headers()).status_code == 403

    # 200 éxito
    mock_db.table.return_value.select.return_value.eq.return_value.execute.return_value = SimpleNamespace(
        data=[{"id": "d1", "project_id": "p1", "projects": {"user_id": "u1"}}]
    )
    mocker.patch("app.db.delete_project_document", return_value={"success": True})
    mocker.patch("app.ai_verifier.rebuild_project_context", return_value={"success": True})
    r_ok = client.delete("/api/documents/d1", headers=_auth_headers())
    assert r_ok.status_code == 200
    assert r_ok.json()["success"] is True


def test_upload_incremental_project_flow_and_ai_fallback(tmp_path, monkeypatch, mocker, sample_pdf):
    from types import SimpleNamespace
    from unittest.mock import MagicMock
    from app import main as app_main
    from app.ai_verifier import DocumentSpecificAnalysis, ConsolidatedProjectEvaluation

    uploads_dir = tmp_path / "uploads"
    results_dir = tmp_path / "results"
    uploads_dir.mkdir()
    results_dir.mkdir()
    monkeypatch.setattr(app_main, "UPLOADS", str(uploads_dir))
    monkeypatch.setattr(app_main, "RESULTS", str(results_dir))

    fake_user = SimpleNamespace(id="u_inc", email="u@example.com")
    mocker.patch("app.main.verify_jwt_session", return_value={"success": True, "user": fake_user})
    mocker.patch(
        "app.main.upload_project_document",
        return_value={"success": True, "document": {"id": "doc_1"}},
    )
    mock_db = MagicMock()
    mock_db.table.return_value.select.return_value.eq.return_value.execute.return_value = SimpleNamespace(
        data=[
            {
                "id": "p_inc",
                "name": "Edificio Incremental",
                "region": "Coquimbo",
                "commune": "Coquimbo",
                "extracted_metadata": {"zona_prc": "ZU-1"},
                "consolidated_context": "Previo",
                "consolidated_infractions": [],
            }
        ]
    )
    mocker.patch("app.main.get_supabase_client", return_value=mock_db)
    mocker.patch(
        "app.main.evaluate_document_individually",
        return_value=DocumentSpecificAnalysis(
            document_summary="Resumen ETT",
            is_valid_architectural_doc=True,
            infractions=[],
            extracted_metadata=[],
        ),
    )
    mocker.patch("app.main.save_document_analysis", return_value={"success": True})
    mocker.patch(
        "app.main.consolidate_project_context",
        return_value=ConsolidatedProjectEvaluation(
            consolidated_context="Consolidado OK",
            is_valid_project_documentation=True,
            success_probability=94.0,
            consolidated_infractions=[],
            inspected_rules=[],
            extracted_metadata=[],
        ),
    )
    mocker.patch("app.main.update_project_context_db", return_value={"success": True})

    with open(sample_pdf, "rb") as f:
        pdf_bytes = f.read()

    r_inc = client.post(
        "/api/upload",
        headers=_auth_headers(),
        files={"file": ("ett.pdf", pdf_bytes, "application/pdf")},
        data={"project_id": "p_inc", "document_type": "ett", "observaciones": "Obs"},
    )
    assert r_inc.status_code == 200
    assert "job_id" in r_inc.json()

    # Fallback cuando evaluate_project_with_ai falla
    mocker.patch("app.main.evaluate_project_with_ai", side_effect=RuntimeError("Gemini timeout"))
    r_fb = client.post(
        "/api/upload",
        headers=_auth_headers(),
        files={"file": ("plano_fb.pdf", pdf_bytes, "application/pdf")},
    )
    assert r_fb.status_code == 200
    fb_job = r_fb.json()["job_id"]
    fb_res = client.get(f"/api/result/{fb_job}", headers=_auth_headers()).json()
    assert fb_res["infractions"][0]["rule_id"] == "ERROR_SISTEMA"

