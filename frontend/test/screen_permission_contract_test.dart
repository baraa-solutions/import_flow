import 'dart:convert';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/features/auth/models/user_model.dart';
import 'package:frontend/features/auth/providers/auth_provider.dart';
import 'package:frontend/features/auth/providers/current_permissions_provider.dart';
import 'package:frontend/features/home/widgets/home_sidebar_nav_list.dart';

class _FakeAuthNotifier extends StateNotifier<AuthState> implements AuthNotifier {
  _FakeAuthNotifier(super.state);

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

UserModel _makeUser(String role) => UserModel(
      userId: 100,
      username: 'contract_user',
      email: 'contract@sorour.test',
      fullName: 'Contract User',
      role: role,
      isActive: true,
    );

Map<String, dynamic> _loadContract() {
  final candidates = [
    File('../docs/screen_permission_map.json'),
    File('docs/screen_permission_map.json'),
  ];
  for (final file in candidates) {
    if (file.existsSync()) {
      return jsonDecode(file.readAsStringSync()) as Map<String, dynamic>;
    }
  }
  throw StateError('Could not locate docs/screen_permission_map.json from ${Directory.current.path}');
}

File _findNavListFile() {
  final candidates = [
    File('lib/features/home/widgets/home_sidebar_nav_list.dart'),
    File('frontend/lib/features/home/widgets/home_sidebar_nav_list.dart'),
  ];
  for (final file in candidates) {
    if (file.existsSync()) return file;
  }
  throw StateError('Could not locate home_sidebar_nav_list.dart');
}

void main() {
  testWidgets('Every mapped screen allows primary backend permission and avoids wider-than-backend rules',
      (WidgetTester tester) async {
    final contract = _loadContract();
    final screens = contract['screens'] as Map<String, dynamic>;

    // Parse _kScreenAccessRules anyOf permissions from source to verify no rule grants extra unbacked perms.
    final navSource = _findNavListFile().readAsStringSync();
    final mapMatch = RegExp(
      r'const Map<int, _ScreenAccessRule> _kScreenAccessRules = \{(.*?)\n\};',
      dotAll: true,
    ).firstMatch(navSource);
    expect(mapMatch, isNotNull);

    final ruleEntryMatches = RegExp(
      r'(\d+):\s*_ScreenAccessRule\((.*?)\),',
      dotAll: true,
    ).allMatches(mapMatch!.group(1)!);

    final parsedAnyOf = <int, List<String>>{};
    for (final m in ruleEntryMatches) {
      final idx = int.parse(m.group(1)!);
      final argsText = m.group(2)!;
      final perms = RegExp(r"'([^']+)'")
          .allMatches(argsText)
          .map((pm) => pm.group(1)!)
          .toList();
      parsedAnyOf[idx] = perms;
    }
    expect(parsedAnyOf.length, screens.length);

    // 1. With empty permissions, all 68 screens must be denied.
    final emptyUser = _makeUser('LOGISTICS_OPERATOR');
    final emptyResults = <int, bool>{};
    await tester.pumpWidget(
      ProviderScope(
        key: const ValueKey('empty_perms'),
        overrides: [
          authProvider.overrideWith((ref) => _FakeAuthNotifier(AuthState(user: emptyUser, token: 'test-token', isAuthenticated: true))),
          currentPermissionsProvider.overrideWith((ref) async => const PermissionSet({})),
        ],
        child: MaterialApp(
          home: Consumer(
            builder: (context, ref, _) {
              for (final key in screens.keys) {
                final idx = int.parse(key);
                emptyResults[idx] = HomeSidebarNavList.canAccessScreenForUser(ref, emptyUser, idx);
              }
              return const SizedBox.shrink();
            },
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
    for (final key in screens.keys) {
      final idx = int.parse(key);
      expect(
        emptyResults[idx],
        isFalse,
        reason: 'Screen $idx should be denied with empty PermissionSet',
      );
    }

    // 2. For every permission-gated screen, owning ONLY primary_permission must allow access
    //    and _kScreenAccessRules.anyOf must not exceed backend accepted_permissions.
    for (final entry in screens.entries) {
      final idx = int.parse(entry.key);
      final data = entry.value as Map<String, dynamic>;
      final primaryPerm = data['primary_permission'] as String?;
      final accepted = List<String>.from(data['accepted_permissions'] as List);
      final authOnly = data['auth_only'] as bool;
      final accessMode = data['access_mode'] as String?;

      if (!authOnly && accessMode == null) {
        final rulePerms = parsedAnyOf[idx] ?? const [];
        expect(rulePerms, isNotEmpty, reason: 'Screen $idx rule should list backend permissions');
        for (final p in rulePerms) {
          expect(
            accepted,
            contains(p),
            reason: 'Screen $idx (_kScreenAccessRules) is wider than backend: $p not in $accepted',
          );
        }
      }

      if (accessMode == null && primaryPerm != null) {
        bool? allowed;
        await tester.pumpWidget(
          ProviderScope(
            key: ValueKey('perm_$idx'),
            overrides: [
              authProvider.overrideWith((ref) => _FakeAuthNotifier(AuthState(user: _makeUser('LOGISTICS_OPERATOR'), token: 'test-token', isAuthenticated: true))),
              currentPermissionsProvider.overrideWith((ref) async => PermissionSet({primaryPerm})),
            ],
            child: MaterialApp(
              home: Consumer(
                builder: (context, ref, _) {
                  allowed = HomeSidebarNavList.canAccessScreenForUser(
                    ref,
                    _makeUser('LOGISTICS_OPERATOR'),
                    idx,
                  );
                  return const SizedBox.shrink();
                },
              ),
            ),
          ),
        );
        await tester.pumpAndSettle();
        expect(
          allowed,
          isTrue,
          reason: 'Screen $idx must be accessible when holding primary backend permission $primaryPerm',
        );
      }
    }

    // 3. Verify restricted screens 59, 66, 67, 69 stay restricted.
    // Screen 69 requires `audit_logs.view` (granted to ADMIN, GENERAL_MANAGER, AUDITOR_VIEWER).
    bool op59 = true, op66 = true, op67 = true, op69 = true;
    await tester.pumpWidget(
      ProviderScope(
        key: const ValueKey('restricted_op'),
        overrides: [
          authProvider.overrideWith((ref) => _FakeAuthNotifier(AuthState(user: _makeUser('LOGISTICS_OPERATOR'), token: 'test-token', isAuthenticated: true))),
          currentPermissionsProvider.overrideWith(
            (ref) async => const PermissionSet({'users.view', 'users.manage', 'reports.view'}),
          ),
        ],
        child: MaterialApp(
          home: Consumer(
            builder: (context, ref, _) {
              final op = _makeUser('LOGISTICS_OPERATOR');
              op59 = HomeSidebarNavList.canAccessScreenForUser(ref, op, 59);
              op66 = HomeSidebarNavList.canAccessScreenForUser(ref, op, 66);
              op67 = HomeSidebarNavList.canAccessScreenForUser(ref, op, 67);
              op69 = HomeSidebarNavList.canAccessScreenForUser(ref, op, 69);
              return const SizedBox.shrink();
            },
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(op59, isFalse);
    expect(op66, isFalse);
    expect(op67, isFalse);
    expect(op69, isFalse);

    bool gm59 = true, gm66 = false, gm67 = false, gm69 = false;
    await tester.pumpWidget(
      ProviderScope(
        key: const ValueKey('restricted_gm'),
        overrides: [
          authProvider.overrideWith((ref) => _FakeAuthNotifier(AuthState(user: _makeUser('GENERAL_MANAGER'), token: 'test-token', isAuthenticated: true))),
          currentPermissionsProvider.overrideWith(
            (ref) async => const PermissionSet({'users.view', 'users.manage', 'reports.view', 'audit_logs.view'}),
          ),
        ],
        child: MaterialApp(
          home: Consumer(
            builder: (context, ref, _) {
              final gm = _makeUser('GENERAL_MANAGER');
              gm59 = HomeSidebarNavList.canAccessScreenForUser(ref, gm, 59);
              gm66 = HomeSidebarNavList.canAccessScreenForUser(ref, gm, 66);
              gm67 = HomeSidebarNavList.canAccessScreenForUser(ref, gm, 67);
              gm69 = HomeSidebarNavList.canAccessScreenForUser(ref, gm, 69);
              return const SizedBox.shrink();
            },
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(gm59, isFalse);
    expect(gm66, isTrue);
    expect(gm67, isTrue);
    expect(gm69, isTrue);
  });
}
