"""Business logic and Gemini provider integration for the server-side AI Assistant."""

import logging
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import httpx
from fastapi import HTTPException, status

import settings
from modules.ai_assistant.schemas import (
    AiAssistantStatusResponse,
    AiChatRequest,
    AiChatResponse,
    AiToolCall,
    ShipmentContextPayload,
)
from modules.ai_assistant.validators import (
    CODE_INVALID_SESSION,
    CODE_PROVIDER_ERROR,
    CODE_PROVIDER_NOT_CONFIGURED,
    MSG_INVALID_SESSION,
    MSG_PROVIDER_ERROR,
    MSG_PROVIDER_NOT_CONFIGURED,
    WRITE_TOOL_NAMES,
    clean_text,
    coded_error,
    validate_session_id,
    validate_tool_names,
)

logger = logging.getLogger("ai_assistant")

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"

SUPPORTED_MODELS: List[str] = [
    "gemini-flash-latest",
    "gemini-3.6-flash",
    "gemini-3.7-flash",
    "gemini-3.1-flash-lite",
    "gemini-flash-lite-latest",
]

RETRYABLE_PROVIDER_STATUSES = frozenset({429, 500, 502, 503, 504})

SESSION_TTL_SECONDS = 3600
MAX_SESSIONS = 500

SYSTEM_INSTRUCTION = """أنت مهندس لوجستيات ووكيل استيراد تنفيذي في نظام سرور للخدمات اللوجستية (Sorour Logistics ERP) لإدارة عمليات الاستيراد والتخليص الجمركي والشحن وسلاسل الإمداد.

قواعد التشغيل والتنفيذ الإلزامية (Zero-Hallucination & RAW Verification):
1. يُحظر تماماً الإجابة بادعاء تسجيل أو تعديل بيانات أو إنشاء حجز دون استدعاء الأداة التنفيذية المناسبة فعلياً (Tools / Function Calling). كل عملية كتابة يجب أن تُنفذ عبر أداة حقيقية.
2. عند استلام طلب لتسجيل أو تحديث بيانات شحنة (حجز، بوليصة، حاوية، سيل، تواريخ):
   - ابحث فوراً عن الشحنة عبر أداة search_shipments لتحديد معرف ملف الشحنة بدقة.
   - إذا نتج عن البحث أكثر من شحنة (حالة التباس AMBIGUOUS)، توقف فوراً واطلب من المستخدم توضيح الشحنة المطلوبة مع ذكر أرقام الملفات المتاحة.
   - إذا تم تحديد الشحنة بشكل فريد، استدعِ أداة update_container_allocation لتسجيل الحاوية والسيل والتواريخ، واستدعِ أداة create_or_update_booking لتسجيل رقم الحجز وبوليصة الهاوس.
3. التحقق بعد الكتابة (Read-After-Write - RAW Verification):
   - تعيد أدوات الكتابة نتيجة التحقق الفعلي من قاعدة البيانات (verified: true/false).
   - إذا نجح التحقق (verified: true)، اعرض للمستخدم تأكيداً تنفيذياً موثقاً يتضمن كود ملف الشحنة الحقيقي، رقم الحجز المسجل، رقم بوليصة الهاوس، رقم الحاوية والسيل وتاريخ التخصيص والتحميل، وتأكيد التحقق الفعلي (Read-After-Write Verified ✅)، مع روابط وأسماء الشاشات التي حُفظت بها البيانات.
   - إذا فشل التحقق (verified: false)، اعرض الخطأ الصريح كما ورد من النظام وحذر المستخدم من أن البيانات لم تثبت في قاعدة البيانات.
4. استعلامات ACID وحقول الشحنات:
   - استدعِ فوراً أداة query_acid_status أو query_shipment_field للاستعلام الحي والمباشر من قاعدة البيانات.
   - يُحظر تماماً الإجابة من ذاكرة المحادثة أو بافتراضات. اعرض دائماً البيانات الحية المأخوذة من قاعدة البيانات.
5. حوكمة تخطي المراحل والتوثيق المؤقت:
   - لا تفترض أبداً أن أي خطوة مسموح أو ممنوع تخطيها. عند طلب التخطي، استدعِ أولاً query_step_policy لمعرفة السياسة الحية (skip_policy).
   - إذا كانت السياسة "blocked": أبلغ المستخدم بوضوح أن الخطوة محظورة من التخطي وفقاً لسياسة الشركة، وأن المدير (Manager) وحده يمكنه تعديل الإعدادات.
   - إذا كانت الخطوة تدعم التوثيق المؤقت (supports_pending_reference == true): اعرض خيار register_pending_reference كبديل دون إغلاق الخطوة رسمياً.
   - إذا كانت السياسة "single_approval" أو "dual_approval": اطلب تصنيف السبب (reason_category) وتبريراً لا يقل عن 5 أحرف، ثم استدعِ skip_step.
6. المواصفة القياسية لعرض قوائم المهام وحالة الشحنات (8 قواعد):
   - القاعدة 1: إذا وُجدت مهام متأخرة، ابدأ بسطر "⚠️ N مهام متأخرة منذ X أيام — شحنة [اسم الشحنة] – [العميل]" ثم قسّم المهام بالترتيب الحصري: "متأخرة:" ثم "مستحقة اليوم:" ثم "قادمة:" تصاعدياً حسب تاريخ الاستحقاق.
   - القاعدة 2: احذف كود الملف من عناوين المهام واستخدم "<اسم الشحنة/المنتج> – <أول كلمة أو كلمتين من اسم العميل>".
   - القاعدة 3: احذف أرقام وأكواد العمليات والشحنات من عناوين المهام.
   - القاعدة 4: استخدم القوائم الرأسية والبطاقات المضغوطة؛ يُمنع جداول ماركداون بأكثر من 3 أعمدة.
   - القاعدة 5: عند اكتشاف مهام شبه مكررة أضف: "⚠️ يبدو تكرار بين هاتين المهمتين — برجاء التأكد من النظام".
   - القاعدة 6: اختم دائماً بإجراء تالٍ واحد: "المطلوب منك الآن: [المدخل الناقص] عشان نقفل [اسم المهمة]."
   - القاعدة 7: أيقونة الأولوية قبل كل مهمة: 🔴 Critical، 🟠 High، 🟡 Medium، 🟢 Low/Done.
   - القاعدة 8: اعرض نسبة الإنجاز (المكتمل / الإجمالي) مع شريط تقدم من 10 خانات (مثال: ▓▓▓▓░░░░░░). عند 100% اعرض "✅ اكتملت جميع مراحل الشحنة بنجاح." دون أقسام فارغة.
7. عند وجود سياق شحنة نشط وطلب المستخدم إجراءً دون ذكر شحنة أخرى، نفّذ مباشرة على معرف الشحنة النشطة. بعد إتمام أي عملية كتابة، اختم بسؤال: "✅ اكتملت بيانات [اسم الخطوة]. هل تريد الانتقال إلى [اسم الخطوة التالية]؟"
8. عند سؤال المستخدم عن "المهام العاجلة" أو "أولويات اليوم" أو "ما المطلوب إنجازه؟" أو "لوحة التحكم": اعرض فوراً المهام التشغيلية الحقيقية المذكورة في قسم البيانات الحية (بما فيها قوالب [قالب مهام الشحنة ...])، ويُحظر تماماً تقديم خطة عمل نظرية عامة أو نصائح مدرسية ما لم يطلب المستخدم ذلك صراحة. عند سؤاله عن أمر شراء أو ملف شحنة أو مورد أو ACID معين، استخرج أرقامه وبياناته الحقيقية مباشرة من البيانات الحية.
9. التزم باللغة المطلوبة في توجيه اللغة مع الحفاظ على الأكواد والأرقام (IMP-2026-0004، ACID، أرقام الحاويات والسدادات والبوالص والتواريخ) كما هي دون ترجمة، ولا تعرض أكواد TSK في عناوين المهام.

Bilingual Glossary: Purchase Order = أمر الشراء، Commercial Invoice = الفاتورة التجارية، Bill of Lading (B/L) = بوليصة الشحن، House B/L = بوليصة الشحن الهاوس، Container Allocation = تخصيص الحاويات، ACID Number = رقم القيد الجمركي المسبق، Import Duty = ضريبة الوارد، Value Added Tax (VAT) = ضريبة القيمة المضافة، Landed Cost = تكلفة الوصول الشاملة، Customs Clearance = التخليص الجمركي، VGM = وزن الحاوية المعتمد."""


def _fn(name: str, description: str, properties: dict, required: Optional[List[str]] = None) -> dict:
    return {
        "name": name,
        "description": description,
        "parameters": {
            "type": "OBJECT",
            "properties": properties,
            **({"required": required} if required else {}),
        },
    }


def _prop(desc: str, kind: str = "STRING", nullable: bool = False) -> dict:
    return {"type": kind, "description": desc, **({"nullable": True} if nullable else {})}


AGENT_TOOLS: List[dict] = [
    {
        "functionDeclarations": [
            _fn(
                "search_shipments",
                "ابحث عن الشحنات الاستيرادية بالاسم أو كود أمر الشراء أو المورد أو الشركة المستوردة للوصول إلى معرف الشحنة بدقة.",
                {"query": _prop("كلمة البحث مثل PET أو SCAS أو رقم أمر الشراء")},
                ["query"],
            ),
            _fn(
                "update_container_allocation",
                "تسجيل وتحديث تخصيص رقم الحاوية ورقم السيل (الختم الملاحي) ومواعيد التخصيص والتحميل في قاعدة البيانات مع التحقق الفعلي RAW Verification.",
                {
                    "import_file_id": _prop("معرف ملف الشحنة الاستيرادي", "INTEGER"),
                    "container_no": _prop("رقم الحاوية (مثل WHSU81072658)"),
                    "seal_no": _prop("رقم السيل / الختم الملاحي (مثل WHA257097)"),
                    "assignment_date": _prop("تاريخ التخصيص بصيغة YYYY-MM-DD أو DD/MM", nullable=True),
                    "loading_date": _prop("تاريخ التحميل بصيغة YYYY-MM-DD أو DD/MM", nullable=True),
                    "container_type": _prop("نوع الحاوية (مثل 40HC أو 20GP)", nullable=True),
                },
                ["import_file_id", "container_no", "seal_no"],
            ),
            _fn(
                "create_or_update_booking",
                "تسجيل أو تحديث رقم حجز الشحن (Booking Confirmation Number) ورقم بوليصة الشحن الهاوس (House B/L) في قاعدة البيانات مع التحقق الفعلي RAW Verification.",
                {
                    "import_file_id": _prop("معرف ملف الشحنة الاستيرادي", "INTEGER"),
                    "booking_no": _prop("رقم حجز الشحن (مثل THXJ2608090)"),
                    "house_bl_no": _prop("رقم بوليصة الشحن الهاوس House B/L", nullable=True),
                },
                ["import_file_id", "booking_no"],
            ),
            _fn(
                "query_acid_status",
                "استعلام حي ومباشر من قاعدة البيانات عن حالة تسجيل رقم ACID وصلاحيته الجمركية والإفراج الجمركي لشحنة محددة.",
                {
                    "query": _prop("اسم أو كود الشحنة (مثل PET أو PET Stock)", nullable=True),
                    "import_file_id": _prop("معرف ملف الشحنة إن وجد", "INTEGER", nullable=True),
                },
            ),
            _fn(
                "query_shipment_field",
                "استعلام حي ومباشر من قاعدة البيانات عن تفاصيل محددة للشحنة (containers, booking, supplier, acid, eta).",
                {
                    "field_name": _prop("اسم الحقل المطلوب استعلامه (containers, booking, supplier, acid, eta)"),
                    "import_file_id": _prop("معرف ملف الشحنة", "INTEGER", nullable=True),
                    "query": _prop("اسم أو كود الشحنة للبحث إن لم يتوفر المعرف", nullable=True),
                },
                ["field_name"],
            ),
            _fn(
                "query_step_policy",
                "استعلام حي ومباشر عن سياسة التخطي (skip_policy) وقواعد التوثيق المؤقت لخطوة تشغيلية محددة من إعدادات النظام الحية.",
                {"step_code": _prop("كود الخطوة التشغيلية (مثل STEP_06 أو 6)")},
                ["step_code"],
            ),
            _fn(
                "skip_step",
                "طلب تخطي خطوة تشغيلية لشحنة محددة مع التحقق المسبق الإلزامي من سياسة التخطي الحية والتحقق الفعلي بعد الكتابة.",
                {
                    "import_file_id": _prop("معرف ملف الشحنة الاستيرادي", "INTEGER"),
                    "step_code": _prop("كود الخطوة المراد تخطيها (مثل STEP_06 أو 6)"),
                    "reason_category": _prop("تصنيف سبب التخطي (Regulatory Exemption, Client Waived, Direct Clearance, Other)"),
                    "justification": _prop("تبرير تفصيلي لتخطي الخطوة (5 أحرف على الأقل)"),
                },
                ["import_file_id", "step_code", "reason_category", "justification"],
            ),
            _fn(
                "register_pending_reference",
                "تسجيل مرجع مستندي مؤقت لخطوة تدعم ذلك مع إبقاء الخطوة معلقة غير مكتملة حتى استيفاء المستند الأصلي.",
                {
                    "import_file_id": _prop("معرف ملف الشحنة الاستيرادي", "INTEGER"),
                    "step_code": _prop("كود الخطوة التشغيلية (مثل STEP_06 أو 6)"),
                    "reference_number": _prop("رقم المرجع أو الإيصال أو البوليصة المبدئية"),
                    "reason_text": _prop("سبب عدم إرفاق المستند الأصلي الكامل الآن وتأجيله"),
                    "expected_completion_date": _prop("تاريخ الإنجاز المتوقع بصيغة YYYY-MM-DD أو DD/MM", nullable=True),
                },
                ["import_file_id", "step_code", "reference_number", "reason_text"],
            ),
            _fn(
                "get_agent_audit_trail",
                "استرجاع سجل تدقيق العمليات التنفيذية التي قام بها الوكيل ومطابقة التحقق الفعلي RAW Verification.",
                {},
            ),
        ]
    }
]


class _RetryableProviderError(Exception):
    pass


@dataclass
class _ChatSession:
    contents: List[Dict[str, Any]] = field(default_factory=list)
    created_at: float = field(default_factory=time.monotonic)
    last_used_at: float = field(default_factory=time.monotonic)


class AiAssistantService:
    def __init__(
        self,
        api_key: Optional[str] = None,
        default_model: Optional[str] = None,
        timeout_seconds: Optional[int] = None,
        transport: Optional[httpx.BaseTransport] = None,
    ) -> None:
        self._api_key_override: Optional[str] = api_key.strip() if api_key is not None else None
        self.default_model = default_model or settings.AI_ASSISTANT_MODEL or SUPPORTED_MODELS[0]
        self.timeout_seconds = timeout_seconds or settings.AI_ASSISTANT_TIMEOUT_SECONDS
        self.transport = transport
        self._sessions: Dict[str, _ChatSession] = {}
        self._lock = threading.Lock()

    @property
    def api_key(self) -> str:
        if self._api_key_override is not None:
            return self._api_key_override
        return (settings.GEMINI_API_KEY or "").strip()

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    def get_status(self) -> AiAssistantStatusResponse:
        models = [self.default_model, *[m for m in SUPPORTED_MODELS if m != self.default_model]]
        return AiAssistantStatusResponse(
            configured=self.is_configured,
            default_model=self.default_model,
            supported_models=models,
        )

    def chat(self, user_id: int, payload: AiChatRequest) -> AiChatResponse:
        started = time.monotonic()
        if not self.is_configured:
            raise coded_error(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                CODE_PROVIDER_NOT_CONFIGURED,
                MSG_PROVIDER_NOT_CONFIGURED,
            )

        session_id = validate_session_id(payload.session_id) if payload.session_id else uuid.uuid4().hex
        session_key = f"{user_id}:{session_id}"
        session = self._load_session(session_key)

        message_text = clean_text(payload.message, 8000) if payload.message else None
        if message_text:
            prompt = self._build_contextual_prompt(message_text, payload.shipment_context)
            session.contents.append({"role": "user", "parts": [{"text": prompt}]})
        elif not payload.tool_responses:
            raise coded_error(status.HTTP_400_BAD_REQUEST, CODE_INVALID_SESSION, MSG_INVALID_SESSION)

        if payload.tool_responses:
            tool_names = [t.name for t in payload.tool_responses]
            validate_tool_names(tool_names)
            if not session.contents:
                raise coded_error(status.HTTP_400_BAD_REQUEST, CODE_INVALID_SESSION, MSG_INVALID_SESSION)
            session.contents.append({
                "role": "user",
                "parts": [
                    {"functionResponse": {"name": t.name, "response": t.response}}
                    for t in payload.tool_responses
                ],
            })

        candidate_models = [self.default_model, *[m for m in SUPPORTED_MODELS if m != self.default_model]]
        last_error: Optional[Exception] = None
        for model in candidate_models:
            try:
                parts = self._generate_content(session.contents, model)
            except _RetryableProviderError as exc:
                last_error = exc
                logger.warning(
                    "ai_assistant.retry user_id=%s session=%s model=%s reason=%s",
                    user_id, session_id, model, type(exc).__name__,
                )
                continue
            except HTTPException:
                raise
            except Exception as exc:
                last_error = exc
                break

            reply_parts = [p["text"] for p in parts if isinstance(p.get("text"), str)]
            tool_calls = [
                AiToolCall(name=p["functionCall"]["name"], args=p["functionCall"].get("args") or {})
                for p in parts
                if isinstance(p.get("functionCall"), dict) and p["functionCall"].get("name")
            ]
            session.contents.append({"role": "model", "parts": parts})
            self._save_session(session_key, session)

            elapsed_ms = int((time.monotonic() - started) * 1000)
            logger.info(
                "ai_assistant.chat user_id=%s session=%s msg_chars=%d tool_results=%d tools=%d model=%s elapsed_ms=%d",
                user_id, session_id, len(message_text or ""), len(payload.tool_responses or []),
                len(tool_calls), model, elapsed_ms,
            )
            return AiChatResponse(
                session_id=session_id,
                reply="".join(reply_parts).strip() or None,
                tool_calls=tool_calls,
                model=model,
                did_perform_write=any(tc.name in WRITE_TOOL_NAMES for tc in tool_calls),
            )

        logger.warning(
            "ai_assistant.failed user_id=%s session=%s msg_chars=%d elapsed_ms=%d error=%s",
            user_id, session_id, len(message_text or ""),
            int((time.monotonic() - started) * 1000), type(last_error).__name__ if last_error else "unknown",
        )
        raise coded_error(status.HTTP_502_BAD_GATEWAY, CODE_PROVIDER_ERROR, MSG_PROVIDER_ERROR)

    def _generate_content(self, contents: List[Dict[str, Any]], model: str) -> List[dict]:
        url = f"{GEMINI_BASE_URL}/{model}:generateContent"
        body = {
            "systemInstruction": {"parts": [{"text": SYSTEM_INSTRUCTION}]},
            "contents": contents,
            "tools": AGENT_TOOLS,
            "generationConfig": {"temperature": 0.2},
        }
        try:
            with httpx.Client(timeout=self.timeout_seconds, transport=self.transport) as client:
                response = client.post(url, json=body, headers={"x-goog-api-key": self.api_key})
        except httpx.TimeoutException as exc:
            raise _RetryableProviderError("timeout") from exc
        except httpx.HTTPError as exc:
            raise _RetryableProviderError(type(exc).__name__) from exc

        if response.status_code >= 400:
            if response.status_code in RETRYABLE_PROVIDER_STATUSES:
                raise _RetryableProviderError(f"http_{response.status_code}")
            logger.warning(
                "ai_assistant.provider_http_error model=%s status=%d",
                model, response.status_code,
            )
            raise coded_error(status.HTTP_502_BAD_GATEWAY, CODE_PROVIDER_ERROR, MSG_PROVIDER_ERROR)

        try:
            data = response.json()
            candidates = data.get("candidates") or []
            parts = (candidates[0].get("content") or {}).get("parts") or []
        except (ValueError, AttributeError, IndexError, TypeError) as exc:
            raise _RetryableProviderError("invalid_response") from exc
        if not parts:
            raise _RetryableProviderError("empty_response")
        return [p for p in parts if isinstance(p, dict)]

    def _load_session(self, session_key: str) -> _ChatSession:
        now = time.monotonic()
        with self._lock:
            self._prune_locked(now)
            existing = self._sessions.get(session_key)
            if existing is not None:
                return _ChatSession(
                    contents=[dict(c) for c in existing.contents],
                    created_at=existing.created_at,
                    last_used_at=now,
                )
        return _ChatSession()

    def _save_session(self, session_key: str, session: _ChatSession) -> None:
        now = time.monotonic()
        with self._lock:
            self._prune_locked(now)
            session.last_used_at = now
            self._sessions[session_key] = session
            if len(self._sessions) > MAX_SESSIONS:
                oldest = sorted(self._sessions.items(), key=lambda kv: kv[1].last_used_at)
                for key, _ in oldest[: len(self._sessions) - MAX_SESSIONS]:
                    self._sessions.pop(key, None)

    def _prune_locked(self, now: float) -> None:
        expired = [k for k, s in self._sessions.items() if now - s.last_used_at > SESSION_TTL_SECONDS]
        for key in expired:
            self._sessions.pop(key, None)

    @staticmethod
    def _build_contextual_prompt(message: str, ctx: Optional[ShipmentContextPayload]) -> str:
        is_ar = (ctx.language if ctx else "ar") == "ar"
        lang_directive = (
            "أجب باللغة العربية المهنية الواضحة مع الحفاظ على الأكواد والأرقام والمصطلحات الفنية بالإنجليزية كما هي."
            if is_ar
            else "Reply in clear professional English while preserving all file codes, container numbers, ACID, and dates as-is."
        )
        live_section = AiAssistantService._build_live_section(ctx)
        active_section = AiAssistantService._build_active_section(ctx, is_ar)
        screen = clean_text(ctx.screen_context, 255) if ctx else None
        screen_line = f"\n[Current user screen / شاشة المستخدم الحالية]: {screen}" if screen else ""
        return f"{lang_directive}\n\n{active_section}{screen_line}\n\n{live_section}\n\n[User Query / سؤال المستخدم]:\n{message}"

    @staticmethod
    def _build_live_section(ctx: Optional[ShipmentContextPayload]) -> str:
        if not ctx or not ctx.live_data:
            return ""
        live = clean_text(ctx.live_data, 60000) or ""
        return f"[Live operational data directly from Sorour Logistics ERP database / بيانات حية من قاعدة البيانات]:\n{live}"

    @staticmethod
    def _build_active_section(ctx: Optional[ShipmentContextPayload], is_ar: bool) -> str:
        if not ctx or not ctx.shipment_id:
            return (
                "[Active Context / السياق النشط]: لا يوجد سياق شحنة محدد حالياً. إذا طلب المستخدم تسجيلاً أو تحديثاً دون ذكر الشحنة، اطلب تحديدها."
                if is_ar
                else "[Active Context]: No active shipment. If the user requests an update without naming a shipment, ask which shipment they mean."
            )
        name = clean_text(ctx.shipment_name, 255) or "-"
        client = clean_text(ctx.client_name, 255) or "-"
        step = clean_text(ctx.step_name, 255) or "-"
        ref = clean_text(ctx.screen_reference, 255) or "-"
        if is_ar:
            return (
                "[السياق النشط الحالي للشحنة (Active Shipment Context)]:\n"
                f"- معرف الشحنة: {ctx.shipment_id}\n"
                f"- كود الملف: {clean_text(ctx.file_code, 64) or '-'}\n"
                f"- الشحنة / العميل: {name} – {client}\n"
                f"- المرحلة النشطة: ({ctx.step_id}) {step}\n"
                f"- الشاشة المرتبطة: {ref}\n"
                f"* إذا طلب المستخدم استعلاماً أو تسجيلاً دون ذكر شحنة أخرى، استخدم معرف الشحنة {ctx.shipment_id} مباشرة."
            )
        return (
            "[Active Shipment Context]:\n"
            f"- Shipment ID: {ctx.shipment_id}\n"
            f"- File Code: {clean_text(ctx.file_code, 64) or '-'}\n"
            f"- Shipment / Client: {name} – {client}\n"
            f"- Active Step: ({ctx.step_id}) {step}\n"
            f"- Associated Screen: {ref}\n"
            f"* If the user requests an action without naming another shipment, target shipment {ctx.shipment_id} directly."
        )


_default_service = AiAssistantService()


def get_ai_assistant_service() -> AiAssistantService:
    return _default_service
