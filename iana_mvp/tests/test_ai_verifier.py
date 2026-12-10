"""
Pruebas Unitarias para el Módulo Verificador por IA (ai_verifier.py).
Cubre el procesamiento multimodal de imágenes de planos y el fallback de seguridad.
"""

import pytest
from unittest.mock import MagicMock, patch
from app.ai_verifier import evaluate_document_individually, DocumentSpecificAnalysis


def test_evaluate_document_individually_text_only(mocker):
    """
    CASO COMÚN: Evaluación de documento solo de texto (ej. ETT / Especificaciones Técnicas).
    Verifica que llame a la API con la lista de mensajes sin lanzar excepciones.
    """
    mock_response = DocumentSpecificAnalysis(
        document_summary="Resumen de especificaciones técnicas",
        is_valid_architectural_doc=True,
        infractions=[],
        extracted_metadata=[]
    )
    
    mock_create = mocker.patch("app.ai_verifier.client.chat.completions.create", return_value=mock_response)
    
    res = evaluate_document_individually(
        doc_text="Texto de prueba ETT",
        doc_type="ett",
        oguc_text="Texto OGUC"
    )
    
    assert res.document_summary == "Resumen de especificaciones técnicas"
    assert mock_create.called


def test_evaluate_document_individually_multimodal_pdf(sample_pdf, mocker):
    """
    CASO COMÚN: Evaluación multimodal de un plano PDF (doc_type="sections" o "site_plan").
    Verifica que convierta las páginas del PDF en objetos de imagen InstructorImage y las envíe.
    """
    mock_response = DocumentSpecificAnalysis(
        document_summary="Análisis de plano de arquitectura",
        is_valid_architectural_doc=True,
        infractions=[],
        extracted_metadata=[]
    )
    
    mock_create = mocker.patch("app.ai_verifier.client.chat.completions.create", return_value=mock_response)
    
    res = evaluate_document_individually(
        doc_text="Plano de arquitectura",
        doc_type="sections",
        oguc_text="Texto OGUC",
        pdf_path=sample_pdf
    )
    
    assert res.document_summary == "Análisis de plano de arquitectura"
    assert mock_create.called
    
    # Comprobar que los mensajes enviados al cliente contengan elementos de tipo InstructorImage
    call_args = mock_create.call_args[1]
    messages = call_args["messages"]
    content_list = messages[0]["content"]
    assert len(content_list) > 1  # prompt_text + al menos 1 página de imagen InstructorImage


def test_evaluate_document_individually_multimodal_fallback_on_error(sample_pdf, mocker):
    """
    EDGE CASE / ERROR: Si la llamada multimodal falla por cualquier motivo (ej. incompatibilidad de payload de imagen),
    el sistema debe capturar el error y reintentar de forma transparente solo con el prompt de texto sin romper la ejecución.
    """
    mock_response = DocumentSpecificAnalysis(
        document_summary="Resumen obtenido tras reintento sólo de texto",
        is_valid_architectural_doc=True,
        infractions=[],
        extracted_metadata=[]
    )
    
    # Simular que el primer intento (con imágenes) falla, y el segundo (sólo texto) tiene éxito
    mock_create = mocker.patch(
        "app.ai_verifier.client.chat.completions.create",
        side_effect=[ValueError("Unsupported content item type"), mock_response]
    )
    
    res = evaluate_document_individually(
        doc_text="Plano con error de imagen",
        doc_type="sections",
        oguc_text="Texto OGUC",
        pdf_path=sample_pdf
    )
    
    assert res.document_summary == "Resumen obtenido tras reintento sólo de texto"
    assert mock_create.call_count == 2


def test_retrieve_relevant_oguc_content_scoring_and_budget():
    from app.ai_verifier import retrieve_relevant_oguc_content

    oguc_sample = (
        "Artículo 4.1.7. Accesibilidad universal para puertas y rampas de acceso.\n"
        "Artículo 4.1.4. Ventilación natural en baños y recintos habitables.\n"
        "Artículo 2.6.3. Distanciamientos y rasantes en predios urbanos.\n"
        "Artículo 5.1.6. Permisos de edificación municipal.\n"
        "Artículo 2.4.2. Estacionamientos en proyectos residenciales.\n"
        "Artículo 4.3.1. Protección contra el fuego en muros perimetrales.\n"
        "Artículo 6.1.1. Viviendas económicas y subsidios.\n"
    )
    selected = retrieve_relevant_oguc_content("puertas rampas accesibilidad", oguc_sample, max_tokens_budget=500)
    assert "Artículo 4.1.7" in selected

    # Budget muy pequeño fuerza truncamiento
    tight = retrieve_relevant_oguc_content("puertas rampas", oguc_sample, max_tokens_budget=15)
    assert len(tight) <= 80


def test_evaluate_project_with_ai_success_and_no_client(mocker, monkeypatch):
    from app import ai_verifier

    mock_eval = ai_verifier.ProjectEvaluation(
        project_name="Casa Norte",
        success_probability=92.0,
        infractions=[],
        summary_notes="Cumple normativa.",
    )
    mock_create = mocker.patch("app.ai_verifier.client.chat.completions.create", return_value=mock_eval)

    res = ai_verifier.evaluate_project_with_ai("Puerta 90cm", "Artículo 4.1.7. Puertas.", observaciones="Casa 1 piso")
    assert res.project_name == "Casa Norte"
    assert "Casa 1 piso" in mock_create.call_args[1]["messages"][0]["content"]

    monkeypatch.setattr(ai_verifier, "client", None)
    with pytest.raises(ValueError):
        ai_verifier.evaluate_project_with_ai("Puerta", "OGUC")


def test_evaluate_document_individually_with_prc_and_no_client(mocker, monkeypatch):
    from app import ai_verifier

    mock_response = ai_verifier.DocumentSpecificAnalysis(
        document_summary="CIP Coquimbo",
        is_valid_architectural_doc=True,
        infractions=[],
        extracted_metadata=[],
    )
    mock_create = mocker.patch("app.ai_verifier.client.chat.completions.create", return_value=mock_response)

    res = ai_verifier.evaluate_document_individually(
        doc_text="Zona ZU-1 Coquimbo",
        doc_type="cip",
        oguc_text="OGUC",
        observaciones="Predio esquina",
        region="Coquimbo",
        commune="Coquimbo",
        zone_code="ZU-1",
    )
    assert res.document_summary == "CIP Coquimbo"
    prompt_sent = mock_create.call_args[1]["messages"][0]["content"][0]
    assert "Predio esquina" in prompt_sent
    assert "PLAN REGULADOR COMUNAL" in prompt_sent

    monkeypatch.setattr(ai_verifier, "client", None)
    with pytest.raises(ValueError):
        ai_verifier.evaluate_document_individually("doc", "cip", "oguc")


def test_consolidate_project_context_with_prc_and_no_client(mocker, monkeypatch):
    from app import ai_verifier

    new_doc = ai_verifier.DocumentSpecificAnalysis(
        document_summary="Plano arquitectura",
        is_valid_architectural_doc=True,
        infractions=[],
        extracted_metadata=[
            ai_verifier.MetadataItem(key="zona_prc", value="ZU-1"),
            ai_verifier.MetadataItem(key="superficie_terreno", value="500"),
            ai_verifier.MetadataItem(key="superficie_construida", value="200"),
            ai_verifier.MetadataItem(key="altura_maxima", value="7.0"),
        ],
    )
    mock_consolidated = ai_verifier.ConsolidatedProjectEvaluation(
        consolidated_context="Contexto actualizado",
        is_valid_project_documentation=True,
        success_probability=95.0,
        consolidated_infractions=[],
        inspected_rules=[],
        extracted_metadata=[],
        recommended_dom_form_id="form_2",
    )
    mocker.patch("app.ai_verifier.client.chat.completions.create", return_value=mock_consolidated)

    res = ai_verifier.consolidate_project_context(
        project_metadata={
            "name": "Casa Coquimbo",
            "project_type": "private_housing",
            "region": "Coquimbo",
            "commune": "Coquimbo",
            "extracted_metadata": {"observations": "Nota proyectista"},
        },
        existing_context="Inicio",
        existing_infractions=[],
        new_doc_analysis=new_doc,
        oguc_text="OGUC",
    )
    assert res.success_probability == 95.0
    assert any(r.detection_method == "Motor Determinista PRC" for r in res.inspected_rules)

    monkeypatch.setattr(ai_verifier, "client", None)
    with pytest.raises(ValueError):
        ai_verifier.consolidate_project_context({}, "", [], new_doc, "")


def test_rebuild_project_context_all_branches(mocker):
    from types import SimpleNamespace
    from app import ai_verifier

    mock_db = MagicMock()
    mocker.patch("app.db.get_supabase_client", return_value=mock_db)
    mock_update = mocker.patch("app.db.update_project_context_db", return_value={"success": True})

    # 1. Proyecto inexistente
    mock_db.table.return_value.select.return_value.eq.return_value.order.return_value.execute.return_value = SimpleNamespace(data=[])
    mock_db.table.return_value.select.return_value.eq.return_value.execute.return_value = SimpleNamespace(data=[])
    res_missing = ai_verifier.rebuild_project_context("p_none", "tok", "oguc")
    assert res_missing["success"] is False

    # 2. Proyecto sin documentos -> reset
    mock_db.table.return_value.select.return_value.eq.return_value.execute.return_value = SimpleNamespace(
        data=[{"id": "p1", "name": "Proyecto 1"}]
    )
    res_reset = ai_verifier.rebuild_project_context("p1", "tok", "oguc")
    assert res_reset["success"] is True
    assert mock_update.called

    # 3. Proyecto con documentos y análisis -> consolida y actualiza
    mock_db.table.return_value.select.return_value.eq.return_value.order.return_value.execute.return_value = SimpleNamespace(
        data=[
            {"id": "d_empty", "document_analyses": []},
            {
                "id": "d1",
                "document_analyses": [
                    {
                        "extracted_text_summary": "Resumen doc 1",
                        "infractions": [],
                        "metadata": {"rol_terreno": "10-2", "observations": "Obs 1", "is_valid": True},
                    }
                ],
            },
        ]
    )
    mock_cons = ai_verifier.ConsolidatedProjectEvaluation(
        consolidated_context="Reconstruido",
        is_valid_project_documentation=True,
        success_probability=88.0,
        consolidated_infractions=[],
        inspected_rules=[],
        extracted_metadata=[ai_verifier.MetadataItem(key="rol_terreno", value="10-2")],
    )
    mocker.patch("app.ai_verifier.consolidate_project_context", return_value=mock_cons)
    res_ok = ai_verifier.rebuild_project_context("p1", "tok", "oguc")
    assert res_ok["success"] is True

    # 4. Excepción en DB
    mock_db.table.return_value.select.side_effect = RuntimeError("DB failure")
    res_err = ai_verifier.rebuild_project_context("p1", "tok", "oguc")
    assert res_err["success"] is False


def test_model_switch_and_fallback_on_high_demand(mocker, monkeypatch):
    from app import ai_verifier

    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    monkeypatch.setenv("GEMINI_FALLBACK_MODELS", "gemini-3.8-flash, gemini-2.5-flash-lite, gemini-3.5-flash-lite")

    assert ai_verifier.get_model_chain() == [
        "gemini-3.5-flash-lite",
        "gemini-3.8-flash",
        "gemini-2.5-flash-lite",
    ]

    mock_eval = ai_verifier.ProjectEvaluation(
        project_name="Proyecto Fallback",
        success_probability=90.0,
        infractions=[],
        summary_notes="Evaluado con modelo secundario.",
    )
    mock_create = mocker.patch(
        "app.ai_verifier.client.chat.completions.create",
        side_effect=[RuntimeError("503 UNAVAILABLE: high demand"), mock_eval],
    )

    res = ai_verifier.evaluate_project_with_ai("Puerta 0.90m", "Artículo 4.1.7.")
    assert res.project_name == "Proyecto Fallback"
    assert mock_create.call_count == 2
    assert mock_create.call_args_list[0].kwargs["model"] == "gemini-3.5-flash-lite"
    assert mock_create.call_args_list[1].kwargs["model"] == "gemini-3.8-flash"


def test_evaluate_and_consolidate_document_single_call_rural_neutral(mocker):
    from app import ai_verifier

    mock_unified = ai_verifier.UnifiedDocumentConsolidation(
        document_analysis=ai_verifier.DocumentSpecificAnalysis(
            document_summary="CIP en Zona Rural de Puerto Varas.",
            is_valid_architectural_doc=True,
            infractions=[],
            extracted_metadata=[ai_verifier.MetadataItem(key="zona_prc", value="Zona Rural")],
        ),
        consolidated_evaluation=ai_verifier.ConsolidatedProjectEvaluation(
            consolidated_context="Factores que suman (+): altura 4.68 m conforme. Factores que restan (-): sin observaciones.",
            is_valid_project_documentation=True,
            consolidated_infractions=[],
            success_probability=100.0,
            extracted_metadata=[ai_verifier.MetadataItem(key="zona_prc", value="Zona Rural")],
            inspected_rules=[],
            recommended_dom_form_id="form_2",
        ),
    )
    mock_create = mocker.patch("app.ai_verifier.client.chat.completions.create", return_value=mock_unified)

    res = ai_verifier.evaluate_and_consolidate_document(
        doc_text="CIP Lote 38 Zona Rural Puerto Varas",
        doc_type="cip",
        oguc_text="Artículo 4.1.7. Accesibilidad.",
        project_metadata={
            "name": "Casa Alerce Calbuco",
            "project_type": "private_housing",
            "region": "Los Lagos",
            "commune": "Puerto Varas",
        },
        existing_context="Proyecto inicializado.",
        existing_infractions=[],
    )

    assert mock_create.call_count == 1
    assert mock_create.call_args.kwargs["max_retries"] == 1
    assert res.consolidated_evaluation.success_probability == 100.0
    assert any(
        r.status == "NO APLICA" and r.detection_method == "Motor Determinista PRC"
        for r in res.consolidated_evaluation.inspected_rules
    )

