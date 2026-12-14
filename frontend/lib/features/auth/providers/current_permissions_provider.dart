import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/constants/api_constants.dart';
import '../../../core/network/api_client.dart';
import 'auth_provider.dart';

/// An immutable set of permissions granted to the currently signed-in user.
///
/// If [codes] contains `'*'` or the user is an admin, all permission checks succeed.
@immutable
class PermissionSet {
  final Set<String> codes;
  final String? roleCode;

  /// Backend role codes permitted by `material_exception_authority.py` (`MANAGER_OVERRIDE_ROLE_CODES`).
  static const Set<String> materialExceptionRoleCodes = <String>{
    'ADMIN',
    'MANAGER',
    'GENERAL_MANAGER',
    'OPERATIONS_MANAGER',
  };

  const PermissionSet([Set<String>? codes, this.roleCode])
      : codes = codes ?? const <String>{};

  /// Whether the current permission set grants the specified [code].
  ///
  /// Returns `true` if the set contains `'*'` or the exact [code].
  bool can(String code) {
    if (codes.contains('*')) return true;
    return codes.contains(code);
  }

  /// Whether the permission set grants at least one of the specified [codesToCheck].
  bool canAny(Iterable<String> codesToCheck) {
    if (codes.contains('*')) return true;
    return codesToCheck.any(codes.contains);
  }

  /// Whether the permission set grants all of the specified [codesToCheck].
  bool canAll(Iterable<String> codesToCheck) {
    if (codes.contains('*')) return true;
    return codesToCheck.every(codes.contains);
  }

  /// Server-backed material exception authority check matching backend
  /// `validate_manager_override_authority` + `can_approve` (`import_documentation.approve`):
  /// ADMIN (or `*`) OR role in [materialExceptionRoleCodes] WITH both
  /// `smart_checklists.override` and `import_documentation.approve`.
  bool canApproveMaterialException({String? fallbackRole}) {
    final effectiveRole = (roleCode ?? fallbackRole ?? '').trim().toUpperCase();
    if (effectiveRole == 'ADMIN' || codes.contains('*')) {
      return true;
    }
    if (!materialExceptionRoleCodes.contains(effectiveRole)) {
      return false;
    }
    return canAll(const ['smart_checklists.override', 'import_documentation.approve']);
  }

  bool get isEmpty => codes.isEmpty;
  bool get isNotEmpty => codes.isNotEmpty;

  @override
  bool operator ==(Object other) {
    if (identical(this, other)) return true;
    return other is PermissionSet &&
        setEquals(other.codes, codes) &&
        other.roleCode == roleCode;
  }

  @override
  int get hashCode => Object.hash(Object.hashAll(codes), roleCode);

  @override
  String toString() => 'PermissionSet(${codes.toList()}, roleCode=$roleCode)';
}

/// Provider of the signed-in user's effective permissions.
///
/// Fetches `GET /api/v1/auth/me/permissions` and parses `effective_permissions`.
/// Returns an empty [PermissionSet] (deny by default) if not logged in, while loading, or on error.
final currentPermissionsProvider = FutureProvider<PermissionSet>((ref) async {
  final authState = ref.watch(authProvider);
  if (!authState.isAuthenticated || authState.token == null || authState.token!.isEmpty) {
    return const PermissionSet();
  }

  final dio = ref.read(dioProvider);
  final response = await dio.get(
    ApiConstants.myPermissions,
    options: Options(
      headers: {'Authorization': 'Bearer ${authState.token}'},
    ),
  );

  final data = response.data;
  if (data == null) {
    return const PermissionSet();
  }

  final Map<String, dynamic> jsonMap;
  if (data is Map<String, dynamic>) {
    jsonMap = data;
  } else if (data is Map) {
    jsonMap = Map<String, dynamic>.from(data);
  } else {
    return const PermissionSet();
  }

  final rawRole = (jsonMap['role_code'] ?? jsonMap['role'])?.toString().trim();
  final roleCode = (rawRole != null && rawRole.isNotEmpty) ? rawRole.toUpperCase() : null;

  final rawList = jsonMap['effective_permissions'];
  if (rawList is List) {
    final set = rawList
        .map((e) => e.toString().trim())
        .where((e) => e.isNotEmpty)
        .toSet();

    // If user has ADMIN role, grant wildcard '*' as well
    if (roleCode == 'ADMIN') {
      set.add('*');
    }

    return PermissionSet(set, roleCode);
  }

  return const PermissionSet();
});
