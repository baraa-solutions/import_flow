import 'dart:convert';
import 'dart:typed_data';
import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:frontend/core/network/api_client.dart' as api_client;
import 'package:frontend/core/network/dio_client.dart';
import 'package:frontend/core/providers/ai_assistant_provider.dart';
import 'package:frontend/core/providers/workspace_tabs_provider.dart';
import 'package:frontend/core/widgets/ai_assistant_panel.dart';

class _MockAiAdapter implements HttpClientAdapter {
  final ResponseBody Function(RequestOptions options) handler;

  _MockAiAdapter(this.handler);

  @override
  Future<ResponseBody> fetch(
    RequestOptions options,
    Stream<Uint8List>? requestStream,
    Future<void>? cancelFuture,
  ) async {
    return handler(options);
  }

  @override
  void close({bool force = false}) {}
}

Dio _mockAiDio({
  bool configured = true,
  String reply = 'تمت المراجعة بنجاح.',
  List<RequestOptions>? recordedRequests,
}) {
  final dio = Dio(BaseOptions(baseUrl: 'http://127.0.0.1:28080/api/v1'));
  dio.httpClientAdapter = _MockAiAdapter((options) {
    recordedRequests?.add(options);
    if (options.path.endsWith('/ai-assistant/status')) {
      return ResponseBody.fromString(
        jsonEncode({
          'configured': configured,
          'default_model': 'gemini-flash-latest',
          'supported_models': AiAssistantNotifier.kSupportedModels,
        }),
        200,
        headers: {
          Headers.contentTypeHeader: [Headers.jsonContentType],
        },
      );
    }
    if (options.path.endsWith('/ai-assistant/chat')) {
      return ResponseBody.fromString(
        jsonEncode({
          'session_id': 'sess_12345678',
          'reply': reply,
          'tool_calls': <dynamic>[],
          'model': 'gemini-flash-latest',
          'did_perform_write': false,
        }),
        200,
        headers: {
          Headers.contentTypeHeader: [Headers.jsonContentType],
        },
      );
    }
    return ResponseBody.fromString(
      '[]',
      200,
      headers: {
        Headers.contentTypeHeader: [Headers.jsonContentType],
      },
    );
  });
  return dio;
}

List<Override> _dioOverrides(Dio dio) => [
      api_client.dioProvider.overrideWithValue(dio),
      dioProvider.overrideWithValue(dio),
    ];

void main() {
  setUp(() {
    TestWidgetsFlutterBinding.ensureInitialized();
    SharedPreferences.setMockInitialValues({});
  });

  group('AI Assistant & Multi-Screen Workspace Tests', () {
    test('WorkspaceTabsNotifier enforces max 10 tabs limit', () {
      final container = ProviderContainer();
      addTearDown(container.dispose);

      final notifier = container.read(workspaceTabsProvider.notifier);

      // Open 12 tabs
      for (int i = 1; i <= 12; i++) {
        notifier.openTab(
          id: 'tab_$i',
          title: 'شاشة $i',
          icon: Icons.tab,
          routeIndex: i,
        );
      }

      final state = container.read(workspaceTabsProvider);
      // Must not exceed maxTabs (10)
      expect(state.tabs.length, lessThanOrEqualTo(10));
      // Unclosable dashboard tab is preserved
      expect(state.tabs.any((t) => t.id == 'dashboard'), isTrue);
      // Active tab is the latest opened tab
      expect(state.activeTabId, 'tab_12');
    });

    test('ChatMessage model creates correct messages', () {
      final msg = ChatMessage(
        id: 'msg_1',
        text: 'كيف يتم حساب الضرائب الجمركية؟',
        sender: MessageSender.user,
        timestamp: DateTime.now(),
      );

      expect(msg.id, 'msg_1');
      expect(msg.text, 'كيف يتم حساب الضرائب الجمركية؟');
      expect(msg.sender, MessageSender.user);
      expect(msg.isError, isFalse);
    });

    test('AiAssistantState initial state and context update', () async {
      final container = ProviderContainer(
        overrides: _dioOverrides(_mockAiDio()),
      );
      addTearDown(container.dispose);

      final state = container.read(aiAssistantProvider);
      expect(state.isPanelOpen, isFalse);
      expect(state.isLoading, isFalse);

      final notifier = container.read(aiAssistantProvider.notifier);
      notifier.updateScreenContext('مرحلة 1: دراسات الشحن');

      final updated = container.read(aiAssistantProvider);
      expect(updated.currentScreenContext, 'مرحلة 1: دراسات الشحن');

      notifier.togglePanel();
      expect(container.read(aiAssistantProvider).isPanelOpen, isTrue);

      notifier.togglePanel();
      expect(container.read(aiAssistantProvider).isPanelOpen, isFalse);
      await Future<void>.delayed(const Duration(milliseconds: 20));
    });

    test('AiAssistantNotifier defers status check until first use and chats via backend endpoint', () async {
      final recorded = <RequestOptions>[];
      final container = ProviderContainer(
        overrides: _dioOverrides(
          _mockAiDio(
            configured: true,
            reply: 'تم التحقق من الشحنة بنجاح.',
            recordedRequests: recorded,
          ),
        ),
      );
      addTearDown(container.dispose);

      final notifier = container.read(aiAssistantProvider.notifier);
      // Reading the notifier alone must not fire an eager network check (avoids stray header timers).
      expect(recorded, isEmpty);
      expect(container.read(aiAssistantProvider).isCheckingAvailability, isFalse);

      await notifier.ensureInitialized();

      final state = container.read(aiAssistantProvider);
      expect(state.isAvailable, isTrue);
      expect(state.isCheckingAvailability, isFalse);
      expect(state.messages.isNotEmpty, isTrue);
      expect(state.messages.first.id, 'welcome');

      await notifier.sendMessage('ما حالة الشحنة؟');
      final afterSend = container.read(aiAssistantProvider);
      expect(afterSend.messages.last.text, 'تم التحقق من الشحنة بنجاح.');
      expect(recorded.any((r) => r.path.endsWith('/ai-assistant/status')), isTrue);
      expect(recorded.any((r) => r.path.endsWith('/ai-assistant/chat')), isTrue);
    });

    test('AiAssistantNotifier marks unavailable when server reports configured=false', () async {
      final container = ProviderContainer(
        overrides: _dioOverrides(_mockAiDio(configured: false)),
      );
      addTearDown(container.dispose);

      final notifier = container.read(aiAssistantProvider.notifier);
      await notifier.ensureInitialized();

      final state = container.read(aiAssistantProvider);
      expect(state.isAvailable, isFalse);
      expect(state.isCheckingAvailability, isFalse);
    });

    test('AiAssistantNotifier maintains robust fallback models chain against 503 high demand', () {
      expect(AiAssistantNotifier.kSupportedModels, contains('gemini-flash-latest'));
      expect(AiAssistantNotifier.kSupportedModels, contains('gemini-3.6-flash'));
      expect(AiAssistantNotifier.kSupportedModels, contains('gemini-3.7-flash'));
      expect(AiAssistantNotifier.kSupportedModels, contains('gemini-3.1-flash-lite'));
      // First model should be gemini-flash-latest for best load balancing
      expect(AiAssistantNotifier.kSupportedModels.first, equals('gemini-flash-latest'));
    });

    testWidgets('AiAssistantOverlay renders floating button and greeting bubble', (tester) async {
      final container = ProviderContainer(
        overrides: _dioOverrides(_mockAiDio(configured: true)),
      );
      addTearDown(container.dispose);

      await tester.pumpWidget(
        UncontrolledProviderScope(
          container: container,
          child: const MaterialApp(
            home: Scaffold(
              body: Stack(
                children: [
                  Center(child: Text('Main Screen Content')),
                  AiAssistantOverlay(showFloatingLauncher: true),
                ],
              ),
            ),
          ),
        ),
      );

      await tester.pumpAndSettle();

      // Verify the greeting card matching user screenshot is rendered (Arabic by default)
      expect(find.text('مرحباً'), findsOneWidget);
      expect(find.textContaining('هنا للمساعدة'), findsOneWidget);
      expect(find.text('مساعد الاستيراد متصل'), findsOneWidget);

      // Verify floating button is rendered with chat icon
      expect(find.byIcon(Icons.chat_bubble_outline_rounded), findsOneWidget);

      // Tap floating button to open chat panel
      await tester.tap(find.byIcon(Icons.chat_bubble_outline_rounded));
      await tester.pumpAndSettle();

      // Chat panel should now be open
      expect(container.read(aiAssistantProvider).isPanelOpen, isTrue);
      expect(find.text('مساعد الاستيراد الذكي'), findsOneWidget);
      expect(find.byIcon(Icons.close_rounded), findsWidgets);

      // Switch language to English via toggle pill
      await tester.tap(find.text('EN'));
      await tester.pumpAndSettle();
      expect(container.read(aiAssistantProvider).isEnglish, isTrue);
      expect(find.text('Smart Import Assistant'), findsOneWidget);
    });

    testWidgets('AiAssistantDockedPanel shows server unavailable message without API key input', (tester) async {
      tester.view.physicalSize = const Size(1400, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      final container = ProviderContainer(
        overrides: _dioOverrides(_mockAiDio(configured: false)),
      );
      addTearDown(container.dispose);

      await tester.pumpWidget(
        UncontrolledProviderScope(
          container: container,
          child: const MaterialApp(
            home: Scaffold(
              body: Row(
                children: [
                  Expanded(child: Center(child: Text('Main Content'))),
                  AiAssistantDockedPanel(),
                ],
              ),
            ),
          ),
        ),
      );

      await tester.pumpAndSettle();

      expect(find.text('المساعد الذكي غير مهيأ على الخادم'), findsOneWidget);
      expect(find.byIcon(Icons.key_outlined), findsNothing);
      expect(find.byIcon(Icons.key_rounded), findsNothing);
    });
  });
}
