import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:shared_preferences/shared_preferences.dart';
import '../../features/import_files/providers/import_files_provider.dart';
import '../../features/import_files/models/import_file_model.dart';
import '../../features/purchase_orders/providers/purchase_orders_provider.dart';
import '../../features/import_documentation/providers/import_documentation_provider.dart';
import '../../features/smart_tasks/providers/smart_tasks_provider.dart';
import '../../features/smart_tasks/models/smart_task_model.dart';
import '../constants/api_constants.dart';
import '../models/active_shipment_context.dart';
import '../network/api_error.dart';
import '../network/dio_client.dart';
import '../services/ai_agent_tool_executor.dart';
import '../utils/shipment_task_formatter.dart';
import '../utils/ai_language_detector.dart';
import '../../features/lifecycle_board/providers/lifecycle_board_provider.dart';
import '../../features/lifecycle_board/providers/step_config_provider.dart';

const Set<String> _writeToolNames = {
  'update_container_allocation',
  'create_or_update_booking',
  'skip_step',
  'register_pending_reference',
};

class _AiToolCallRequest {
  final String name;
  final Map<String, dynamic> args;

  const _AiToolCallRequest({required this.name, required this.args});
}

class _AiChatResult {
  final String sessionId;
  final String? reply;
  final List<_AiToolCallRequest> toolCalls;

  const _AiChatResult({
    required this.sessionId,
    required this.reply,
    required this.toolCalls,
  });
}

// ─── Message Model ─────────────────────────────────────────────────────────────

enum MessageSender { user, assistant, system }

class ChatMessage {
  final String id;
  final String text;
  final MessageSender sender;
  final DateTime timestamp;
  final bool isError;

  const ChatMessage({
    required this.id,
    required this.text,
    required this.sender,
    required this.timestamp,
    this.isError = false,
  });
}

// ─── State ─────────────────────────────────────────────────────────────────────

class AiAssistantState {
  final bool isPanelOpen;
  final bool isLoading;
  final List<ChatMessage> messages;
  final String currentScreenContext;
  final bool isAvailable;
  final bool isCheckingAvailability;
  final String activeLanguage; // 'ar' or 'en'
  final ActiveShipmentContext? activeContext;
  final bool isNavigatorOpen;
  final int? selectedShipmentId;
  final bool isGreetingDismissed;

  const AiAssistantState({
    this.isPanelOpen = false,
    this.isLoading = false,
    this.messages = const [],
    this.currentScreenContext = 'الشاشة الرئيسية',
    this.isAvailable = false,
    this.isCheckingAvailability = false,
    this.activeLanguage = 'ar',
    this.activeContext,
    this.isNavigatorOpen = false,
    this.selectedShipmentId,
    this.isGreetingDismissed = false,
  });

  bool get isArabic => activeLanguage == 'ar';
  bool get isEnglish => activeLanguage == 'en';
  bool get hasActiveContext => activeContext != null && !activeContext!.isExpired();

  AiAssistantState copyWith({
    bool? isPanelOpen,
    bool? isLoading,
    List<ChatMessage>? messages,
    String? currentScreenContext,
    bool? isAvailable,
    bool? isCheckingAvailability,
    String? activeLanguage,
    ActiveShipmentContext? activeContext,
    bool clearActiveContext = false,
    bool? isNavigatorOpen,
    int? selectedShipmentId,
    bool clearSelectedShipmentId = false,
    bool? isGreetingDismissed,
  }) {
    return AiAssistantState(
      isPanelOpen: isPanelOpen ?? this.isPanelOpen,
      isLoading: isLoading ?? this.isLoading,
      messages: messages ?? this.messages,
      currentScreenContext: currentScreenContext ?? this.currentScreenContext,
      isAvailable: isAvailable ?? this.isAvailable,
      isCheckingAvailability: isCheckingAvailability ?? this.isCheckingAvailability,
      activeLanguage: activeLanguage ?? this.activeLanguage,
      activeContext: clearActiveContext ? null : (activeContext ?? this.activeContext),
      isNavigatorOpen: isNavigatorOpen ?? this.isNavigatorOpen,
      selectedShipmentId: clearSelectedShipmentId ? null : (selectedShipmentId ?? this.selectedShipmentId),
      isGreetingDismissed: isGreetingDismissed ?? this.isGreetingDismissed,
    );
  }
}

// ─── Categorized Bilingual Quick Suggestions ──────────────────────────────────

class BilingualQuickSuggestion {
  final String labelAr;
  final String labelEn;
  final String promptAr;
  final String promptEn;
  final IconData icon;

  const BilingualQuickSuggestion({
    required this.labelAr,
    required this.labelEn,
    required this.promptAr,
    required this.promptEn,
    required this.icon,
  });

  String label(String lang) => lang == 'en' ? labelEn : labelAr;
  String prompt(String lang) => lang == 'en' ? promptEn : promptAr;
}

class QuickSuggestionCategory {
  final String titleAr;
  final String titleEn;
  final IconData icon;
  final List<BilingualQuickSuggestion> items;

  const QuickSuggestionCategory({
    required this.titleAr,
    required this.titleEn,
    required this.icon,
    required this.items,
  });

  String title(String lang) => lang == 'en' ? titleEn : titleAr;
}

const List<QuickSuggestionCategory> kCategorizedQuickSuggestions = [
  QuickSuggestionCategory(
    titleAr: 'إدارة الحاويات والشحن',
    titleEn: 'Container Management',
    icon: Icons.inventory_2_outlined,
    items: [
      BilingualQuickSuggestion(
        labelAr: 'تخصيص الحاويات',
        labelEn: 'Container Allocation',
        promptAr: 'ما هي بيانات تخصيص الحاويات وأرقام السدادات والأوزان المعتمدة لشحناتنا؟',
        promptEn: 'What are the container allocations, seal numbers, and VGM weights for our shipments?',
        icon: Icons.grid_view_rounded,
      ),
      BilingualQuickSuggestion(
        labelAr: 'حجز الشحن والبوالص',
        labelEn: 'Booking & House B/L',
        promptAr: 'كيف أسجل رقم حجز الشحن وبوليصة الشحن الداخلية لشحنة استيراد؟',
        promptEn: 'How do I register a freight booking confirmation and House B/L for an import shipment?',
        icon: Icons.directions_boat_outlined,
      ),
      BilingualQuickSuggestion(
        labelAr: 'حساب الحجم المكعب والأوزان',
        labelEn: 'CBM & Weight Engine',
        promptAr: 'كيف أحسب الحجم بالمتر المكعب والوزن الحجمي والوزن الخاضع للشحن؟',
        promptEn: 'How do I calculate CBM, volumetric weight, and chargeable weight for cargo packages?',
        icon: Icons.straighten_outlined,
      ),
    ],
  ),
  QuickSuggestionCategory(
    titleAr: 'الجمارك ومنظومة نافذة',
    titleEn: 'Customs & Nafeza',
    icon: Icons.account_balance_outlined,
    items: [
      BilingualQuickSuggestion(
        labelAr: 'استعلام الرقم التعريفي وصلاحيته',
        labelEn: 'ACID Status & Validity',
        promptAr: 'ما هي أرقام التسجيل المسبق للشحنات وتواريخ صلاحيتها وحالة الإفراج الجمركي؟',
        promptEn: 'What are the registered ACID numbers, validity dates, and customs release statuses?',
        icon: Icons.verified_outlined,
      ),
      BilingualQuickSuggestion(
        labelAr: 'حساب الضرائب الجمركية',
        labelEn: 'Customs Tax Engine',
        promptAr: 'كيف يتم حساب ضريبة الوارد وضريبة القيمة المضافة ورسوم الخدمات الجمركية؟',
        promptEn: 'How are Egyptian customs duties, VAT rates, and service fees calculated?',
        icon: Icons.calculate_outlined,
      ),
      BilingualQuickSuggestion(
        labelAr: 'مستندات الإفراج ونموذج 4',
        labelEn: 'Clearance Docs & Form 4',
        promptAr: 'ما هي المستندات المطلوبة للإفراج الجمركي واستيفاء نموذج 4 البنكي؟',
        promptEn: 'What documents are required for Egyptian customs release and Bank Form 4 compliance?',
        icon: Icons.description_outlined,
      ),
    ],
  ),
  QuickSuggestionCategory(
    titleAr: 'أولويات ومهام اليوم',
    titleEn: 'Daily Priorities & Tasks',
    icon: Icons.checklist_rtl_rounded,
    items: [
      BilingualQuickSuggestion(
        labelAr: 'أولويات اليوم العاجلة',
        labelEn: 'Today\'s Urgent Priorities',
        promptAr: 'ما هي المهام التشغيلية العاجلة وأولويات اليوم المجدولة لشحناتنا في النظام؟',
        promptEn: 'What are today\'s scheduled urgent operational tasks and shipment priorities in the system?',
        icon: Icons.alarm_on_rounded,
      ),
      BilingualQuickSuggestion(
        labelAr: 'مراحل شحنات الاستيراد',
        labelEn: 'Import Shipment Stages',
        promptAr: 'اشرح لي مراحل ملف الاستيراد من أمر الشراء حتى التخليص النهائي',
        promptEn: 'Explain the import file lifecycle stages from purchase order to final clearance.',
        icon: Icons.alt_route_outlined,
      ),
      BilingualQuickSuggestion(
        labelAr: 'شروط التجارة الدولية 2020',
        labelEn: 'Incoterms 2020 Rules',
        promptAr: 'ما الفرق بين شروط التسليم ومصفوفة المسؤوليات والتكاليف في الشروط التجارية الدولية؟',
        promptEn: 'What is the difference between FOB, CIF, and EXW regarding cost and risk distribution?',
        icon: Icons.swap_horiz_outlined,
      ),
    ],
  ),
];

// Flat fallback list for backwards compatibility
class QuickSuggestion {
  final String label;
  final String prompt;
  final IconData icon;

  const QuickSuggestion({
    required this.label,
    required this.prompt,
    required this.icon,
  });
}

final List<QuickSuggestion> kQuickSuggestions = kCategorizedQuickSuggestions
    .expand((c) => c.items)
    .map((item) => QuickSuggestion(
          label: item.labelAr,
          prompt: item.promptAr,
          icon: item.icon,
        ))
    .toList();

// ─── Notifier ─────────────────────────────────────────────────────────────────

class AiAssistantNotifier extends StateNotifier<AiAssistantState> {
  final Ref ref;
  String? _sessionId;
  bool _hasCheckedAvailability = false;
  CancelToken? _statusCancelToken;
  Future<void>? _inFlightStatusCheck;
  static const _contextPrefKey = 'ai_assistant_active_context';
  static const List<String> kSupportedModels = [
    'gemini-flash-latest',
    'gemini-3.6-flash',
    'gemini-3.7-flash',
    'gemini-3.1-flash-lite',
    'gemini-flash-lite-latest',
  ];

  AiAssistantNotifier(this.ref) : super(const AiAssistantState()) {
    _loadPersistedContext();
  }

  @override
  void dispose() {
    _statusCancelToken?.cancel('AiAssistantNotifier disposed');
    _statusCancelToken = null;
    super.dispose();
  }

  /// Lazily initializes server availability status once on first use.
  Future<void> ensureInitialized() {
    if (_hasCheckedAvailability) return Future.value();
    if (_inFlightStatusCheck != null) return _inFlightStatusCheck!;
    final check = _checkServerStatus();
    _inFlightStatusCheck = check;
    return check;
  }

  Future<void> _checkServerStatus() async {
    if (!mounted) return;
    _statusCancelToken?.cancel('Superseded availability check');
    final cancelToken = CancelToken();
    _statusCancelToken = cancelToken;
    state = state.copyWith(isCheckingAvailability: true);
    try {
      final response = await ref.read(dioProvider).get(
            ApiConstants.aiAssistantStatus,
            cancelToken: cancelToken,
          );
      final data = response.data;
      final configured = data is Map && data['configured'] == true;
      _hasCheckedAvailability = true;
      if (!mounted) return;
      state = state.copyWith(
        isAvailable: configured,
        isCheckingAvailability: false,
        messages: configured && state.messages.isEmpty ? [_buildWelcomeMessage()] : null,
      );
    } catch (_) {
      if (!cancelToken.isCancelled) {
        _hasCheckedAvailability = true;
      }
      if (!mounted) return;
      state = state.copyWith(isAvailable: false, isCheckingAvailability: false);
    } finally {
      if (identical(_statusCancelToken, cancelToken)) {
        _statusCancelToken = null;
      }
      _inFlightStatusCheck = null;
    }
  }

  Future<void> refreshAvailability() {
    final check = _checkServerStatus();
    _inFlightStatusCheck = check;
    return check;
  }

  ChatMessage _buildWelcomeMessage() {
    return ChatMessage(
      id: 'welcome',
      text: state.isEnglish
          ? 'Hello! I am your Sorour Logistics executive logistics agent. How can I help you execute and manage import, shipping, and customs clearance operations?'
          : 'مرحباً! أنا وكيل الاستيراد التنفيذي في سرور للخدمات اللوجستية. كيف أقدر أساعدك في تنفيذ ومتابعة عمليات الاستيراد والشحن والتخليص الجمركي؟',
      sender: MessageSender.assistant,
      timestamp: DateTime.now(),
    );
  }

  Future<void> _loadPersistedContext() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      final jsonStr = prefs.getString(_contextPrefKey);
      if (jsonStr != null && jsonStr.isNotEmpty) {
        final ctx = ActiveShipmentContext.fromJsonString(jsonStr);
        if (ctx != null && !ctx.isExpired()) {
          state = state.copyWith(
            activeContext: ctx,
            selectedShipmentId: ctx.shipmentId,
          );
        } else if (ctx != null && ctx.isExpired()) {
          await prefs.remove(_contextPrefKey);
        }
      }
    } catch (_) {}
  }

  Future<void> setActiveContext(ActiveShipmentContext context) async {
    state = state.copyWith(
      activeContext: context,
      selectedShipmentId: context.shipmentId,
    );
    try {
      final prefs = await SharedPreferences.getInstance();
      await prefs.setString(_contextPrefKey, context.toJsonString());
    } catch (_) {}
  }

  Future<void> clearActiveContext() async {
    state = state.copyWith(
      clearActiveContext: true,
      clearSelectedShipmentId: true,
    );
    try {
      final prefs = await SharedPreferences.getInstance();
      await prefs.remove(_contextPrefKey);
    } catch (_) {}
  }

  void toggleNavigator([bool? open]) {
    state = state.copyWith(isNavigatorOpen: open ?? !state.isNavigatorOpen);
  }

  void openNavigator() {
    state = state.copyWith(isNavigatorOpen: true);
  }

  void closeNavigator() {
    state = state.copyWith(isNavigatorOpen: false);
  }

  void selectShipment(int? shipmentId) {
    state = state.copyWith(
      selectedShipmentId: shipmentId,
      clearSelectedShipmentId: shipmentId == null,
    );
  }

  static String getStepName(int stepId, String lang) {
    final isEn = lang == 'en';
    switch (stepId) {
      case 1:
        return isEn ? 'Feasibility & Freight' : 'دراسة الجدوى والنولون';
      case 2:
        return isEn ? 'Financial Approval' : 'الموافقة المالية والتمويل';
      case 3:
        return isEn ? 'Documents & ACID' : 'استخراج الرقم التعريفي والمستندات';
      case 4:
        return isEn ? 'Freight Booking' : 'حجز الشحن والناقل';
      case 5:
        return isEn ? 'Container Allocation & CargoX' : 'تخصيص الحاويات وتجهيز الشحن';
      case 6:
        return isEn ? 'Customs Declaration 46' : 'إقرار 46 جمرك ونافذة';
      case 7:
        return isEn ? 'Clearance & Duty Payment' : 'التخليص الجمركي وسداد الرسوم';
      case 8:
        return isEn ? 'Warehouse Delivery' : 'استلام المخازن والفحص';
      case 9:
        return isEn ? 'Reconciliation' : 'التسوية المالية الشاملة';
      case 10:
        return isEn ? 'Archive & Closure' : 'إغلاق الملف والأرشفة';
      default:
        return isEn ? 'Operational Step $stepId' : 'المرحلة التشغيلية $stepId';
    }
  }

  Future<void> setActiveStep({
    required int shipmentId,
    required String shipmentName,
    required String clientName,
    required String fileCode,
    required int stepId,
    String? screenReference,
  }) async {
    final newContext = ActiveShipmentContext(
      shipmentId: shipmentId,
      shipmentName: shipmentName,
      clientName: clientName,
      fileCode: fileCode,
      stepId: stepId,
      stepNameAr: getStepName(stepId, 'ar'),
      stepNameEn: getStepName(stepId, 'en'),
      screenReference: screenReference,
      setAt: DateTime.now(),
    );
    await setActiveContext(newContext);
  }

  void setLanguage(String lang) {
    if (lang != 'ar' && lang != 'en') return;
    state = state.copyWith(activeLanguage: lang);
  }

  void togglePanel() {
    final nextOpen = !state.isPanelOpen;
    state = state.copyWith(isPanelOpen: nextOpen);
    if (nextOpen) {
      ensureInitialized();
    }
  }

  void openPanel() {
    state = state.copyWith(isPanelOpen: true);
    ensureInitialized();
  }

  void closePanel() {
    state = state.copyWith(isPanelOpen: false);
  }

  void dismissGreeting() {
    if (!state.isGreetingDismissed) {
      state = state.copyWith(isGreetingDismissed: true);
    }
  }

  void updateScreenContext(String screenName) {
    state = state.copyWith(currentScreenContext: screenName);
  }

  void clearChat() {
    _sessionId = null;
    state = state.copyWith(
      messages: [
        ChatMessage(
          id: 'welcome_reset',
          text: 'تم مسح المحادثة. كيف أقدر أساعدك؟',
          sender: MessageSender.assistant,
          timestamp: DateTime.now(),
        ),
      ],
    );
  }

  String _buildLiveDatabaseContext({bool isArabic = true}) {
    final buffer = StringBuffer();

    // 1. Smart Tasks (المهام التشغيلية وأولويات الشحنات وفقاً للمواصفة القياسية الموحدة)
    try {
      final taskList = ref.read(smartTasksProvider).tasks;
      final files = ref.read(importFilesProvider).value ?? [];
      final filesById = {for (final f in files) f.importFileId: f};

      if (taskList.isNotEmpty) {
        final pendingTasks = taskList.where((t) => t.status != 'Completed' && t.status != 'Cancelled').toList();
        buffer.writeln(isArabic
            ? '=== قوائم المهام التشغيلية المنسقة للشحنات وفقاً للمواصفة القياسية (${pendingTasks.length} مهمة معلقة) ==='
            : '=== Formatted Operational Task Lists According to Standard Specification (${pendingTasks.length} pending tasks) ===');

        final tasksByFileId = <int, List<SmartTaskModel>>{};
        final orphanTasks = <SmartTaskModel>[];

        for (final t in pendingTasks) {
          if (t.importFileId != null) {
            tasksByFileId.putIfAbsent(t.importFileId!, () => []).add(t);
          } else {
            orphanTasks.add(t);
          }
        }

        // Format each shipment's tasks using ShipmentTaskFormatter
        for (final entry in tasksByFileId.entries) {
          final file = filesById[entry.key];
          final sName = file?.displayName ?? (isArabic ? 'شحنة استيراد' : 'Import Shipment');
          final cName = file?.companyName ?? (isArabic ? 'الشركة' : 'Company');
          final fCode = file?.importFileCode ?? 'IMP-${entry.key}';
          final completed = file != null ? (file.progressPercent / 10).round().clamp(0, 10) : 0;
          const total = 10;

          final formattedBlock = ShipmentTaskFormatter.formatTaskList(
            shipmentName: sName,
            clientName: cName,
            fileCode: fCode,
            completedSteps: completed,
            totalSteps: total,
            tasks: entry.value,
            isArabic: isArabic,
          );
          buffer.writeln(isArabic
              ? '\n[قالب مهام الشحنة $fCode المنسق]:\n$formattedBlock\n'
              : '\n[Formatted Task Block for Shipment $fCode]:\n$formattedBlock\n');
        }

        if (orphanTasks.isNotEmpty) {
          buffer.writeln(isArabic ? '\n[مهام عامة غير مرتبطة بملف شحنة]:' : '\n[General Tasks Not Linked to File]:');
          for (final t in orphanTasks) {
            final icon = ShipmentTaskFormatter.getPriorityIcon(t.priority);
            buffer.writeln('$icon ${t.title} (${isArabic ? "الاستحقاق: " : "Due: "}${t.dueDate ?? (isArabic ? "اليوم" : "Today")})');
          }
        }
      }
    } catch (_) {}

    try {
      final pos = ref.read(purchaseOrdersProvider).purchaseOrders;
      if (pos.isNotEmpty) {
        buffer.writeln(isArabic
            ? '\n=== أوامر الشراء المسجلة حالياً في النظام (${pos.length} أمر شراء) ==='
            : '\n=== Registered Purchase Orders in System (${pos.length} POs) ===');
        for (final p in pos.take(20)) {
          final refName = p.displayName;
          final poCode = p.poNumber;
          final supp = p.supplierName ?? '-';
          final comp = p.companyName ?? '-';
          final amt = '${p.currencyCode ?? "USD"} ${p.totalAmountFob.toStringAsFixed(2)}';
          final file = p.importFileCode ?? (p.importFileId != null ? 'IMP-${p.importFileId}' : '-');
          final st = p.status;
          final cbm = '${p.totalCbm.toStringAsFixed(3)} m³';
          final wt = '${p.totalGrossWeightKg.toStringAsFixed(0)} kg';
          final pi = p.proformaInvoiceNumber ?? '-';
          if (isArabic) {
            buffer.writeln('- أمر الشراء: "$refName" (كود السيستم: $poCode) | الفاتورة المبدئية: $pi | المورد: $supp | المستورد: $comp | القيمة: $amt | الحجم والوزن: $cbm / $wt | الحالة: $st | ملف الشحنة: $file');
          } else {
            buffer.writeln('- PO: "$refName" (Code: $poCode) | PI: $pi | Supplier: $supp | Importer: $comp | Value: $amt | CBM/Weight: $cbm / $wt | Status: $st | Shipment File: $file');
          }
        }
      }
    } catch (_) {}

    try {
      final files = ref.read(importFilesProvider).value ?? [];
      if (files.isNotEmpty) {
        buffer.writeln(isArabic
            ? '\n=== ملفات الشحنات والاستيراد الحالية (${files.length} ملف) ==='
            : '\n=== Current Import Shipment Files (${files.length} Files) ===');
        for (final f in files.take(20)) {
          final fName = f.displayName;
          final fCode = f.importFileCode;
          final po = f.poNumber ?? '-';
          final pi = f.piNumber ?? '-';
          final supp = f.supplierName;
          final comp = f.companyName;
          final stage = f.currentStage;
          final acid = f.acidNumber ?? (isArabic ? 'غير مسجل بعد' : 'Not registered yet');
          final eta = f.requiredEta ?? '-';
          final pol = f.portOfLoading ?? '-';
          final pod = f.portOfDischarge ?? '-';
          final mode = f.shipmentMode;
          final nextAction = f.nextAction.isNotEmpty ? f.nextAction : (isArabic ? 'متابعة دورية' : 'Routine follow-up');
          if (isArabic) {
            buffer.writeln('- ملف شحنة: "$fName" (كود: $fCode) | أمر الشراء: $po | الفاتورة: $pi | المورد: $supp | المستورد: $comp | المرحلة: $stage | الإجراء المطلوب القادم: "$nextAction" | ACID: $acid | الشحن: $mode من $pol إلى $pod | الوصول المتوقع: $eta');
          } else {
            buffer.writeln('- Shipment: "$fName" (File: $fCode) | PO: $po | PI: $pi | Supplier: $supp | Importer: $comp | Stage: $stage | Next Action: "$nextAction" | ACID: $acid | Freight: $mode from $pol to $pod | ETA: $eta');
          }
        }
      }
    } catch (_) {}

    try {
      final tracker = ref.read(acidTrackerProvider).value;
      if (tracker != null && tracker.items.isNotEmpty) {
        buffer.writeln(isArabic
            ? '\n=== متابعة أرقام ACID وصلاحياتها الجمركية ==='
            : '\n=== ACID Numbers Tracking & Validity ===');
        for (final a in tracker.items.take(15)) {
          buffer.writeln('- ACID: ${a.acidNumber} | File: ${a.importFileCode} | Supplier: ${a.supplierName} | Days Left: ${a.daysRemaining} | Status: ${a.status}');
        }
      }
    } catch (_) {}

    return buffer.toString();
  }

  Future<void> sendMessage(String text) async {
    final trimmedText = text.trim();
    if (trimmedText.isEmpty) return;

    // Dynamic per-message language detection (Rule 1 & Rule 5)
    final detectedLang = AiLanguageDetector.detectDominantLanguage(
      trimmedText,
      fallback: state.activeLanguage,
    );
    final isAr = detectedLang == 'ar';
    final lowerText = trimmedText.toLowerCase();

    // 1. Context clear command handling (Section 4.3)
    if (lowerText == 'امسح السياق' ||
        lowerText == 'clear context' ||
        lowerText == 'ابدأ شحنة جديدة' ||
        lowerText == 'new shipment') {
      await clearActiveContext();
      _addMessage(trimmedText, MessageSender.user);
      _addMessage(
        isAr
            ? 'تم مسح سياق الشحنة. يمكنك اختيار شحنة جديدة أو الاستمرار في المحادثة العامة.'
            : 'Active context cleared. You can select a new shipment or continue in general chat.',
        MessageSender.assistant,
      );
      return;
    }

    // 2. Auto-advance handling (Section 4.4)
    if ((lowerText == 'نعم' || lowerText == 'yes' || lowerText == 'انتقل للمرحلة التالية' || lowerText == 'proceed') &&
        state.hasActiveContext &&
        state.activeContext!.stepId < 10) {
      final nextStep = state.activeContext!.stepId + 1;
      final nextNameAr = getStepName(nextStep, 'ar');
      final nextNameEn = getStepName(nextStep, 'en');

      final updatedCtx = state.activeContext!.copyWith(
        stepId: nextStep,
        stepNameAr: nextNameAr,
        stepNameEn: nextNameEn,
        setAt: DateTime.now(),
      );
      await setActiveContext(updatedCtx);
      _addMessage(trimmedText, MessageSender.user);
      _addMessage(
        isAr
            ? 'تم الانتقال تلقائياً إلى المرحلة ($nextStep): $nextNameAr في سياق الشحنة النشطة.'
            : 'Successfully advanced to Phase ($nextStep): $nextNameEn for the active shipment.',
        MessageSender.assistant,
      );
      return;
    }

    // 3. Conflict resolution: Check if user text explicitly mentions a shipment (Section 4.1)
    try {
      final files = ref.read(importFilesProvider).value ?? [];
      if (files.isNotEmpty) {
        final impMatch = RegExp(r'IMP-\d{4}-\d{2,}', caseSensitive: false).firstMatch(trimmedText);
        ImportFileModel? matchedFile;

        if (impMatch != null) {
          final code = impMatch.group(0)!.toUpperCase();
          matchedFile = files.cast<ImportFileModel?>().firstWhere(
                (f) => f?.importFileCode.toUpperCase() == code,
                orElse: () => null,
              );
        }

        if (matchedFile == null) {
          for (final f in files) {
            final sName = f.displayName.trim().toLowerCase();
            if (sName.isNotEmpty && sName.length > 2 && lowerText.contains(sName)) {
              matchedFile = f;
              break;
            }
            if (f.poNumber != null && f.poNumber!.isNotEmpty && lowerText.contains(f.poNumber!.toLowerCase())) {
              matchedFile = f;
              break;
            }
          }
        }

        // Explicit mention overrides clicked context silently
        if (matchedFile != null &&
            (state.activeContext == null || state.activeContext!.shipmentId != matchedFile.importFileId)) {
          final stepId = (matchedFile.progressPercent / 10).round().clamp(1, 10);
          final newCtx = ActiveShipmentContext(
            shipmentId: matchedFile.importFileId,
            shipmentName: matchedFile.displayName,
            clientName: matchedFile.companyName,
            fileCode: matchedFile.importFileCode,
            stepId: stepId,
            stepNameAr: getStepName(stepId, 'ar'),
            stepNameEn: getStepName(stepId, 'en'),
            setAt: DateTime.now(),
          );
          await setActiveContext(newCtx);
        }
      }
    } catch (_) {}

    if (!_hasCheckedAvailability) {
      await ensureInitialized();
    } else if (!state.isAvailable) {
      await refreshAvailability();
    }

    if (!state.isAvailable) {
      _addMessage(
        isAr
            ? 'المساعد الذكي غير مهيأ على الخادم حالياً. يرجى التواصل مع مدير النظام.'
            : 'The AI assistant is not configured on the server. Please contact your system administrator.',
        MessageSender.system,
        isError: true,
      );
      return;
    }

    // Add user message & update active language immediately
    _addMessage(trimmedText, MessageSender.user);
    state = state.copyWith(isLoading: true, activeLanguage: detectedLang);

    final liveData = _buildLiveDatabaseContext(isArabic: isAr);
    final activeCtx = state.hasActiveContext ? state.activeContext : null;

    final requestBody = <String, dynamic>{
      'message': trimmedText,
      if (_sessionId != null) 'session_id': _sessionId,
      'shipment_context': {
        if (activeCtx != null) 'shipment_id': activeCtx.shipmentId,
        if (activeCtx != null) 'file_code': activeCtx.fileCode,
        if (activeCtx != null) 'shipment_name': activeCtx.shipmentName,
        if (activeCtx != null) 'client_name': activeCtx.clientName,
        if (activeCtx != null) 'step_id': activeCtx.stepId,
        if (activeCtx != null) 'step_name': activeCtx.stepNameEn,
        if (activeCtx != null) 'screen_reference': activeCtx.screenReference,
        'live_data': liveData,
        'screen_context': state.currentScreenContext,
        'language': detectedLang,
      },
    };

    bool didPerformWrite = false;
    try {
      var result = await _postChat(requestBody);

      // ── Agent Execution Multi-Turn Loop (Zero-Hallucination & RAW Verification) ──
      int turnCount = 0;
      const maxTurns = 8;
      final executor = ref.read(aiAgentToolExecutorProvider);

      while (result.toolCalls.isNotEmpty && turnCount < maxTurns) {
        turnCount++;
        final toolResponses = <Map<String, dynamic>>[];

        for (final call in result.toolCalls) {
          if (_writeToolNames.contains(call.name)) {
            didPerformWrite = true;
          }

          final toolResult = await executor.execute(
            call.name,
            call.args,
            activeShipmentId: state.activeContext?.shipmentId,
          );
          toolResponses.add({'name': call.name, 'response': toolResult});
        }

        result = await _postChat({
          'session_id': result.sessionId,
          'tool_responses': toolResponses,
        });
      }

      // Live Auto-Refresh Riverpod State upon any write
      if (didPerformWrite) {
        ref.invalidate(importFilesProvider);
        ref.invalidate(purchaseOrdersProvider);
        ref.invalidate(smartTasksProvider);
        ref.invalidate(lifecycleBoardSummaryProvider);
        ref.invalidate(stepConfigProvider);
        try {
          ref.invalidate(acidTrackerProvider);
        } catch (_) {}
      }

      final reply = result.reply?.trim();
      if (!mounted) return;
      state = state.copyWith(isLoading: false);
      _addMessage(
        (reply == null || reply.isEmpty) ? 'تم تنفيذ العملية بنجاح.' : reply,
        MessageSender.assistant,
      );
    } on DioException catch (e) {
      if (!mounted) return;
      state = state.copyWith(isLoading: false);
      final code = e.response?.statusCode;
      if (code == 503) {
        state = state.copyWith(isAvailable: false);
        _addMessage(
          isAr
              ? 'المساعد الذكي غير مهيأ على الخادم حالياً. يرجى التواصل مع مدير النظام.'
              : 'The AI assistant is not configured on the server. Please contact your system administrator.',
          MessageSender.assistant,
          isError: true,
        );
      } else if (code == 429) {
        _addMessage(
          isAr
              ? 'تم تجاوز الحد المسموح من طلبات المساعد الذكي. يرجى الانتظار قليلاً ثم المحاولة مرة أخرى.'
              : 'Too many AI assistant requests. Please wait a moment and try again.',
          MessageSender.assistant,
          isError: true,
        );
      } else {
        _addMessage(
          ApiError.message(
            e,
            fallback: isAr
                ? 'تعذر الحصول على رد من المساعد الذكي. يرجى المحاولة بعد لحظات قليلة.'
                : 'Could not get a response from the AI assistant. Please try again shortly.',
          ),
          MessageSender.assistant,
          isError: true,
        );
      }
    } catch (_) {
      if (!mounted) return;
      state = state.copyWith(isLoading: false);
      _addMessage(
        isAr
            ? 'تعذر الحصول على رد من المساعد الذكي. يرجى التحقق من اتصال الخادم والمحاولة مرة أخرى.'
            : 'Could not reach the AI assistant. Please check the server connection and try again.',
        MessageSender.assistant,
        isError: true,
      );
    }
  }

  Future<_AiChatResult> _postChat(Map<String, dynamic> body) async {
    final response = await ref.read(dioProvider).post(
          ApiConstants.aiAssistantChat,
          data: body,
          options: Options(receiveTimeout: const Duration(seconds: 180)),
        );
    final data = Map<String, dynamic>.from(response.data as Map);
    final sessionId = (data['session_id'] ?? '').toString();
    if (sessionId.isNotEmpty) {
      _sessionId = sessionId;
    }
    final rawCalls = (data['tool_calls'] as List?) ?? const [];
    final calls = rawCalls
        .whereType<Map>()
        .map((c) => _AiToolCallRequest(
              name: (c['name'] ?? '').toString(),
              args: Map<String, dynamic>.from(c['args'] as Map? ?? const {}),
            ))
        .where((c) => c.name.isNotEmpty)
        .toList();
    return _AiChatResult(
      sessionId: sessionId,
      reply: data['reply']?.toString(),
      toolCalls: calls,
    );
  }

  void _addMessage(String text, MessageSender sender, {bool isError = false}) {
    final msg = ChatMessage(
      id: DateTime.now().millisecondsSinceEpoch.toString(),
      text: text,
      sender: sender,
      timestamp: DateTime.now(),
      isError: isError,
    );
    state = state.copyWith(messages: [...state.messages, msg]);
  }
}

// ─── Provider ─────────────────────────────────────────────────────────────────

final aiAssistantProvider =
    StateNotifierProvider<AiAssistantNotifier, AiAssistantState>(
  (ref) => AiAssistantNotifier(ref),
);
