import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';

/// Ratchet guard for hardcoded colors (`Color(0x...)`, `Colors.*`) and emojis in `lib/`.
///
/// Design tokens live in `lib/core/theme/app_theme.dart`; feature and widget code
/// must not introduce new hardcoded colors or emojis beyond the per-file baseline
/// stored in `test/visual_tokens_ratchet_baseline.json`.
///
/// Fails immediately if ANY file exceeds its baseline for `hex`, `colors`, or `emoji`
/// (and any new file defaults to 0/0/0).
///
/// Regenerate after an intentional cleanup or owner-approved baseline update:
///   UPDATE_VISUAL_RATCHET_BASELINE=1 flutter test --no-pub test/visual_tokens_ratchet_guard_test.dart
const _baselinePath = 'test/visual_tokens_ratchet_baseline.json';
const _excludedPaths = <String>{
  'lib/core/theme/app_theme.dart',
};

final _hexColorRegex = RegExp(r'Color\s*\(\s*0x[0-9A-Fa-f]{6,8}\s*\)');
final _colorsDotRegex = RegExp(r'\bColors\.[A-Za-z_][A-Za-z0-9_]*');

// Pictographic / color emojis (excludes plain geometric/typographic glyphs).
final _emojiRegex = RegExp(
  r'(?:[\u{1F1E6}-\u{1F1FF}]{2}|[\u{1F300}-\u{1FAFF}]|[\u{2600}-\u{27BF}]|[\u{231A}-\u{23FA}]|[\u{2B05}-\u{2B55}]|[\u{203C}\u{2049}\u{24C2}\u{25AA}-\u{25FE}\u{2934}-\u{2935}\u{3030}\u{303D}\u{3297}\u{3299}])(?:\u{FE0F})?',
  unicode: true,
);

const _typographicGlyphs = <String>{
  '▾', '●', '✓', '✔', '✕', '➔', '↗', '↩', '⬅', '❯',
  '▶', '◀', '▲', '▼', '◆', '■', '□', '▪', '▫', '•',
  '◦', '→', '←', '↑', '↓', '↔', '↕', '⇒', '⇐', '≠',
  '≈', '≤', '≥', '⊘', 'ℹ', 'ℹ️', '➕',
};

String _stripComments(String source) {
  final withoutBlock = source.replaceAll(RegExp(r'/\*[\s\S]*?\*/'), '');
  return withoutBlock
      .split('\n')
      .map((l) {
        final i = l.indexOf('//');
        return i < 0 ? l : l.substring(0, i);
      })
      .join('\n');
}

Map<String, int> countVisualTokens(String source) {
  final code = _stripComments(source);
  final hexCount = _hexColorRegex.allMatches(code).length;
  final colorsCount = _colorsDotRegex.allMatches(code).length;
  var emojiCount = 0;
  for (final match in _emojiRegex.allMatches(code)) {
    final token = match.group(0) ?? '';
    final base = token.replaceAll('\uFE0F', '');
    if (token.isEmpty ||
        _typographicGlyphs.contains(token) ||
        _typographicGlyphs.contains(base)) {
      continue;
    }
    emojiCount++;
  }
  return <String, int>{
    'hex': hexCount,
    'colors': colorsCount,
    'emoji': emojiCount,
  };
}

List<String> findRatchetRegressions(
  Map<String, Map<String, int>> current,
  Map<String, Map<String, int>> baseline,
) {
  final regressions = <String>[];
  for (final entry in current.entries) {
    final allowed = baseline[entry.key] ?? const {'hex': 0, 'colors': 0, 'emoji': 0};
    for (final metric in const ['hex', 'colors', 'emoji']) {
      final actualVal = entry.value[metric] ?? 0;
      final allowedVal = allowed[metric] ?? 0;
      if (actualVal > allowedVal) {
        regressions.add('${entry.key} [$metric]: $actualVal > baseline $allowedVal');
      }
    }
  }
  return regressions;
}

Map<String, Map<String, int>> _scanLib() {
  final counts = <String, Map<String, int>>{};
  for (final entity in Directory('lib').listSync(recursive: true)) {
    if (entity is! File || !entity.path.endsWith('.dart')) continue;
    final rel = entity.path.replaceAll(r'\', '/');
    if (rel.endsWith('.g.dart') || _excludedPaths.contains(rel)) continue;
    final c = countVisualTokens(entity.readAsStringSync());
    if ((c['hex'] ?? 0) > 0 || (c['colors'] ?? 0) > 0 || (c['emoji'] ?? 0) > 0) {
      counts[rel] = c;
    }
  }
  return Map.fromEntries(counts.entries.toList()..sort((a, b) => a.key.compareTo(b.key)));
}

void main() {
  test('hardcoded colors and emojis in lib/ do not exceed per-file baseline', () {
    expect(Directory('lib').existsSync(), isTrue, reason: 'run from the frontend/ directory');
    final current = _scanLib();
    final file = File(_baselinePath);

    if (Platform.environment['UPDATE_VISUAL_RATCHET_BASELINE'] == '1') {
      file.writeAsStringSync('${const JsonEncoder.withIndent('  ').convert(current)}\n');
      return;
    }

    expect(file.existsSync(), isTrue, reason: 'Missing baseline file: $_baselinePath');
    final raw = jsonDecode(file.readAsStringSync()) as Map<String, dynamic>;
    final baseline = raw.map(
      (k, v) => MapEntry(
        k,
        (v as Map<String, dynamic>).map((mk, mv) => MapEntry(mk, mv as int)),
      ),
    );

    final regressions = findRatchetRegressions(current, baseline);
    expect(
      regressions,
      isEmpty,
      reason:
          'Visual ratchet guard failed: hardcoded Color(0x...), Colors.*, or emojis increased.\n'
          'Use AppTheme tokens and Material Icons instead:\n${regressions.join('\n')}',
    );
  });

  test('scanner detects Color(0x), Colors.*, and emojis while ignoring comments and AppTheme', () {
    const clean = '''
// Color(0xFF123456) Colors.red ⚠️
final c = AppTheme.cobalt;
const arrow = '➔';
''';
    expect(countVisualTokens(clean), {'hex': 0, 'colors': 0, 'emoji': 0});

    const dirty = '''
final a = Color(0xFF0A192F);
final b = Colors.amber;
const msg = '⚠️ تنبيه ✅';
''';
    expect(countVisualTokens(dirty), {'hex': 1, 'colors': 1, 'emoji': 2});

    final regs = findRatchetRegressions(
      {'lib/new_file.dart': {'hex': 1, 'colors': 0, 'emoji': 1}},
      {},
    );
    expect(regs, hasLength(2));
  });
}
