import 'package:flutter/material.dart';

import 'density_provider.dart';

/// Selectable visual palettes for ImportFlow ERP.
///
/// - [classic]: Legacy enterprise blue/slate palette (retained for backward
///   compatibility and existing theme tests).
/// - [beigePalette]: Owner-approved `palette_tokens` theme (warm beige light
///   mode `#F3EFE6` / `#EAE6DC` + 3-layer navy dark mode `#0A192F` / `#13233A`
///   / `#1A2F4C` + crisp `2.0px` ERP corners + WCAG AA adjustments).
enum ThemePalette {
  classic,
  beigePalette,
}

/// Bundled font families and numeric typography helpers (`OD-01`, `OFL 1.1`).
class AppTypography {
  AppTypography._();

  /// Primary UI font covering both Arabic and Latin glyphs.
  static const String uiFontFamily = 'Cairo';

  /// Monospace font for tabular numeric columns, codes, IDs, and currencies.
  static const String monoFontFamily = 'JetBrainsMono';

  /// Fallback stack when a glyph is unavailable in [uiFontFamily].
  static const List<String> fallbackFonts = [
    uiFontFamily,
    'Segoe UI',
    'Tahoma',
  ];

  /// Fallback stack for numeric/monospace text (keeps Arabic labels legible).
  static const List<String> monoFallbackFonts = [
    'Consolas',
    uiFontFamily,
    'Segoe UI',
    'Tahoma',
  ];

  /// Standard tabular-figures style using [monoFontFamily].
  static TextStyle numericStyle({
    double fontSize = 13.0,
    FontWeight fontWeight = FontWeight.w600,
    Color? color,
    double height = 1.4,
    List<FontFeature>? extraFeatures,
  }) {
    return TextStyle(
      fontFamily: monoFontFamily,
      fontFamilyFallback: monoFallbackFonts,
      fontSize: DisplayDensityMode.clampFontSize(fontSize),
      fontWeight: fontWeight,
      color: color,
      height: height,
      letterSpacing: 0,
      fontFeatures: <FontFeature>[
        const FontFeature.tabularFigures(),
        ...?extraFeatures,
      ],
    );
  }

  /// Applies [monoFontFamily] and `FontFeature.tabularFigures()` to [base].
  static TextStyle tabularNumbers(TextStyle base) {
    return base.copyWith(
      fontFamily: monoFontFamily,
      fontFamilyFallback: monoFallbackFonts,
      letterSpacing: 0,
      fontFeatures: <FontFeature>[
        ...?base.fontFeatures,
        const FontFeature.tabularFigures(),
      ],
    );
  }
}

/// Raw `palette_tokens` hex constants finalized by the owner (2026-12-31).
///
/// WCAG AA notes (verified mathematically in `wave_f1_palette_and_fonts_test.dart`):
/// - Light `warningFg` uses `#92400E` instead of `#B45309` (`6.18:1` vs `4.38:1`
///   on `#F3EFE6`).
/// - Light `textMuted` uses `#526071` instead of `#64748B` (`5.60:1` vs `4.15:1`
///   on `#F3EFE6`, `5.15:1` vs `3.82:1` on `#EAE6DC`).
/// - Dark `textMuted` uses `#8DA2BA` instead of `#64748B` (`6.71:1` / `6.03:1` /
///   `5.15:1` across all 3 dark layers vs `3.70:1` / `3.32:1` / `2.84:1`).
class PaletteTokens {
  PaletteTokens._();

  // ── Light (`palette_tokens` Beige) ────────────────────────────────────────
  static const Color lightNavBg = Color(0xFF1E293B);
  static const Color lightBrand = Color(0xFF0A192F);
  static const Color lightAccent = Color(0xFF0B68A6);
  static const Color lightCardBg = Color(0xFFFFFFFF);
  static const Color lightSurfaceSub = Color(0xFFF3EFE6);
  static const Color lightFrameBg = Color(0xFFEAE6DC);
  static const Color lightTableHeaderBg = Color(0xFFF3EFE6);
  static const Color lightTableHeaderFg = Color(0xFF1E293B);
  static const Color lightTextPrimary = Color(0xFF0F172A);
  static const Color lightTextMuted = Color(0xFF526071);
  static const Color lightHint = Color(0xFF64748B);
  static const Color lightBorder = Color(0xFFCBD5E1);
  static const Color lightBorderStrong = Color(0xFF94A3B8);

  static const Color lightSuccessBg = Color(0xFFECFDF5);
  static const Color lightSuccessFg = Color(0xFF047857);
  static const Color lightSuccessBorder = Color(0xFFA7F3D0);

  static const Color lightWarningBg = Color(0xFFFFFBEB);
  static const Color lightWarningFg = Color(0xFF92400E);
  static const Color lightWarningBorder = Color(0xFFFDE68A);

  static const Color lightDangerBg = Color(0xFFFEF2F2);
  static const Color lightDangerFg = Color(0xFFB91C1C);
  static const Color lightDangerBorder = Color(0xFFFECACA);

  static const Color lightInfoBg = Color(0xFFEFF6FF);
  static const Color lightInfoFg = Color(0xFF0B68A6);
  static const Color lightInfoBorder = Color(0xFFBFDBFE);

  // ── Dark (`palette_tokens` 3-Layer Navy) ──────────────────────────────────
  /// Layer 1: frame, navigation bar, and table header background.
  static const Color darkFrameBg = Color(0xFF0A192F);
  static const Color darkNavBg = darkFrameBg;
  static const Color darkTableHeaderBg = darkFrameBg;

  /// Layer 2: card and panel background.
  static const Color darkCardBg = Color(0xFF13233A);

  /// Layer 3: elevated surface, subtle rows, dialogs, and inputs.
  static const Color darkSurfaceSub = Color(0xFF1A2F4C);

  static const Color darkBorder = Color(0xFF1F3554);
  static const Color darkBorderStrong = Color(0xFF334E68);
  static const Color darkTextPrimary = Color(0xFFF8FAFC);
  static const Color darkTextMuted = Color(0xFF8DA2BA);
  static const Color darkAccentText = Color(0xFF38BDF8);
  static const Color darkButtonFill = Color(0xFF0B68A6);

  static const Color darkSuccessBg = Color(0xFF0B2E24);
  static const Color darkSuccessFg = Color(0xFF34D399);
  static const Color darkSuccessBorder = Color(0xFF065F46);

  static const Color darkWarningBg = Color(0xFF332409);
  static const Color darkWarningFg = Color(0xFFFBBF24);
  static const Color darkWarningBorder = Color(0xFF92400E);

  static const Color darkDangerBg = Color(0xFF361414);
  static const Color darkDangerFg = Color(0xFFF87171);
  static const Color darkDangerBorder = Color(0xFF991B1B);

  static const Color darkInfoBg = Color(0xFF0E2A44);
  static const Color darkInfoFg = Color(0xFF38BDF8);
  static const Color darkInfoBorder = Color(0xFF1E4E79);

  /// Crisp ERP corner radius for `palette_tokens`.
  static const double radius = 2.0;
}

/// ThemeExtension exposing palette- and density-aware semantic colors and
/// metrics via `context.semanticColors`.
@immutable
class AppSemanticColors extends ThemeExtension<AppSemanticColors> {
  final ThemePalette palette;
  final Brightness brightness;
  final DisplayDensityMode density;

  final Color navBg;
  final Color brand;
  final Color accent;
  final Color accentText;
  final Color buttonFill;
  final Color frameBg;
  final Color cardBg;
  final Color surfaceSub;
  final Color tableHeaderBg;
  final Color tableHeaderFg;
  final Color border;
  final Color borderStrong;
  final Color textPrimary;
  final Color textMuted;
  final Color hint;

  final Color successBg;
  final Color successFg;
  final Color successBorder;

  final Color warningBg;
  final Color warningFg;
  final Color warningBorder;

  final Color dangerBg;
  final Color dangerFg;
  final Color dangerBorder;

  final Color infoBg;
  final Color infoFg;
  final Color infoBorder;

  final double radius;
  final double radiusSm;
  final double radiusMd;
  final double radiusLg;
  final double radiusXl;

  final double rowHeight;
  final double headerHeight;
  final EdgeInsets contentPadding;

  const AppSemanticColors({
    required this.palette,
    required this.brightness,
    required this.density,
    required this.navBg,
    required this.brand,
    required this.accent,
    required this.accentText,
    required this.buttonFill,
    required this.frameBg,
    required this.cardBg,
    required this.surfaceSub,
    required this.tableHeaderBg,
    required this.tableHeaderFg,
    required this.border,
    required this.borderStrong,
    required this.textPrimary,
    required this.textMuted,
    required this.hint,
    required this.successBg,
    required this.successFg,
    required this.successBorder,
    required this.warningBg,
    required this.warningFg,
    required this.warningBorder,
    required this.dangerBg,
    required this.dangerFg,
    required this.dangerBorder,
    required this.infoBg,
    required this.infoFg,
    required this.infoBorder,
    required this.radius,
    required this.radiusSm,
    required this.radiusMd,
    required this.radiusLg,
    required this.radiusXl,
    required this.rowHeight,
    required this.headerHeight,
    required this.contentPadding,
  });

  factory AppSemanticColors.beigeLight({
    DisplayDensityMode density = DisplayDensityMode.comfortable,
  }) {
    return AppSemanticColors(
      palette: ThemePalette.beigePalette,
      brightness: Brightness.light,
      density: density,
      navBg: PaletteTokens.lightNavBg,
      brand: PaletteTokens.lightBrand,
      accent: PaletteTokens.lightAccent,
      accentText: PaletteTokens.lightAccent,
      buttonFill: PaletteTokens.lightAccent,
      frameBg: PaletteTokens.lightFrameBg,
      cardBg: PaletteTokens.lightCardBg,
      surfaceSub: PaletteTokens.lightSurfaceSub,
      tableHeaderBg: PaletteTokens.lightTableHeaderBg,
      tableHeaderFg: PaletteTokens.lightTableHeaderFg,
      border: PaletteTokens.lightBorder,
      borderStrong: PaletteTokens.lightBorderStrong,
      textPrimary: PaletteTokens.lightTextPrimary,
      textMuted: PaletteTokens.lightTextMuted,
      hint: PaletteTokens.lightHint,
      successBg: PaletteTokens.lightSuccessBg,
      successFg: PaletteTokens.lightSuccessFg,
      successBorder: PaletteTokens.lightSuccessBorder,
      warningBg: PaletteTokens.lightWarningBg,
      warningFg: PaletteTokens.lightWarningFg,
      warningBorder: PaletteTokens.lightWarningBorder,
      dangerBg: PaletteTokens.lightDangerBg,
      dangerFg: PaletteTokens.lightDangerFg,
      dangerBorder: PaletteTokens.lightDangerBorder,
      infoBg: PaletteTokens.lightInfoBg,
      infoFg: PaletteTokens.lightInfoFg,
      infoBorder: PaletteTokens.lightInfoBorder,
      radius: PaletteTokens.radius,
      radiusSm: PaletteTokens.radius,
      radiusMd: PaletteTokens.radius,
      radiusLg: PaletteTokens.radius,
      radiusXl: PaletteTokens.radius,
      rowHeight: density.rowHeight,
      headerHeight: density.headerHeight,
      contentPadding: density.contentPadding,
    );
  }

  factory AppSemanticColors.beigeDark({
    DisplayDensityMode density = DisplayDensityMode.comfortable,
  }) {
    return AppSemanticColors(
      palette: ThemePalette.beigePalette,
      brightness: Brightness.dark,
      density: density,
      navBg: PaletteTokens.darkNavBg,
      brand: PaletteTokens.darkFrameBg,
      accent: PaletteTokens.darkAccentText,
      accentText: PaletteTokens.darkAccentText,
      buttonFill: PaletteTokens.darkButtonFill,
      frameBg: PaletteTokens.darkFrameBg,
      cardBg: PaletteTokens.darkCardBg,
      surfaceSub: PaletteTokens.darkSurfaceSub,
      tableHeaderBg: PaletteTokens.darkTableHeaderBg,
      tableHeaderFg: PaletteTokens.darkTextPrimary,
      border: PaletteTokens.darkBorder,
      borderStrong: PaletteTokens.darkBorderStrong,
      textPrimary: PaletteTokens.darkTextPrimary,
      textMuted: PaletteTokens.darkTextMuted,
      hint: PaletteTokens.darkTextMuted,
      successBg: PaletteTokens.darkSuccessBg,
      successFg: PaletteTokens.darkSuccessFg,
      successBorder: PaletteTokens.darkSuccessBorder,
      warningBg: PaletteTokens.darkWarningBg,
      warningFg: PaletteTokens.darkWarningFg,
      warningBorder: PaletteTokens.darkWarningBorder,
      dangerBg: PaletteTokens.darkDangerBg,
      dangerFg: PaletteTokens.darkDangerFg,
      dangerBorder: PaletteTokens.darkDangerBorder,
      infoBg: PaletteTokens.darkInfoBg,
      infoFg: PaletteTokens.darkInfoFg,
      infoBorder: PaletteTokens.darkInfoBorder,
      radius: PaletteTokens.radius,
      radiusSm: PaletteTokens.radius,
      radiusMd: PaletteTokens.radius,
      radiusLg: PaletteTokens.radius,
      radiusXl: PaletteTokens.radius,
      rowHeight: density.rowHeight,
      headerHeight: density.headerHeight,
      contentPadding: density.contentPadding,
    );
  }

  factory AppSemanticColors.classicLight({
    DisplayDensityMode density = DisplayDensityMode.comfortable,
  }) {
    return AppSemanticColors(
      palette: ThemePalette.classic,
      brightness: Brightness.light,
      density: density,
      navBg: const Color(0xFF2C3E50),
      brand: const Color(0xFF0F386A),
      accent: const Color(0xFF3498DB),
      accentText: const Color(0xFF2357D9),
      buttonFill: const Color(0xFF2357D9),
      frameBg: const Color(0xFFECF0F1),
      cardBg: const Color(0xFFFFFFFF),
      surfaceSub: const Color(0xFFF7F9FB),
      tableHeaderBg: const Color(0xFFF1F5F9),
      tableHeaderFg: const Color(0xFF2C3E50),
      border: const Color(0xFFE2E8F0),
      borderStrong: const Color(0xFFCBD5E1),
      textPrimary: const Color(0xFF2C3E50),
      textMuted: const Color(0xFF5F6B7A),
      hint: const Color(0xFF9E9E9E),
      successBg: const Color(0xFFE8F6EE),
      successFg: const Color(0xFF187A3F),
      successBorder: const Color(0x6627AE60),
      warningBg: const Color(0xFFFDF1E4),
      warningFg: const Color(0xFFA14A08),
      warningBorder: const Color(0x66E67E22),
      dangerBg: const Color(0xFFFBEAE8),
      dangerFg: const Color(0xFFC0392B),
      dangerBorder: const Color(0x66C0392B),
      infoBg: const Color(0xFFE8F3FB),
      infoFg: const Color(0xFF2357D9),
      infoBorder: const Color(0x663498DB),
      radius: 8.0,
      radiusSm: 6.0,
      radiusMd: 8.0,
      radiusLg: 12.0,
      radiusXl: 16.0,
      rowHeight: density.rowHeight,
      headerHeight: density.headerHeight,
      contentPadding: density.contentPadding,
    );
  }

  factory AppSemanticColors.classicDark({
    DisplayDensityMode density = DisplayDensityMode.comfortable,
  }) {
    return AppSemanticColors(
      palette: ThemePalette.classic,
      brightness: Brightness.dark,
      density: density,
      navBg: const Color(0xFF141A22),
      brand: const Color(0xFF0F386A),
      accent: const Color(0xFF3498DB),
      accentText: const Color(0xFF38BDF8),
      buttonFill: const Color(0xFF2357D9),
      frameBg: const Color(0xFF182029),
      cardBg: const Color(0xFF253140),
      surfaceSub: const Color(0xFF1E2631),
      tableHeaderBg: const Color(0xFF1E2631),
      tableHeaderFg: const Color(0xFFECF0F1),
      border: const Color(0xFF334155),
      borderStrong: const Color(0xFF3E4E63),
      textPrimary: const Color(0xFFECF0F1),
      textMuted: const Color(0xFF9FB0C4),
      hint: const Color(0xFF9FB0C4),
      successBg: const Color(0xFF16352A),
      successFg: const Color(0xFF4CC38A),
      successBorder: const Color(0xFF1E6A4C),
      warningBg: const Color(0xFF3A2A18),
      warningFg: const Color(0xFFF0A050),
      warningBorder: const Color(0xFF8C5A2B),
      dangerBg: const Color(0xFF3B1F20),
      dangerFg: const Color(0xFFF1948A),
      dangerBorder: const Color(0xFF7D3436),
      infoBg: const Color(0xFF17304A),
      infoFg: const Color(0xFF38BDF8),
      infoBorder: const Color(0xFF27547E),
      radius: 8.0,
      radiusSm: 6.0,
      radiusMd: 8.0,
      radiusLg: 12.0,
      radiusXl: 16.0,
      rowHeight: density.rowHeight,
      headerHeight: density.headerHeight,
      contentPadding: density.contentPadding,
    );
  }

  factory AppSemanticColors.resolve({
    required ThemePalette palette,
    required Brightness brightness,
    DisplayDensityMode density = DisplayDensityMode.comfortable,
  }) {
    final dark = brightness == Brightness.dark;
    switch (palette) {
      case ThemePalette.beigePalette:
        return dark
            ? AppSemanticColors.beigeDark(density: density)
            : AppSemanticColors.beigeLight(density: density);
      case ThemePalette.classic:
        return dark
            ? AppSemanticColors.classicDark(density: density)
            : AppSemanticColors.classicLight(density: density);
    }
  }

  @override
  AppSemanticColors copyWith({
    ThemePalette? palette,
    Brightness? brightness,
    DisplayDensityMode? density,
    Color? navBg,
    Color? brand,
    Color? accent,
    Color? accentText,
    Color? buttonFill,
    Color? frameBg,
    Color? cardBg,
    Color? surfaceSub,
    Color? tableHeaderBg,
    Color? tableHeaderFg,
    Color? border,
    Color? borderStrong,
    Color? textPrimary,
    Color? textMuted,
    Color? hint,
    Color? successBg,
    Color? successFg,
    Color? successBorder,
    Color? warningBg,
    Color? warningFg,
    Color? warningBorder,
    Color? dangerBg,
    Color? dangerFg,
    Color? dangerBorder,
    Color? infoBg,
    Color? infoFg,
    Color? infoBorder,
    double? radius,
    double? radiusSm,
    double? radiusMd,
    double? radiusLg,
    double? radiusXl,
    double? rowHeight,
    double? headerHeight,
    EdgeInsets? contentPadding,
  }) {
    return AppSemanticColors(
      palette: palette ?? this.palette,
      brightness: brightness ?? this.brightness,
      density: density ?? this.density,
      navBg: navBg ?? this.navBg,
      brand: brand ?? this.brand,
      accent: accent ?? this.accent,
      accentText: accentText ?? this.accentText,
      buttonFill: buttonFill ?? this.buttonFill,
      frameBg: frameBg ?? this.frameBg,
      cardBg: cardBg ?? this.cardBg,
      surfaceSub: surfaceSub ?? this.surfaceSub,
      tableHeaderBg: tableHeaderBg ?? this.tableHeaderBg,
      tableHeaderFg: tableHeaderFg ?? this.tableHeaderFg,
      border: border ?? this.border,
      borderStrong: borderStrong ?? this.borderStrong,
      textPrimary: textPrimary ?? this.textPrimary,
      textMuted: textMuted ?? this.textMuted,
      hint: hint ?? this.hint,
      successBg: successBg ?? this.successBg,
      successFg: successFg ?? this.successFg,
      successBorder: successBorder ?? this.successBorder,
      warningBg: warningBg ?? this.warningBg,
      warningFg: warningFg ?? this.warningFg,
      warningBorder: warningBorder ?? this.warningBorder,
      dangerBg: dangerBg ?? this.dangerBg,
      dangerFg: dangerFg ?? this.dangerFg,
      dangerBorder: dangerBorder ?? this.dangerBorder,
      infoBg: infoBg ?? this.infoBg,
      infoFg: infoFg ?? this.infoFg,
      infoBorder: infoBorder ?? this.infoBorder,
      radius: radius ?? this.radius,
      radiusSm: radiusSm ?? this.radiusSm,
      radiusMd: radiusMd ?? this.radiusMd,
      radiusLg: radiusLg ?? this.radiusLg,
      radiusXl: radiusXl ?? this.radiusXl,
      rowHeight: rowHeight ?? this.rowHeight,
      headerHeight: headerHeight ?? this.headerHeight,
      contentPadding: contentPadding ?? this.contentPadding,
    );
  }

  @override
  AppSemanticColors lerp(ThemeExtension<AppSemanticColors>? other, double t) {
    if (other is! AppSemanticColors) return this;
    double lerpD(double a, double b) => a + (b - a) * t;
    return AppSemanticColors(
      palette: t < 0.5 ? palette : other.palette,
      brightness: t < 0.5 ? brightness : other.brightness,
      density: t < 0.5 ? density : other.density,
      navBg: Color.lerp(navBg, other.navBg, t)!,
      brand: Color.lerp(brand, other.brand, t)!,
      accent: Color.lerp(accent, other.accent, t)!,
      accentText: Color.lerp(accentText, other.accentText, t)!,
      buttonFill: Color.lerp(buttonFill, other.buttonFill, t)!,
      frameBg: Color.lerp(frameBg, other.frameBg, t)!,
      cardBg: Color.lerp(cardBg, other.cardBg, t)!,
      surfaceSub: Color.lerp(surfaceSub, other.surfaceSub, t)!,
      tableHeaderBg: Color.lerp(tableHeaderBg, other.tableHeaderBg, t)!,
      tableHeaderFg: Color.lerp(tableHeaderFg, other.tableHeaderFg, t)!,
      border: Color.lerp(border, other.border, t)!,
      borderStrong: Color.lerp(borderStrong, other.borderStrong, t)!,
      textPrimary: Color.lerp(textPrimary, other.textPrimary, t)!,
      textMuted: Color.lerp(textMuted, other.textMuted, t)!,
      hint: Color.lerp(hint, other.hint, t)!,
      successBg: Color.lerp(successBg, other.successBg, t)!,
      successFg: Color.lerp(successFg, other.successFg, t)!,
      successBorder: Color.lerp(successBorder, other.successBorder, t)!,
      warningBg: Color.lerp(warningBg, other.warningBg, t)!,
      warningFg: Color.lerp(warningFg, other.warningFg, t)!,
      warningBorder: Color.lerp(warningBorder, other.warningBorder, t)!,
      dangerBg: Color.lerp(dangerBg, other.dangerBg, t)!,
      dangerFg: Color.lerp(dangerFg, other.dangerFg, t)!,
      dangerBorder: Color.lerp(dangerBorder, other.dangerBorder, t)!,
      infoBg: Color.lerp(infoBg, other.infoBg, t)!,
      infoFg: Color.lerp(infoFg, other.infoFg, t)!,
      infoBorder: Color.lerp(infoBorder, other.infoBorder, t)!,
      radius: lerpD(radius, other.radius),
      radiusSm: lerpD(radiusSm, other.radiusSm),
      radiusMd: lerpD(radiusMd, other.radiusMd),
      radiusLg: lerpD(radiusLg, other.radiusLg),
      radiusXl: lerpD(radiusXl, other.radiusXl),
      rowHeight: lerpD(rowHeight, other.rowHeight),
      headerHeight: lerpD(headerHeight, other.headerHeight),
      contentPadding: EdgeInsets.lerp(contentPadding, other.contentPadding, t)!,
    );
  }
}

extension AppSemanticColorsContext on BuildContext {
  /// Returns the active [AppSemanticColors] extension from [ThemeData].
  AppSemanticColors get semanticColors {
    final ext = Theme.of(this).extension<AppSemanticColors>();
    if (ext != null) return ext;
    return Theme.of(this).brightness == Brightness.dark
        ? AppSemanticColors.classicDark()
        : AppSemanticColors.classicLight();
  }
}
