"""
Pruebas unitarias para la lógica de utilidades dentro de components/
(geolocalización de comunas, carga de regiones, historial local de análisis).
"""

import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from components import dialogs, project_dashboard


def test_load_regions_and_communes_success_and_missing(tmp_path, monkeypatch):
    knowledge_dir = tmp_path / "knowledge"
    knowledge_dir.mkdir()
    reg_file = knowledge_dir / "regiones.json"
    reg_file.write_text(
        json.dumps({"regions": [{"name": "Coquimbo", "communes": [{"name": "Coquimbo", "lat": -29.95, "lng": -71.34}]}]}),
        encoding="utf-8",
    )

    monkeypatch.setattr(dialogs, "BASE_DIR", str(tmp_path))
    dialogs.load_regions_and_communes.clear()
    data = dialogs.load_regions_and_communes()
    assert len(data["regions"]) == 1
    assert data["regions"][0]["name"] == "Coquimbo"

    # Ruta sin regiones.json -> fallback vacío
    monkeypatch.setattr(dialogs, "BASE_DIR", str(tmp_path / "missing"))
    dialogs.load_regions_and_communes.clear()
    assert dialogs.load_regions_and_communes() == {"regions": []}


def test_get_commune_coordinates_local_nominatim_and_fallbacks(tmp_path, monkeypatch):
    knowledge_dir = tmp_path / "knowledge"
    knowledge_dir.mkdir()
    reg_file = knowledge_dir / "regiones.json"
    reg_file.write_text(
        json.dumps(
            {
                "regions": [
                    {
                        "name": "Coquimbo",
                        "communes": [
                            {"name": "La Serena", "lat": -29.90, "lng": -71.25},
                            {"name": "Comuna Sin Coords"},
                        ],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(dialogs, "BASE_DIR", str(tmp_path))

    # 1. Coordenadas exactas desde regiones.json
    assert dialogs.get_commune_coordinates("Coquimbo", "La Serena") == (-29.90, -71.25)

    # 2. Fallback a Nominatim (mockeado)
    mock_resp = SimpleNamespace(status_code=200, json=lambda: [{"lat": "-30.01", "lon": "-71.10"}])
    mock_client_instance = MagicMock()
    mock_client_instance.__enter__.return_value.get.return_value = mock_resp
    with patch("httpx.Client", return_value=mock_client_instance):
        assert dialogs.get_commune_coordinates("Coquimbo", "Comuna Sin Coords") == (-30.01, -71.10)

    # 3. Nominatim falla -> fallback primera comuna de la región
    with patch("httpx.Client", side_effect=RuntimeError("Offline")):
        assert dialogs.get_commune_coordinates("Coquimbo", "Comuna Sin Coords") == (-29.90, -71.25)

    # 4. Región desconocida y Nominatim falla -> fallback Santiago
    with patch("httpx.Client", side_effect=RuntimeError("Offline")):
        assert dialogs.get_commune_coordinates("Region Inexistente", "Otra") == (-33.4489, -70.6693)


def test_get_jobs_history_filters_by_user_and_project(tmp_path, monkeypatch):
    results_dir = tmp_path / "results"
    results_dir.mkdir()

    # Archivo válido por project_id
    (results_dir / "job1.json").write_text(
        json.dumps(
            {
                "job_id": "job1",
                "user_id": "u1",
                "project_id": "p1",
                "filename": "plano1.pdf",
                "project_name": "Casa Norte",
                "success_probability": 85.0,
            }
        ),
        encoding="utf-8",
    )
    # Archivo válido legado por project_name
    (results_dir / "job2.json").write_text(
        json.dumps(
            {
                "job_id": "job2",
                "user_id": "u1",
                "filename": "plano2.pdf",
                "project_name": "Casa Norte",
                "success_probability": 90.0,
            }
        ),
        encoding="utf-8",
    )
    # Archivo de otro usuario (debe ignorarse)
    (results_dir / "job3.json").write_text(
        json.dumps({"job_id": "job3", "user_id": "u_other", "project_id": "p1", "filename": "x.pdf"}),
        encoding="utf-8",
    )
    # Archivo corrupto (debe ignorarse sin romper)
    (results_dir / "broken.json").write_text("{bad json", encoding="utf-8")

    fake_session = {
        "user": SimpleNamespace(id="u1"),
        "active_project": {"id": "p1", "name": "Casa Norte"},
    }
    monkeypatch.setattr(project_dashboard.st, "session_state", fake_session)

    history = project_dashboard.get_jobs_history("p1", str(results_dir))
    job_ids = {item["job_id"] for item in history}
    assert job_ids == {"job1", "job2"}

    assert project_dashboard.get_jobs_history("p1", str(tmp_path / "missing_dir")) == []
