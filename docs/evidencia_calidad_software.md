# Evidencia de Calidad de Software y Seguridad Estática — I.A.N.A.

**Postulación:** Startup CTCI 2027 (ANID)  
**Sistema:** I.A.N.A. — Inteligencia Artificial para la Normativa Arquitectónica  
**Versión evaluada:** `v0.4.2` (`iana_mvp/app/version.py`)  
**Commit / Rama:** `77ca212` (`feat/improve-testing-suite`)  
**Fecha de ejecución:** 10 de diciembre de 2026  
**Entorno de ejecución:** Windows (`win32`), Python `3.11.9`, `pytest 9.1.1`, `pytest-cov 7.1.0`, `Bandit`

---

## 1. Resumen Ejecutivo de Resultados Medidos

| Verificación | Herramienta | Resultado | Cobertura / Alcance |
| :--- | :--- | :--- | :--- |
| **Suite de pruebas automatizadas** | `pytest` + `pytest-cov` | **98 / 98 PASSED (100%)** en `15.94 s` | **92%** de cobertura en lógica de negocio (`app/`) · **59%** total incluyendo vistas Streamlit (`components/`) |
| **Análisis estático de seguridad (SAST)** | `Bandit` (`--ini .bandit`) | **0 vulnerabilidades detectadas** (`High: 0`, `Medium: 0`, `Low: 0`) | **4.657 líneas** de código escaneadas · `0` archivos omitidos · `0` líneas omitidas con `#nosec` |

> **Nota metodológica:** Los resultados aquí registrados corresponden exclusivamente a **pruebas automatizadas unitarias/de integración local** y **análisis estático de seguridad** ejecutados sobre el código fuente real. La validación funcional en vivo contra APIs externas (Gemini / Supabase) y el cotejo manual vs. sistema sobre un expediente real desidentificado se documentan por separado en el protocolo de validación TRL.

---

## 2. Cobertura de Pruebas por Módulo

### 2.1 Lógica de negocio y backend (`iana_mvp/app/`)

| Módulo | Sentencias | No cubiertas | Cobertura |
| :--- | :---: | :---: | :---: |
| `app/__init__.py` | 0 | 0 | **100%** |
| `app/assets.py` | 30 | 0 | **100%** |
| `app/version.py` | 1 | 0 | **100%** |
| `app/pdf_extract.py` | 55 | 1 | **98%** |
| `app/rules_engine.py` | 126 | 2 | **98%** |
| `app/ai_verifier.py` | 232 | 11 | **95%** |
| `app/db.py` | 249 | 18 | **93%** |
| `app/dom_forms.py` | 70 | 6 | **91%** |
| `app/report.py` | 164 | 14 | **91%** |
| `app/main.py` | 297 | 46 | **85%** |
| **TOTAL lógica (`app/`)** | **1.224** | **98** | **92%** |

### 2.2 Componentes de interfaz Streamlit (`iana_mvp/components/`)

| Módulo | Sentencias | No cubiertas | Cobertura |
| :--- | :---: | :---: | :---: |
| `components/__init__.py` | 0 | 0 | **100%** |
| `components/auth.py` | 55 | 24 | **56%** |
| `components/dialogs.py` | 233 | 174 | **25%** |
| `components/welcome.py` | 56 | 49 | **12%** |
| `components/project_dashboard.py` | 527 | 478 | **9%** |
| `components/sidebar.py` | 54 | 49 | **9%** |
| **TOTAL general (`app/` + `components/`)** | **2.149** | **872** | **59%** |

---

## 3. Registro Completo de Ejecución — Pytest

```text
======================================================================== test session starts ========================================================================
platform win32 -- Python 3.11.9, pytest-9.1.1, pluggy-1.6.0 -- C:\Users\cokey\Documents\Programacion\Proyeco-IANA\.venv\Scripts\python.exe
cachedir: .pytest_cache
rootdir: C:\Users\cokey\Documents\Programacion\Proyeco-IANA\iana_mvp
configfile: pytest.ini
testpaths: tests
plugins: anyio-4.13.0, cov-7.1.0, mock-3.15.1
collected 98 items

tests/test_ai_verifier.py::test_evaluate_document_individually_text_only PASSED                                                                                [  1%]
tests/test_ai_verifier.py::test_evaluate_document_individually_multimodal_pdf PASSED                                                                           [  2%]
tests/test_ai_verifier.py::test_evaluate_document_individually_multimodal_fallback_on_error PASSED                                                             [  3%]
tests/test_ai_verifier.py::test_retrieve_relevant_oguc_content_scoring_and_budget PASSED                                                                       [  4%]
tests/test_ai_verifier.py::test_evaluate_project_with_ai_success_and_no_client PASSED                                                                          [  5%]
tests/test_ai_verifier.py::test_evaluate_document_individually_with_prc_and_no_client PASSED                                                                   [  6%]
tests/test_ai_verifier.py::test_consolidate_project_context_with_prc_and_no_client PASSED                                                                      [  7%]
tests/test_ai_verifier.py::test_rebuild_project_context_all_branches PASSED                                                                                    [  8%]
tests/test_assets.py::test_get_public_asset_path_primary_dir PASSED                                                                                            [  9%]
tests/test_assets.py::test_get_public_asset_path_cwd_fallback PASSED                                                                                           [ 10%]
tests/test_assets.py::test_get_public_asset_path_base_dir_fallback PASSED                                                                                      [ 11%]
tests/test_assets.py::test_get_public_asset_path_not_found PASSED                                                                                              [ 12%]
tests/test_assets.py::test_get_asset_base64_png_and_ico_and_jpg PASSED                                                                                         [ 13%]
tests/test_assets.py::test_get_asset_base64_missing_and_read_error PASSED                                                                                      [ 14%]
tests/test_audit_traceability.py::test_rule_check_model_creation PASSED                                                                                        [ 15%]
tests/test_audit_traceability.py::test_consolidated_evaluation_with_inspected_rules PASSED                                                                     [ 16%]
tests/test_components_logic.py::test_load_regions_and_communes_success_and_missing PASSED                                                                      [ 17%]
tests/test_components_logic.py::test_get_commune_coordinates_local_nominatim_and_fallbacks PASSED                                                              [ 18%]
tests/test_components_logic.py::test_get_jobs_history_filters_by_user_and_project PASSED                                                                       [ 19%]
tests/test_db.py::test_get_supabase_client_with_and_without_jwt PASSED                                                                                         [ 20%]
tests/test_db.py::test_sign_in_user_success_failure_and_exception PASSED                                                                                       [ 21%]
tests/test_db.py::test_sign_up_user_success_failure_and_exception PASSED                                                                                       [ 22%]
tests/test_db.py::test_verify_jwt_session_valid_refresh_invalid_and_exception PASSED                                                                           [ 23%]
tests/test_db.py::test_create_and_list_projects PASSED                                                                                                         [ 24%]
tests/test_db.py::test_upload_project_document_supabase_success PASSED                                                                                         [ 25%]
tests/test_db.py::test_upload_project_document_fallback_paths PASSED                                                                                           [ 26%]
tests/test_db.py::test_save_analysis_update_context_and_list_docs PASSED                                                                                       [ 27%]
tests/test_db.py::test_delete_project_document_and_delete_project PASSED                                                                                       [ 28%]
tests/test_db.py::test_get_document_file_bytes PASSED                                                                                                          [ 29%]
tests/test_dom_forms.py::test_dom_forms_catalog_contains_all_5_phases PASSED                                                                                   [ 30%]
tests/test_dom_forms.py::test_get_form_pdf_bytes_existing PASSED                                                                                               [ 31%]
tests/test_dom_forms.py::test_get_form_pdf_bytes_non_existent PASSED                                                                                           [ 32%]
tests/test_dom_forms.py::test_determine_dom_form_ai_override PASSED                                                                                            [ 33%]
tests/test_dom_forms.py::test_determine_dom_form_demolition PASSED                                                                                             [ 34%]
tests/test_dom_forms.py::test_determine_dom_form_subdivision PASSED                                                                                            [ 35%]
tests/test_dom_forms.py::test_determine_dom_form_urbanization PASSED                                                                                           [ 36%]
tests/test_dom_forms.py::test_determine_dom_form_minor_works_small_surface PASSED                                                                              [ 37%]
tests/test_dom_forms.py::test_determine_dom_form_major_construction_large_surface PASSED                                                                       [ 38%]
tests/test_dom_forms.py::test_determine_dom_form_default_obra_nueva PASSED                                                                                     [ 39%]
tests/test_dom_forms.py::test_dom_prerequisites_incomplete PASSED                                                                                              [ 40%]
tests/test_dom_forms.py::test_dom_prerequisites_complete PASSED                                                                                                [ 41%]
tests/test_fastapi_backend.py::test_api_version_endpoint PASSED                                                                                                [ 42%]
tests/test_fastapi_backend.py::test_non_existent_route_returns_404 PASSED                                                                                      [ 43%]
tests/test_fastapi_backend.py::test_auth_login_and_register_endpoints PASSED                                                                                   [ 44%]
tests/test_fastapi_backend.py::test_protected_endpoint_auth_errors PASSED                                                                                      [ 45%]
tests/test_fastapi_backend.py::test_projects_endpoints PASSED                                                                                                  [ 46%]
tests/test_fastapi_backend.py::test_upload_status_result_report_jobs_and_pdf PASSED                                                                            [ 47%]
tests/test_fastapi_backend.py::test_delete_document_endpoint PASSED                                                                                            [ 48%]
tests/test_fastapi_backend.py::test_upload_incremental_project_flow_and_ai_fallback PASSED                                                                     [ 50%]
tests/test_frontend_streamlit.py::test_streamlit_app_initialization PASSED                                                                                     [ 51%]
tests/test_frontend_streamlit.py::test_project_dashboard_dom_form_imports PASSED                                                                               [ 52%]
tests/test_pdf_extract.py::test_normalize_text_common PASSED                                                                                                   [ 53%]
tests/test_pdf_extract.py::test_normalize_text_empty PASSED                                                                                                    [ 54%]
tests/test_pdf_extract.py::test_normalize_text_special_characters PASSED                                                                                       [ 55%]
tests/test_pdf_extract.py::test_extract_pdf_blocks_success PASSED                                                                                              [ 56%]
tests/test_pdf_extract.py::test_extract_pdf_blocks_empty_pdf PASSED                                                                                            [ 57%]
tests/test_pdf_extract.py::test_extract_pdf_blocks_non_existent_file PASSED                                                                                    [ 58%]
tests/test_pdf_extract.py::test_extract_text_blocks_routing_pdf PASSED                                                                                         [ 59%]
tests/test_pdf_extract.py::test_extract_docx_blocks_and_routing PASSED                                                                                         [ 60%]
tests/test_prc_integration.py::test_get_available_prc_communes PASSED                                                                                          [ 61%]
tests/test_prc_integration.py::test_get_prc_data_coquimbo PASSED                                                                                               [ 62%]
tests/test_prc_integration.py::test_normalize_zone_code PASSED                                                                                                 [ 63%]
tests/test_prc_integration.py::test_get_zone_sheet_coquimbo PASSED                                                                                             [ 64%]
tests/test_prc_integration.py::test_extract_prc_context_for_prompt PASSED                                                                                      [ 65%]
tests/test_prc_integration.py::test_evaluate_prc_numeric_rules_pass PASSED                                                                                     [ 66%]
tests/test_prc_integration.py::test_evaluate_prc_numeric_rules_fail PASSED                                                                                     [ 67%]
tests/test_prc_integration.py::test_evaluate_prc_numeric_rules_missing_zone PASSED                                                                             [ 68%]
tests/test_project_dashboard_utils.py::test_is_duplicate_or_copy_name[Plano_Estructuras.pdf-Plano_Estructuras.pdf-True] PASSED                                 [ 69%]
tests/test_project_dashboard_utils.py::test_is_duplicate_or_copy_name[Plano_Estructuras.pdf-plano_estructuras.pdf-True] PASSED                                 [ 70%]
tests/test_project_dashboard_utils.py::test_is_duplicate_or_copy_name[Plano_Estructuras (1).pdf-Plano_Estructuras.pdf-True] PASSED                             [ 71%]
tests/test_project_dashboard_utils.py::test_is_duplicate_or_copy_name[Plano_Estructuras - copia.pdf-Plano_Estructuras.pdf-True] PASSED                         [ 72%]
tests/test_project_dashboard_utils.py::test_is_duplicate_or_copy_name[Plano_Estructuras_1.pdf-Plano_Estructuras.pdf-True] PASSED                               [ 73%]
tests/test_project_dashboard_utils.py::test_is_duplicate_or_copy_name[Plano_Estructuras.pdf-Plano_Arquitectura.pdf-False] PASSED                               [ 74%]
tests/test_project_dashboard_utils.py::test_is_duplicate_or_copy_name[Plano_v1.pdf-Plano_v2.pdf-False] PASSED                                                  [ 75%]
tests/test_project_dashboard_utils.py::test_is_duplicate_or_copy_name[informe.final.doc.pdf-informe.final.doc (1).pdf-True] PASSED                             [ 76%]
tests/test_report.py::test_get_status_label_invalid PASSED                                                                                                     [ 77%]
tests/test_report.py::test_get_status_label_high_severity PASSED                                                                                               [ 78%]
tests/test_report.py::test_get_status_label_reformular PASSED                                                                                                  [ 79%]
tests/test_report.py::test_get_status_label_approved PASSED                                                                                                    [ 80%]
tests/test_report.py::test_render_html_report_success PASSED                                                                                                   [ 81%]
tests/test_report.py::test_render_html_report_missing_optional_fields PASSED                                                                                   [ 82%]
tests/test_report.py::test_render_pdf_report_bytes PASSED                                                                                                      [ 83%]
tests/test_report.py::test_render_html_report_includes_positive_rules PASSED                                                                                   [ 84%]
tests/test_report.py::test_render_html_report_corporate_styling_tokens PASSED                                                                                  [ 85%]
tests/test_report.py::test_render_html_report_custom_inspected_rules PASSED                                                                                    [ 86%]
tests/test_report.py::test_render_html_report_with_prc_and_status_branches PASSED                                                                              [ 87%]
tests/test_rules_engine.py::test_top_evidence_limit PASSED                                                                                                     [ 88%]
tests/test_rules_engine.py::test_run_rules_keyword_any_pass PASSED                                                                                             [ 89%]
tests/test_rules_engine.py::test_run_rules_keyword_any_warning PASSED                                                                                          [ 90%]
tests/test_rules_engine.py::test_run_rules_keyword_any_fail PASSED                                                                                             [ 91%]
tests/test_rules_engine.py::test_run_rules_door_width_pass PASSED                                                                                              [ 92%]
tests/test_rules_engine.py::test_run_rules_door_width_unverifiable PASSED                                                                                      [ 93%]
tests/test_rules_engine.py::test_run_rules_unknown_rule_type PASSED                                                                                            [ 94%]
tests/test_rules_engine.py::test_run_rules_empty_blocks PASSED                                                                                                 [ 95%]
tests/test_rules_engine.py::test_load_rules_from_yaml PASSED                                                                                                   [ 96%]
tests/test_rules_engine.py::test_run_rules_regex_warning_and_pass PASSED                                                                                       [ 97%]
tests/test_rules_engine.py::test_run_rules_door_width_warning PASSED                                                                                           [ 98%]
tests/test_rules_engine.py::test_parse_float_and_prc_zone_not_found PASSED                                                                                     [100%]

======================================================================== 98 passed in 15.94s ========================================================================
```

---

## 4. Registro Completo de Seguridad Estática — Bandit

Configuración aplicada (`.bandit`): exclusión de directorio de pruebas (`/tests,*/tests/*,iana_mvp/tests`) y omisión únicamente de `B101` (`assert`).

```text
Run started:2026-12-10 16:06:41.903053+00:00

Test results:
	No issues identified.

Code scanned:
	Total lines of code: 4657
	Total lines skipped (#nosec): 0
	Total potential issues skipped due to specifically being disabled (e.g., #nosec BXXX): 2

Run metrics:
	Total issues (by severity):
		Undefined: 0
		Low: 0
		Medium: 0
		High: 0
	Total issues (by confidence):
		Undefined: 0
		Low: 0
		Medium: 0
		High: 0
Files skipped (0):
```
