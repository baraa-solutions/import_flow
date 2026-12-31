import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import 'app_semantic_colors.dart';

/// Persisted theme mode state for Sorour Logistics / ImportFlow ERP.
/// Saved to secure storage so preference survives app restarts.
///
/// Usage:
///   ref.read(themeModeProvider.notifier).toggleTheme();
///   ref.read(themeModeProvider.notifier).setThemeMode(ThemeMode.dark);
final themeModeProvider =
    StateNotifierProvider<ThemeModeNotifier, ThemeMode>((ref) => ThemeModeNotifier());

/// Persisted palette selection (`beigePalette` / `classic`).
/// Defaults to [ThemePalette.beigePalette] (owner-approved Wave F palette).
final themePaletteProvider =
    StateNotifierProvider<ThemePaletteNotifier, ThemePalette>(
        (ref) => ThemePaletteNotifier());

class ThemeModeNotifier extends StateNotifier<ThemeMode> {
  static const _storageKey = 'importflow_theme_mode';
  static const _storage = FlutterSecureStorage();

  ThemeModeNotifier() : super(ThemeMode.light) {
    _loadSavedThemeMode();
  }

  Future<void> _loadSavedThemeMode() async {
    try {
      final saved = await _storage.read(key: _storageKey);
      if (saved == 'dark') {
        state = ThemeMode.dark;
      } else if (saved == 'light') {
        state = ThemeMode.light;
      } else if (saved == 'system') {
        state = ThemeMode.system;
      }
    } catch (_) {
      // fallback to light
    }
  }

  /// Toggle between Light and Dark mode.
  Future<void> toggleTheme() async {
    final next = state == ThemeMode.dark ? ThemeMode.light : ThemeMode.dark;
    state = next;
    try {
      final modeStr = next == ThemeMode.dark ? 'dark' : 'light';
      await _storage.write(key: _storageKey, value: modeStr);
    } catch (_) {}
  }

  /// Set a specific theme mode (light, dark, system).
  Future<void> setThemeMode(ThemeMode mode) async {
    state = mode;
    try {
      final modeStr = mode == ThemeMode.dark
          ? 'dark'
          : (mode == ThemeMode.system ? 'system' : 'light');
      await _storage.write(key: _storageKey, value: modeStr);
    } catch (_) {}
  }

  bool get isDarkMode => state == ThemeMode.dark;
}

class ThemePaletteNotifier extends StateNotifier<ThemePalette> {
  static const _storageKey = 'importflow_theme_palette';
  static const _storage = FlutterSecureStorage();
  bool _hasExplicitWrite = false;

  ThemePaletteNotifier() : super(ThemePalette.beigePalette) {
    _loadSavedPalette();
  }

  Future<void> _loadSavedPalette() async {
    try {
      final saved = await _storage.read(key: _storageKey);
      if (!mounted || _hasExplicitWrite) return;
      if (saved == ThemePalette.classic.name) {
        state = ThemePalette.classic;
      } else if (saved == ThemePalette.beigePalette.name) {
        state = ThemePalette.beigePalette;
      }
    } catch (_) {
      // fallback to default beigePalette
    }
  }

  Future<void> setPalette(ThemePalette palette) async {
    _hasExplicitWrite = true;
    state = palette;
    try {
      await _storage.write(key: _storageKey, value: palette.name);
    } catch (_) {}
  }

  Future<void> togglePalette() async {
    final next = state == ThemePalette.beigePalette
        ? ThemePalette.classic
        : ThemePalette.beigePalette;
    await setPalette(next);
  }

  bool get isBeigePalette => state == ThemePalette.beigePalette;
}
