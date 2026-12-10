from __future__ import annotations

import os
import re
import json
from google import genai
import instructor
from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional, Literal
from dotenv import load_dotenv

load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")

DEFAULT_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"
DEFAULT_FALLBACK_MODELS = os.getenv(
    "GEMINI_FALLBACK_MODELS",
    "gemini-3.8-flash,gemini-2.5-flash-lite"
)

_MODEL_FALLBACK_ERROR_MARKERS = (
    "503",
    "429",
    "404",
    "unavailable",
    "resource_exhausted",
    "overloaded",
    "high demand",
    "alta demanda",
    "rate limit",
    "quota",
    "not_found",
    "not found",
)


def get_model_chain() -> List[str]:
    """Retorna la lista ordenada y deduplicada de modelos (principal + fallbacks)."""
    primary = os.getenv("GEMINI_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL
    raw_fallbacks = os.getenv("GEMINI_FALLBACK_MODELS", DEFAULT_FALLBACK_MODELS)
    candidates = [primary] + [m.strip() for m in raw_fallbacks.split(",") if m.strip()]
    ordered: List[str] = []
    for model_name in candidates:
        if model_name not in ordered:
            ordered.append(model_name)
    return ordered


def _is_model_fallback_error(exc: Exception) -> bool:
    """Determina si el error amerita cambiar automáticamente al siguiente modelo."""
    msg = str(exc).lower()
    return any(marker in msg for marker in _MODEL_FALLBACK_ERROR_MARKERS)


def _create_structured_completion(response_model: Any, messages: List[Dict[str, Any]]) -> Any:
    """Ejecuta la llamada a Gemini con switch automático ante alta demanda, cuota o indisponibilidad."""
    models = get_model_chain()
    last_exc: Optional[Exception] = None
    for idx, model_name in enumerate(models):
        try:
            return client.chat.completions.create(
                model=model_name,
                response_model=response_model,
                messages=messages,
                max_retries=1,
            )
        except Exception as exc:
            last_exc = exc
            has_next = idx < len(models) - 1
            if has_next and _is_model_fallback_error(exc):
                next_model = models[idx + 1]
                print(
                    f"Advertencia: Modelo '{model_name}' no disponible o con alta demanda ({exc}). "
                    f"Cambiando automáticamente a '{next_model}'..."
                )
                continue
            raise
    if last_exc:
        raise last_exc
    raise RuntimeError("No hay modelos Gemini configurados.")


def _get_oguc_token_budget(default_budget: int = 18000) -> int:
    """Presupuesto de tokens para inyección OGUC (optimizado para cuotas TPM de Gemini)."""
    raw = os.getenv("GEMINI_OGUC_TOKEN_BUDGET", str(default_budget)).strip()
    try:
        val = int(raw)
        return max(4000, min(val, 60000))
    except ValueError:
        return default_budget


def _is_rural_project_context(
    zone_code: Optional[str] = None,
    text: str = "",
    metadata: Optional[Dict[str, Any]] = None,
) -> bool:
    """Detecta si el predio corresponde a Área Rural / fuera del Límite Urbano."""
    from app.rules_engine import _is_rural_zone

    if zone_code and _is_rural_zone(zone_code):
        return True
    if metadata:
        for key in ("zona_prc", "zona", "zona_regulador", "emplazamiento", "area"):
            if _is_rural_zone(str(metadata.get(key) or "")):
                return True
    low = (text or "").lower()
    return any(
        marker in low
        for marker in (
            "zona rural",
            "área rural",
            "area rural",
            "fuera del límite urbano",
            "fuera del limite urbano",
            "fuera de límite urbano",
            "fuera de limite urbano",
        )
    )

try:
    genai_client = genai.Client(api_key=api_key) if api_key else genai.Client()
    client = instructor.from_genai(genai_client, mode=instructor.Mode.GENAI_STRUCTURED_OUTPUTS)
except Exception as e:
    client = None
    print(f"Error inicializando el cliente Gemini: {e}")

class MetadataItem(BaseModel):
    key: str = Field(description="Nombre del parámetro (ej: 'rol_terreno', 'superficie', 'altura_maxima', 'manzana', 'lote', 'comuna', 'region', 'destino_edificacion')")
    value: str = Field(description="Valor del parámetro (ej: '123-45', '450m2', '12 metros', 'Santiago', etc.)")

class Infraction(BaseModel):
    rule_id: str = Field(
        description="Identificador o número de artículo de la OGUC que se infringe o incumple (ej. 'Artículo 4.1.7')"
    )
    description: str = Field(
        description="Descripción detallada de la infracción o incumplimiento normativo detectado"
    )
    severity: str = Field(
        description="Severidad de la infracción: 'ALTA' (falla grave/normativa bloqueante), 'MEDIA' (falla moderada), o 'BAJA' (observación menor)"
    )
    evidence: str = Field(
        description="Texto, dimensión o cota exacta extraída del documento que demuestra el incumplimiento (ej. 'Puerta con ancho de 0.75m')"
    )
    justification: str = Field(
        description="Explicación de lo que exige la OGUC de Chile para este caso y por qué está en falta"
    )


class ProjectEvaluation(BaseModel):
    """Modelo para retrocompatibilidad"""
    project_name: str = Field(
        description="Nombre del proyecto, archivo o plano analizado"
    )
    success_probability: float = Field(
        description="Probabilidad de éxito o viabilidad normativa del proyecto expresada de 0.0 a 100.0"
    )
    infractions: List[Infraction] = Field(
        description="Lista de infracciones o incumplimientos normativos encontrados. Si no hay ninguna, debe ser []"
    )
    summary_notes: str = Field(
        description="Resumen de la evaluación, observaciones generales y recomendaciones clave de viabilidad"
    )
    recommended_dom_form_id: Optional[str] = Field(
        default="form_2",
        description="Identificador del formulario de ingreso a la DOM (Dirección de Obras Municipales) recomendado: 'form_1' (Obras Menores), 'form_2' (Obras de Edificación / Obra Nueva), 'form_3' (Obras de Urbanización / Loteos), 'form_4' (Subdivisiones y Fusión Predial), o 'form_5' (Otras Obras / Demoliciones)."
    )


class UnifiedDocumentConsolidation(BaseModel):
    """Resultado unificado en una sola llamada a Gemini: análisis del archivo nuevo + consolidación del proyecto."""
    document_analysis: DocumentSpecificAnalysis = Field(
        description="Análisis técnico específico del documento recién subido."
    )
    consolidated_evaluation: ConsolidatedProjectEvaluation = Field(
        description="Evaluación consolidada actualizada de todo el expediente del proyecto."
    )

class RuleCheck(BaseModel):
    rule_id: str = Field(description="Artículo de la OGUC o PRC evaluado, ej: 'Art. 4.1.7 OGUC' o 'PRC Coquimbo Art. 12'")
    category: str = Field(description="Categoría técnica: 'Accesibilidad y Puertas', 'Habitabilidad y Ventilación', 'Rasantes y Distanciamientos', 'Zonificación y Alturas', 'Seguridad contra Incendio', 'Estructura y Materiales'")
    element_inspected: str = Field(description="Elemento físico inspeccionado, ej: 'Puerta principal de acceso', 'Distanciamiento lateral norte', 'Ventana dormitorio principal', 'Altura máxima'")
    evidence_found: str = Field(description="Cota, medida o texto exacto encontrado en el plano o ETT, ej: 'Cota de 0.90 m en Lámina A-01', '12 metros proyectados'")
    document_source: str = Field(default="Documento del proyecto", description="Nombre o tipo de documento de origen, ej: 'Plano de arquitectura', 'ETT', 'CIP'")
    status: Literal["CUMPLE", "NO CUMPLE", "ALERTA", "NO VERIFICABLE", "NO APLICA"] = Field(description="Estado de cumplimiento normativo")
    detection_method: Literal["Ciencia de Datos (Regex / NLP)", "Modelo de IA (Gemini Multimodal)", "Motor Determinista PRC"] = Field(
        default="Modelo de IA (Gemini Multimodal)",
        description="Método por el cual el sistema identificó y auditó la norma"
    )
    technical_rationale: str = Field(description="Fundamento técnico detallado de por qué cumple o no cumple")


class DocumentSpecificAnalysis(BaseModel):
    """Análisis individual de un documento específico"""
    document_summary: str = Field(
        description="Resumen corto de los aspectos técnicos y constructivos clave expuestos en este documento (máximo 300 palabras)."
    )
    is_valid_architectural_doc: bool = Field(
        description="Indica si el documento subido guarda relación directa con un proyecto de construcción, edificación, arquitectura, especificaciones técnicas de obra, planos, o información catastral (CIP). Si el documento trata de informática, programación, cocina, literatura, leyes no constructivas, o cualquier otro tema no relacionado, debe ser False."
    )
    infractions: List[Infraction] = Field(
        description="Lista de infracciones o incumplimientos de la OGUC encontrados *únicamente* en este archivo. Si no hay, debe ser []"
    )
    extracted_metadata: List[MetadataItem] = Field(
        default_factory=list,
        description="Lista de parámetros catastrales y normativos clave extraídos."
    )
    inspected_rules: List[RuleCheck] = Field(
        default_factory=list,
        description="Registro detallado de elementos constructivos y normas inspeccionadas en este documento (tanto conformes 'CUMPLE' como infracciones 'NO CUMPLE' o 'ALERTA')."
    )

class ConsolidatedProjectEvaluation(BaseModel):
    """Evaluación consolidada acumulativa del proyecto"""
    consolidated_context: str = Field(
        description="Resumen acumulado actualizado del proyecto. Incorpora de forma fluida lo que ya sabíamos con lo aportado por el nuevo documento."
    )
    is_valid_project_documentation: bool = Field(
        description="Indica si toda la documentación acumulada hasta el momento pertenece a un proyecto de edificación real y coherente. Si algún documento no tiene relación (es de informática, etc.), o es incompatible con el tipo de proyecto declarado, debe ser False."
    )
    consolidated_infractions: List[Infraction] = Field(
        description="Lista completa y limpia de alertas e infracciones normativas vigentes para todo el proyecto. Si una alerta previa fue resuelta por la evidencia aportada por el nuevo documento, no la incluyas aquí (resuelves la alerta)."
    )
    success_probability: float = Field(
        description="Probabilidad global de viabilidad normativa del proyecto (0.0 a 100.0) basada en todos los documentos cargados hasta el momento."
    )
    extracted_metadata: List[MetadataItem] = Field(
        default_factory=list,
        description="Lista consolidada que unifica todos los parámetros catastrales y normativos acumulados del proyecto."
    )
    inspected_rules: List[RuleCheck] = Field(
        default_factory=list,
        description="Registro maestro y consolidado de trazabilidad de todas las reglas y elementos inspeccionados (CUMPLE, NO CUMPLE, ALERTA) para el proyecto."
    )
    recommended_dom_form_id: Optional[str] = Field(
        default="form_2",
        description="Identificador del formulario de ingreso a la DOM (Dirección de Obras Municipales) recomendado: 'form_1' (Obras Menores), 'form_2' (Obras de Edificación / Obra Nueva), 'form_3' (Obras de Urbanización / Loteos), 'form_4' (Subdivisiones y Fusión Predial), o 'form_5' (Otras Obras / Demoliciones)."
    )


class UnifiedDocumentConsolidation(BaseModel):
    """Resultado unificado en una sola llamada a Gemini: análisis del archivo nuevo + consolidación del proyecto."""
    document_analysis: DocumentSpecificAnalysis = Field(
        description="Análisis técnico específico del documento recién subido."
    )
    consolidated_evaluation: ConsolidatedProjectEvaluation = Field(
        description="Evaluación consolidada actualizada de todo el expediente del proyecto."
    )

def retrieve_relevant_oguc_content(plan_text: str, oguc_text: str, max_tokens_budget: int = 40000) -> str:
    """
    Divide la OGUC en artículos individuales y selecciona aquellos con la mayor cantidad
    de palabras coincidentes (overlap) con el texto provisto.
    """
    pattern = re.compile(r'(?m)^(\*{0,2}Artículo\s+\d+\.\d+\.\d+(?:\s+[Bb]is)?\.?\*{0,2})')
    matches = list(pattern.finditer(oguc_text))
    
    if not matches:
        print("ADVERTENCIA: No se pudieron extraer los artículos de la OGUC mediante expresiones regulares.")
        return oguc_text[:max_tokens_budget * 4]
        
    articles = []
    for i, match in enumerate(matches):
        art_title = match.group(1).replace("*", "").strip()
        start_idx = match.start()
        end_idx = matches[i+1].start() if i + 1 < len(matches) else len(oguc_text)
        art_content = oguc_text[start_idx:end_idx].strip()
        articles.append((art_title, art_content))
        
    plan_words = set(re.findall(r'[a-zA-ZáéíóúüñÁÉÍÓÚÜÑ]{4,}', plan_text.lower()))
    
    stopwords = {
        "para", "como", "este", "esta", "estos", "estas", "con", "del", "las", "los",
        "una", "uno", "unos", "unas", "por", "que", "debe", "deben", "deberá", "deberán",
        "donde", "cuando", "cuyo", "cada", "sino", "pero", "entre", "sobre", "desde",
        "hasta", "hacia", "sino", "quien", "cual", "cuales", "toda", "todo", "todas", "todos",
        "mismo", "misma", "mismos", "mismas", "otro", "otra", "otros", "otras", "algun", "alguna",
        "algunos", "algunas", "caso", "casos", "parte", "partes", "obra", "obras", "edificio",
        "edificios", "artículo", "artículos", "ordenanza", "general", "urbanismo", "construcciones"
    }
    query_words = plan_words - stopwords
    
    scored_articles = []
    for title, content in articles:
        content_lower = content.lower()
        score = sum(1 for word in query_words if word in content_lower)
        scored_articles.append((score, title, content))
        
    scored_articles.sort(key=lambda x: x[0], reverse=True)
    
    char_budget = max_tokens_budget * 4
    selected_content = []
    current_chars = 0
    selected_titles = []
    
    for score, title, content in scored_articles:
        if score == 0 and len(selected_content) >= 5:
            break
            
        content_len = len(content)
        if current_chars + content_len > char_budget:
            if len(selected_content) < 3:
                selected_content.append(content[:char_budget - current_chars])
                selected_titles.append(title)
            break
        selected_content.append(content)
        selected_titles.append(title)
        current_chars += content_len
        
    print(f"Búsqueda semántica local: Seleccionados {len(selected_content)} artículos de la OGUC. Títulos: {selected_titles}")
    return "\n\n---\n\n".join(selected_content)

def evaluate_project_with_ai(plan_text: str, oguc_text: str, observaciones: str = "") -> ProjectEvaluation:
    if not client:
        raise ValueError("El cliente de Gemini/Instructor no está inicializado.")

    relevant_oguc = retrieve_relevant_oguc_content(plan_text, oguc_text, max_tokens_budget=40000)

    prompt = (
        "Actúa como un revisor municipal de edificación y analista experto en la OGUC de Chile.\n"
        "Tu tarea es analizar el texto y cotas extraídas de los documentos de un proyecto y compararlas con las exigencias de la OGUC para reportar infracciones.\n\n"
    )
    if observaciones:
        prompt += (
            "--- CONTEXTO ADICIONAL / OBSERVACIONES PROPORCIONADAS POR EL PROYECTISTA ---\n"
            f"{observaciones}\n\n"
        )
    prompt += (
        "--- LEY OFICIAL (ARTÍCULOS SELECCIONADOS DE LA OGUC CHILE) ---\n"
        f"{relevant_oguc}\n\n"
        "--- DATOS EXTRAÍDOS DEL PROYECTO ANALIZADO ---\n"
        f"{plan_text}\n\n"
        "Analiza el proyecto en base a la ley y genera la evaluación en el formato estructurado."
    )

    response: ProjectEvaluation = _create_structured_completion(
        response_model=ProjectEvaluation,
        messages=[{"role": "user", "content": prompt}],
    )
    return response


def evaluate_document_individually(
    doc_text: str, 
    doc_type: str, 
    oguc_text: str,
    observaciones: str = "",
    pdf_path: Optional[str] = None,
    region: str = "",
    commune: str = "",
    zone_code: Optional[str] = None
) -> DocumentSpecificAnalysis:
    """
    Realiza un análisis individual de un documento específico de acuerdo a su tipo
    (CIP, ETT, site_plan, etc.). Extrae variables, parámetros y alertas locales de la OGUC
    y del Plan Regulador Comunal (PRC) si la comuna cuenta con ordenanza local.
    Soporta análisis visual de planos adjuntando imágenes de páginas de PDF al prompt de Gemini.
    """
    if not client:
        raise ValueError("El cliente de Gemini/Instructor no está inicializado.")

    relevant_oguc = retrieve_relevant_oguc_content(doc_text, oguc_text, max_tokens_budget=30000)

    prompt_text = (
        "Actúa como un revisor normativo experto en edificación de Chile.\n"
        f"Analiza este documento de tipo: '{doc_type}' contra los artículos relevantes de la OGUC y la Ordenanza Local.\n\n"
    )
    if observaciones:
        prompt_text += (
            "--- CONTEXTO/OBSERVACIONES DEL PROYECTISTA PARA ESTE DOCUMENTO ---\n"
            f"{observaciones}\n\n"
        )
    prompt_text += (
        "--- LEY OFICIAL (OGUC CHILE) ---\n"
        f"{relevant_oguc}\n\n"
    )
    
    if commune:
        try:
            from knowledge.prc.registry import extract_prc_context_for_prompt
            prc_context = extract_prc_context_for_prompt(region=region, commune=commune, zone_code=zone_code)
            if prc_context:
                prompt_text += (
                    "--- ORDENANZA LOCAL (PLAN REGULADOR COMUNAL) ---\n"
                    f"{prc_context}\n\n"
                )
        except Exception as prc_err:
            print(f"Advertencia cargando PRC para {commune}: {prc_err}")
            
    prompt_text += (
        "--- CONTENIDO DE TEXTO EXTRAÍDO DEL ARCHIVO ---\n"
        f"{doc_text}\n\n"
        "Tu tarea consiste en:\n"
        "1. Generar un resumen técnico del contenido del archivo.\n"
        "2. Identificar infracciones tanto a la OGUC como al Plan Regulador Comunal (si aplica) presentes en este archivo.\n"
        "3. Extraer metadatos claves (ej: 'rol_terreno', 'comuna', 'region', 'zona_prc', 'superficie_terreno', "
        "'altura_maxima', 'manzana', 'lote', 'constructibilidad', 'ocupacion_suelo') en formato clave-valor.\n"
        "4. Determinar si el documento tiene relación directa con arquitectura, edificación, construcción, planos, ETT, CIP, etc. Si el documento trata de informática, software, cocina, literatura, u otro tema no constructivo, debes marcar is_valid_architectural_doc = False; de lo contrario, True.\n"
        "5. Registrar en inspected_rules cada una de las verificaciones técnicas realizadas (puertas, ventanas/iluminación, alturas, rasantes, distanciamientos, etc.), señalando si CUMPLE, NO CUMPLE o es ALERTA, la evidencia/cota exacta encontrada en el plano/texto y detection_method='Modelo de IA (Gemini Multimodal)'.\n"
    )

    content_list = [prompt_text]

    if pdf_path and os.path.exists(pdf_path) and doc_type in ["site_plan", "sections", "elevations", "cuts"]:
        try:
            import fitz
            import base64
            from instructor.processing.multimodal import Image as InstructorImage

            doc = fitz.open(pdf_path)
            max_pages = min(len(doc), 3)
            images_added = 0
            for page_num in range(max_pages):
                page = doc.load_page(page_num)
                pix = page.get_pixmap(dpi=120)
                img_data = pix.tobytes("png")
                b64_str = base64.b64encode(img_data).decode("utf-8")
                inst_img = InstructorImage.from_base64(f"data:image/png;base64,{b64_str}")
                content_list.append(inst_img)
                images_added += 1
            doc.close()

            if images_added > 0:
                prompt_text += (
                    "\n--- ENTRADA MULTIMODAL (IMÁGENES DEL PLANO ADJUNTAS) ---\n"
                    "Hemos renderizado y adjuntado las páginas de este plano como imágenes de alta resolución. "
                    "Debes analizarlas visualmente con extremo cuidado. Coteja las elevaciones, dibujos de cortes, "
                    "líneas, alturas de edificación, distanciamientos y rasantes representados gráficamente, "
                    "ya que la extracción de texto plana puede omitir detalles visuales críticos o cotas numéricas del dibujo."
                )
                content_list[0] = prompt_text
        except Exception as img_err:
            print(f"Advertencia al renderizar imágenes del PDF para la IA: {img_err}")

    try:
        response: DocumentSpecificAnalysis = _create_structured_completion(
            response_model=DocumentSpecificAnalysis,
            messages=[{"role": "user", "content": content_list}],
        )
        return response
    except Exception as api_err:
        print(f"Advertencia: Falló el análisis multimodal con imágenes ({api_err}). Reintentando solo con texto...")
        response: DocumentSpecificAnalysis = _create_structured_completion(
            response_model=DocumentSpecificAnalysis,
            messages=[{"role": "user", "content": prompt_text}],
        )
        return response


def consolidate_project_context(
    project_metadata: Dict[str, Any],
    existing_context: str,
    existing_infractions: List[Dict[str, Any]],
    new_doc_analysis: DocumentSpecificAnalysis,
    oguc_text: str
) -> ConsolidatedProjectEvaluation:
    """
    Toma la información previa del proyecto, las alertas e infracciones vigentes,
    las combina con la ficha de análisis individual del nuevo documento cargado
    y realiza una llamada a Gemini para actualizar y consolidar el estado de viabilidad general.
    Esto permite resolver alertas normativas previas si el nuevo documento aporta la información necesaria.
    """
    if not client:
        raise ValueError("El cliente de Gemini/Instructor no está inicializado.")

    # Convertir las infracciones previas a string legible para el prompt
    existing_infractions_str = json.dumps(existing_infractions, ensure_ascii=False, indent=2)
    new_doc_infractions_str = json.dumps([inf.model_dump() for inf in new_doc_analysis.infractions], ensure_ascii=False, indent=2)

    prompt = (
        "Actúa como un Director de Obras Municipales (DOM) y supervisor de ciberseguridad/revisión normativo de Chile.\n"
        "Debes consolidar el estado actual de un proyecto de edificación tras la adición de un nuevo documento técnico.\n\n"
        "--- METADATOS DEL PROYECTO ---\n"
        f"Nombre del proyecto: {project_metadata.get('name')}\n"
        f"Tipo de proyecto: {project_metadata.get('project_type')}\n"
        f"Ubicación: Comuna de {project_metadata.get('commune')}, Región {project_metadata.get('region')}\n"
        f"Ficha catastral: Rol {project_metadata.get('terrain_rol')}, Manzana {project_metadata.get('block')}, Lote {project_metadata.get('lot')}\n\n"
    )
    
    meta = project_metadata.get("extracted_metadata", {}) or {}
    observations = meta.get("observations", "")
    if observations:
        prompt += (
            "--- CONTEXTO ADICIONAL / OBSERVACIONES DEL PROYECTISTA ---\n"
            f"{observations}\n\n"
        )
        
    new_doc_meta_dict = {item.key: item.value for item in new_doc_analysis.extracted_metadata}
    
    region = project_metadata.get("region", "")
    commune = project_metadata.get("commune", "")
    zone_code = new_doc_meta_dict.get("zona_prc") or meta.get("zona_prc") or meta.get("zona") or meta.get("zona_regulador")
    
    if commune:
        if _is_rural_project_context(zone_code=zone_code, text=existing_context + "\n" + new_doc_analysis.document_summary, metadata={**meta, **new_doc_meta_dict}):
            prompt += (
                "--- JURISDICCIÓN TERRITORIAL (ÁREA RURAL — ART. 55 LGUC) ---\n"
                f"El predio en {commune} se emplaza en Área Rural (fuera del Límite Urbano). "
                "El Plan Regulador Comunal (PRC) urbano NO aplica y tiene impacto neutro (0.0%: ni suma ni resta puntaje). "
                "Evalúa la viabilidad exclusivamente según el Art. 55 de la LGUC, la OGUC y las exigencias específicas del CIP.\n\n"
            )
        else:
            try:
                from knowledge.prc.registry import extract_prc_context_for_prompt
                prc_context = extract_prc_context_for_prompt(region=region, commune=commune, zone_code=zone_code)
                if prc_context:
                    prompt += (
                        "--- ORDENANZA LOCAL (PLAN REGULADOR COMUNAL) ---\n"
                        f"{prc_context}\n\n"
                    )
            except Exception as prc_err:
                print(f"Advertencia consolidando PRC para {commune}: {prc_err}")

    prompt += (
        "--- CONTEXTO ACUMULADO PREVIO ---\n"
        f"{existing_context}\n\n"
        "--- INFRACCIONES/ALERTAS PENDIENTES PREVIAS ---\n"
        f"{existing_infractions_str}\n\n"
        "--- NUEVO DOCUMENTO INCORPORADO ---\n"
        f"Resumen técnico del nuevo archivo: {new_doc_analysis.document_summary}\n"
        f"Infracciones reportadas por el nuevo archivo: {new_doc_infractions_str}\n"
        f"Metadatos extraídos de este archivo: {json.dumps(new_doc_meta_dict, ensure_ascii=False)}\n\n"
        "--- INSTRUCCIONES ---\n"
        "1. **Actualiza el Contexto Acumulado:** Redacta un resumen ejecutivo claro y conciso que integre los nuevos detalles del expediente. Incluye obligatoriamente un desglose muy resumido y objetivo con:\n"
        "   - **Factores que suman (+):** qué elementos o requisitos concretos ya fueron validados/subsanados (con cifra o lámina si existe).\n"
        "   - **Factores que restan (-):** qué incumplimientos, documentos faltantes o exigencias del CIP/OGUC/PRC están reduciendo el porcentaje de aprobación y por qué.\n"
        "2. **Resuelve Infracciones Previas:** Analiza si los nuevos datos o el nuevo plano justifican/sanan alguna alerta anterior. Si es así, elimínala de las infracciones consolidadas.\n"
        "3. **Agrega Nuevas Infracciones:** Si el nuevo documento contiene nuevas fallas normativas que no estaban documentadas (sea a la OGUC o a la Ordenanza Local comunal), agrégalas a la lista. **Regla de jurisdicción rural:** Si el CIP o los documentos indican que el predio está en **Zona Rural / Área Rural** (fuera del Límite Urbano), el Plan Regulador Comunal (PRC) urbano **NO aplica** (rige el Art. 55 de la LGUC y la OGUC): NO penalices la viabilidad ni generes infracción por no pertenecer a una zona urbana del PRC.\n"
        "4. **Combina Metadatos:** Unifica los metadatos anteriores con los del nuevo archivo (incluyendo 'zona_prc' si fue identificada).\n"
        "5. **Estima la Viabilidad y Justifica:** Recalcula el porcentaje de éxito (0.0 a 100.0) de aprobación final municipal. Si is_valid_project_documentation es False, la viabilidad debe ser 0.0. "
        "Cualquier penalización que deje la viabilidad por debajo del 95% debe estar estrictamente justificada por infracciones en la lista. Si penalizas la viabilidad porque el proyecto aún está incompleto (ej. solo se ha subido el CIP pero faltan los planos de arquitectura o elevaciones indispensables), debes añadir obligatoriamente alertas correspondientes a la lista de infracciones (ej: rule_id='Expediente Incompleto', description='Falta cargar el plano de arquitectura para verificar coeficiente de constructibilidad y alturas', severity='MEDIA' o 'BAJA'). Si el expediente está completo y no hay infracciones detectadas, la viabilidad debe ser del 100%.\n"
        "6. **Valida la Documentación del Proyecto:** Si el nuevo documento tiene is_valid_architectural_doc = False o no tiene relación alguna con edificación/construcción de viviendas, debes marcar is_valid_project_documentation = False; de lo contrario, True.\n"
        "7. **También señala puntos buenos en tu análisis, reduciendo la información general del proyecto a una sola linea, dando pie a tener un análisis mayor.\n"
        "8. **Añade un pequeño punteo sobre qué normas importantes o que la DOM suele aprobar o rechazar más está contemplado en el contexto (tanto de la OGUC como del Plan Regulador Comunal).\n"
        "9. **Recomienda el Formulario DOM:** Basado en el tipo de proyecto y las obras identificadas, asigna recommended_dom_form_id a uno de: 'form_1' (Obras Menores), 'form_2' (Obras de Edificación / Obra Nueva), 'form_3' (Obras de Urbanización / Loteos), 'form_4' (Subdivisiones y Fusión Predial), o 'form_5' (Otras Obras / Demoliciones).\n"
        "10. **Trazabilidad de Inspección Consolidada (inspected_rules):** Unifica y actualiza la lista de verificaciones técnicas del proyecto (tanto conformes 'CUMPLE' como 'NO CUMPLE' y 'ALERTAS'), conservando las fuentes de evidencia y marcando detection_method='Modelo de IA (Gemini Multimodal)'.\n"
    )

    response: ConsolidatedProjectEvaluation = _create_structured_completion(
        response_model=ConsolidatedProjectEvaluation,
        messages=[{"role": "user", "content": prompt}],
    )

    if commune:
        try:
            from app.rules_engine import evaluate_prc_numeric_rules
            prc_findings = evaluate_prc_numeric_rules(
                project_metadata=new_doc_meta_dict or meta,
                region=region,
                commune=commune,
                zone_code=zone_code
            )
            for f in prc_findings:
                status_map = {
                    "PASS": "CUMPLE",  # nosec B105 - Etiqueta de estado normativo, no es una contraseña
                    "FAIL": "NO CUMPLE",
                    "WARNING": "ALERTA",
                    "UNVERIFIABLE": "NO VERIFICABLE",
                    "NOT_APPLICABLE": "NO APLICA",
                }
                ev_str = str(f.get("evidence", ""))
                rule_chk = RuleCheck(
                    rule_id=f.get("norm_ref", "PRC Local"),
                    category="Zonificación y Alturas",
                    element_inspected=f.get("title", "Parámetro PRC"),
                    evidence_found=ev_str if ev_str != "[]" else f.get("notes", ""),
                    document_source="Cálculo Paramétrico PRC",
                    status=status_map.get(f.get("status"), "ALERTA"),
                    detection_method="Motor Determinista PRC",
                    technical_rationale=f.get("notes", "")
                )
                if not any(r.rule_id == rule_chk.rule_id and r.element_inspected == rule_chk.element_inspected for r in response.inspected_rules):
                    response.inspected_rules.insert(0, rule_chk)
        except Exception as prc_err:
            print(f"Advertencia al adjuntar reglas deterministas PRC: {prc_err}")

    return response


def evaluate_and_consolidate_document(
    doc_text: str,
    doc_type: str,
    oguc_text: str,
    project_metadata: Dict[str, Any],
    existing_context: str,
    existing_infractions: List[Dict[str, Any]],
    observaciones: str = "",
    pdf_path: Optional[str] = None,
    zone_code: Optional[str] = None,
) -> UnifiedDocumentConsolidation:
    """
    Flujo optimizado de 1 sola llamada a Gemini (ahorra ~50% de cuota RPD/TPM y latencia):
    analiza el documento recién cargado y consolida el contexto global del proyecto en
    una única respuesta estructurada.
    """
    if not client:
        raise ValueError("El cliente de Gemini/Instructor no está inicializado.")

    region = project_metadata.get("region", "")
    commune = project_metadata.get("commune", "")
    meta = project_metadata.get("extracted_metadata") if isinstance(project_metadata.get("extracted_metadata"), dict) else {}
    resolved_zone = zone_code or meta.get("zona_prc") or meta.get("zona") or meta.get("zona_regulador")
    is_rural = _is_rural_project_context(
        zone_code=resolved_zone,
        text=f"{existing_context}\n{doc_text[:8000]}",
        metadata=meta,
    )

    oguc_budget = _get_oguc_token_budget(18000)
    relevant_oguc = retrieve_relevant_oguc_content(doc_text, oguc_text, max_tokens_budget=oguc_budget)
    existing_infractions_str = json.dumps(existing_infractions, ensure_ascii=False, indent=2)

    prompt_text = (
        "Actúa como un Director de Obras Municipales (DOM) y revisor normativo experto en Chile (LGUC, OGUC y PRC).\n"
        "En esta única respuesta debes realizar DOS tareas coordinadas:\n"
        "A) `document_analysis`: analizar el documento recién subido.\n"
        "B) `consolidated_evaluation`: consolidar el estado global actualizado del expediente completo.\n\n"
        "--- METADATOS DEL PROYECTO ---\n"
        f"Nombre: {project_metadata.get('name')} | Tipo: {project_metadata.get('project_type')}\n"
        f"Ubicación: Comuna de {commune}, Región {region}\n"
        f"Ficha catastral: Rol {project_metadata.get('terrain_rol')}, Manzana {project_metadata.get('block')}, Lote {project_metadata.get('lot')}\n"
        f"Tipo de documento nuevo: '{doc_type}'\n\n"
    )
    if observaciones:
        prompt_text += f"--- OBSERVACIONES DEL PROYECTISTA ---\n{observaciones}\n\n"

    prompt_text += f"--- LEY OFICIAL (ARTÍCULOS RELEVANTES OGUC CHILE) ---\n{relevant_oguc}\n\n"

    if commune:
        if is_rural:
            prompt_text += (
                "--- JURISDICCIÓN TERRITORIAL (ÁREA RURAL — ART. 55 LGUC) ---\n"
                f"El predio en {commune} está en Área Rural (fuera del Límite Urbano). "
                "El PRC urbano NO aplica y tiene impacto neutro (0.0%: ni suma ni resta puntaje). "
                "Evalúa la viabilidad de forma justa e independiente bajo Art. 55 LGUC, OGUC y exigencias del CIP.\n\n"
            )
        else:
            try:
                from knowledge.prc.registry import extract_prc_context_for_prompt
                prc_context = extract_prc_context_for_prompt(region=region, commune=commune, zone_code=resolved_zone)
                if prc_context:
                    prompt_text += f"--- ORDENANZA LOCAL (PLAN REGULADOR COMUNAL) ---\n{prc_context}\n\n"
            except Exception as prc_err:
                print(f"Advertencia cargando PRC para {commune}: {prc_err}")

    prompt_text += (
        "--- CONTEXTO ACUMULADO PREVIO DEL PROYECTO ---\n"
        f"{existing_context}\n\n"
        "--- INFRACCIONES/ALERTAS PENDIENTES PREVIAS ---\n"
        f"{existing_infractions_str}\n\n"
        "--- CONTENIDO DEL NUEVO DOCUMENTO ---\n"
        f"{doc_text}\n\n"
        "--- REGLAS DE EVALUACIÓN ---\n"
        "1. Evalúa la viabilidad normativa real (0.0 a 100.0) de forma justa tanto en Límite Urbano (OGUC + PRC) como en Zona Rural (Art. 55 LGUC + OGUC): estar en zona urbana o rural NO suma ni resta puntaje por sí mismo.\n"
        "2. En `consolidated_evaluation.consolidated_context`, entrega un resumen ejecutivo breve con un desglose objetivo explícito:\n"
        "   - **Factores que suman (+):** elementos concretos validados/subsanados (con cota o lámina).\n"
        "   - **Factores que restan (-):** incumplimientos o exigencias pendientes del CIP/OGUC/PRC que reducen el porcentaje.\n"
        "3. Resuelve infracciones previas si el nuevo documento las subsana, agrega las nuevas si existen y unifica metadatos (incluyendo 'zona_prc').\n"
        "4. Registra en `inspected_rules` las verificaciones reales (CUMPLE, NO CUMPLE, ALERTA, NO APLICA) con evidencia exacta.\n"
        "5. Asigna `recommended_dom_form_id` ('form_1'..'form_5') y valida `is_valid_architectural_doc` / `is_valid_project_documentation`.\n"
    )

    content_list: List[Any] = [prompt_text]
    if pdf_path and os.path.exists(pdf_path) and doc_type in ["site_plan", "sections", "elevations", "cuts"]:
        try:
            import fitz
            import base64
            from instructor.processing.multimodal import Image as InstructorImage

            doc = fitz.open(pdf_path)
            max_pages = min(len(doc), 2)
            images_added = 0
            for page_num in range(max_pages):
                page = doc.load_page(page_num)
                pix = page.get_pixmap(dpi=100)
                img_data = pix.tobytes("png")
                b64_str = base64.b64encode(img_data).decode("utf-8")
                content_list.append(InstructorImage.from_base64(f"data:image/png;base64,{b64_str}"))
                images_added += 1
            doc.close()

            if images_added > 0:
                prompt_text += (
                    "\n--- ENTRADA MULTIMODAL ---\n"
                    "Se adjuntan las láminas del plano como imágenes. Inspecciona cotas, alturas, distanciamientos y rasantes."
                )
                content_list[0] = prompt_text
        except Exception as img_err:
            print(f"Advertencia al renderizar imágenes del PDF para la IA: {img_err}")

    try:
        unified: UnifiedDocumentConsolidation = _create_structured_completion(
            response_model=UnifiedDocumentConsolidation,
            messages=[{"role": "user", "content": content_list}],
        )
    except Exception as api_err:
        print(f"Advertencia: Falló el análisis multimodal unificado ({api_err}). Reintentando solo con texto...")
        unified = _create_structured_completion(
            response_model=UnifiedDocumentConsolidation,
            messages=[{"role": "user", "content": prompt_text}],
        )

    if commune:
        try:
            from app.rules_engine import evaluate_prc_numeric_rules
            merged_meta = {**meta, **{item.key: item.value for item in unified.consolidated_evaluation.extracted_metadata}}
            final_zone = merged_meta.get("zona_prc") or merged_meta.get("zona") or resolved_zone
            if is_rural and not final_zone:
                final_zone = "Zona Rural"
            prc_findings = evaluate_prc_numeric_rules(
                project_metadata=merged_meta,
                region=region,
                commune=commune,
                zone_code=final_zone,
            )
            status_map = {
                "PASS": "CUMPLE",  # nosec B105 - Etiqueta de estado normativo, no es una contraseña
                "FAIL": "NO CUMPLE",
                "WARNING": "ALERTA",
                "UNVERIFIABLE": "NO VERIFICABLE",
                "NOT_APPLICABLE": "NO APLICA",
            }
            for f in prc_findings:
                ev_str = str(f.get("evidence", ""))
                rule_chk = RuleCheck(
                    rule_id=f.get("norm_ref", "PRC Local"),
                    category="Zonificación y Alturas",
                    element_inspected=f.get("title", "Parámetro PRC"),
                    evidence_found=ev_str if ev_str != "[]" else f.get("notes", ""),
                    document_source="Cálculo Paramétrico PRC",
                    status=status_map.get(f.get("status"), "ALERTA"),
                    detection_method="Motor Determinista PRC",
                    technical_rationale=f.get("notes", ""),
                )
                if not any(
                    r.rule_id == rule_chk.rule_id and r.element_inspected == rule_chk.element_inspected
                    for r in unified.consolidated_evaluation.inspected_rules
                ):
                    unified.consolidated_evaluation.inspected_rules.insert(0, rule_chk)
        except Exception as prc_err:
            print(f"Advertencia al adjuntar reglas deterministas PRC en flujo unificado: {prc_err}")

    return unified

def rebuild_project_context(project_id: str, jwt_token: str, oguc_text: str) -> Dict[str, Any]:
    import logging
    logger = logging.getLogger("iana.rebuild")
    
    from app.db import get_supabase_client, update_project_context_db
    
    client_db = get_supabase_client(jwt_token)
    try:
        res = client_db.table("documents").select("*, document_analyses(*)").eq("project_id", project_id).order("uploaded_at", desc=False).execute()
        docs = res.data or []
        
        proj_res = client_db.table("projects").select("*").eq("id", project_id).execute()
        if not proj_res.data:
            return {"success": False, "error": "El proyecto no existe."}
        project = proj_res.data[0]
        
        if not docs:
            reset_data = {
                "consolidated_context": "Proyecto inicializado sin documentos cargados.",
                "consolidated_infractions": [],
                "success_probability": 0.0,
                "extracted_metadata": {},
                "terrain_rol": None,
                "block": None,
                "lot": None
            }
            return update_project_context_db(project_id, reset_data, jwt_token)
            
        consolidated_context = "Proyecto inicializado."
        consolidated_infractions = []
        current_meta = {}
        last_success_probability = 100.0

        # Optimización de cuota API: consolidar todos los análisis almacenados en 1 sola llamada a Gemini
        combined_summaries: List[str] = []
        combined_infractions: List[Infraction] = []
        combined_meta_map: Dict[str, str] = {}
        all_valid = True
        latest_obs = ""

        for doc in docs:
            analyses = doc.get("document_analyses", [])
            if not analyses:
                continue

            analysis_data = analyses[0]
            db_metadata = analysis_data.get("metadata") or {}
            fname = doc.get("file_name") or doc.get("id", "Documento")
            dtype = doc.get("document_type", "documento")
            summary = analysis_data.get("extracted_text_summary", "")
            if summary:
                combined_summaries.append(f"[{dtype} — {fname}]: {summary}")

            if not db_metadata.get("is_valid", True):
                all_valid = False

            for inf in (analysis_data.get("infractions") or []):
                combined_infractions.append(Infraction(**inf))

            for k, v in db_metadata.items():
                if k not in ["is_valid", "observations"]:
                    combined_meta_map[k] = str(v)

            obs = db_metadata.get("observations", "")
            if obs:
                latest_obs = obs

        if combined_summaries or combined_infractions or combined_meta_map:
            aggregated_doc = DocumentSpecificAnalysis(
                document_summary="\n\n".join(combined_summaries) or "Expediente con documentos cargados.",
                is_valid_architectural_doc=all_valid,
                infractions=combined_infractions,
                extracted_metadata=[MetadataItem(key=k, value=v) for k, v in combined_meta_map.items()],
            )

            consolidated = consolidate_project_context(
                project_metadata=project,
                existing_context=consolidated_context,
                existing_infractions=[],
                new_doc_analysis=aggregated_doc,
                oguc_text=oguc_text,
            )

            consolidated_context = consolidated.consolidated_context
            consolidated_infractions = [inf.model_dump() for inf in consolidated.consolidated_infractions]
            consolidated_meta_dict = {item.key: item.value for item in consolidated.extracted_metadata}
            current_meta = {**combined_meta_map, **consolidated_meta_dict}
            current_meta["is_valid"] = consolidated.is_valid_project_documentation
            current_meta["inspected_rules"] = [r.model_dump() for r in consolidated.inspected_rules]
            last_success_probability = consolidated.success_probability
            if latest_obs:
                current_meta["observations"] = latest_obs
                
        update_res = update_project_context_db(
            project_id=project_id,
            context_data={
                "consolidated_context": consolidated_context,
                "consolidated_infractions": consolidated_infractions,
                "success_probability": last_success_probability,
                "extracted_metadata": current_meta,
                "terrain_rol": current_meta.get("rol_terreno"),
                "block": current_meta.get("manzana"),
                "lot": current_meta.get("lote")
            },
            jwt_token=jwt_token
        )
        return update_res
    except Exception as e:
        logger.error(f"Error al reconstruir el contexto del proyecto: {e}")
        return {"success": False, "error": str(e)}