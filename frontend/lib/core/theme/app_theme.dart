import 'package:flutter/material.dart';

import 'app_semantic_colors.dart';
import 'density_provider.dart';

export 'app_semantic_colors.dart';

class AppTheme {
  // ── Responsive Breakpoints (Logical Pixels) ──────────────────────────────
  static const double desktopBreakpoint = 1200.0; // Desktop threshold (>= 1200px)
  static const double tabletBreakpoint = 768.0;   // Tablet threshold (768px - 1199px)
  static const double mobileBreakpoint = 0.0;     // Mobile threshold (< 768px)

  static const double breakpointSm = 600.0;   // Mobile / compact
  static const double breakpointMd = 900.0;   // Tablet / compact desktop
  static const double breakpointLg = 1200.0;  // Standard desktop
  static const double breakpointXl = 1600.0;  // Wide / ultrawide desktop

  /// Check whether the current context viewport is Desktop (>= 1200px).
  static bool isDesktop(BuildContext context) =>
      MediaQuery.sizeOf(context).width >= desktopBreakpoint;

  /// Check whether the current context viewport is Tablet (768px - 1199px).
  static bool isTablet(BuildContext context) {
    final w = MediaQuery.sizeOf(context).width;
    return w >= tabletBreakpoint && w < desktopBreakpoint;
  }

  /// Check whether the current context viewport is Mobile (< 768px).
  static bool isMobile(BuildContext context) =>
      MediaQuery.sizeOf(context).width < tabletBreakpoint;

  /// Width-based viewport helpers for LayoutBuilder constraints.
  static bool isDesktopWidth(double width) => width >= desktopBreakpoint;
  static bool isTabletWidth(double width) => width >= tabletBreakpoint && width < desktopBreakpoint;
  static bool isMobileWidth(double width) => width < tabletBreakpoint;

  /// Width threshold below which horizontal tabs convert to vertical sidebar.
  static const double tabBarSidebarThreshold = 800.0;

  /// Width threshold below which vertical sidebar converts to mobile dropdown/drawer.
  static const double tabBarDropdownThreshold = 550.0;

  /// Tab count at or above which vertical sidebar is preferred automatically.
  static const int tabCountSidebarThreshold = 4;

  // ── Sorour Official Brand Palette Tokens (Extracted from Brand Logo) ──────
  static const Color sorourNavy = Color(0xFF0F386A);      // Primary Dark Navy (Logotype & Official Reports)
  static const Color sorourDeepBlue = Color(0xFF074E8C);  // Deep Ocean Blue (Vessels & Maritime Accents)
  static const Color sorourCobalt = Color(0xFF0B68A6);    // Sorour Primary Brand Blue (Interface & Actions)
  static const Color sorourSky = Color(0xFF077DBE);       // Vibrant Sky Blue (Air Freight & Highlights)
  static const Color sorourIceBlue = Color(0xFF88B6D2);   // Ice Accent / Borders / Muted Accents
  static const Color sorourWatermarkTint = Color(0xFF3A5A80); // Neutral Monochrome Watermark Overlay
  static const Color sorourSurfaceTint = Color(0xFFF0F5FA);// Brand Subtle Surface Tint

  // ── Flat Color Palette ────────────────────────────────────────────────────
  static const Color charcoal = Color(0xFF2C3E50);
  static const Color cobalt = Color(0xFF3498DB);
  static const Color emerald = Color(0xFF27AE60);
  static const Color orange = Color(0xFFE67E22);
  static const Color crimson = Color(0xFFC0392B);
  static const Color cloudWhite = Color(0xFFECF0F1);
  static const Color transitPurple = Color(0xFF6366F1);


  // Flat Palette Aliases
  static const Color flatCharcoal = charcoal;
  static const Color flatCobalt = cobalt;
  static const Color flatEmerald = emerald;
  static const Color flatOrange = orange;
  static const Color flatCrimson = crimson;
  static const Color flatCloudWhite = cloudWhite;

  // ── Opacity Color Constants ───────────────────────────────────────────────
  // Pre-computed to avoid withOpacity() allocations on every build.
  static const Color cobaltLight = Color(0x143498DB);   // cobalt ~8%
  static const Color cobaltMedium = Color(0x263498DB);  // cobalt ~15%
  static const Color cobaltBorder = Color(0x663498DB);  // cobalt ~40%
  static const Color emeraldLight = Color(0x2E27AE60);  // emerald ~18%
  static const Color emeraldBorder = Color(0x6627AE60); // emerald ~40%
  static const Color orangeLight = Color(0x1AE67E22);   // orange ~10%
  static const Color crimsonLight = Color(0x14C0392B);  // crimson ~8%
  static const Color crimsonBorder = Color(0x66C0392B); // crimson ~40%
  static const Color charcoalSurface = Color(0x0A2C3E50); // charcoal ~4%

  // ── Dark Theme Color Constants (High-Contrast Desktop Slate — WCAG AA Compliant) ─
  static const Color darkScaffoldBackground = Color(0xFF182029);
  static const Color darkSurface = Color(0xFF242E3D);
  static const Color darkCardBackground = Color(0xFF253140);
  static const Color darkElevatedSurface = Color(0xFF2C3E50); // Flat Charcoal
  static const Color darkBorder = Color(0xFF334155);
  static const Color darkBorderLight = Color(0xFF3E4E63);
  static const Color darkInputBackground = Color(0xFF1E2631);
  static const Color darkTextPrimary = Color(0xFFECF0F1); // Cloud White (Contrast > 13:1)
  // Secondary / muted text must also clear 4.5:1 on the lightest dark
  // surface ([darkElevatedSurface], used by dialogs), not only on cards.
  static const Color darkTextSecondary = Color(0xFFA9B6C8); // Slate 300 (>= 5.3:1 on every dark surface)
  static const Color darkTextMuted = Color(0xFF9FB0C4); // Slate 350 (>= 4.9:1 on every dark surface)
  static const Color darkHyperlink = Color(0xFF38BDF8); // Sky Blue (>= 5.1:1 on every dark surface)

  // ── Dark-mode accent text (brand hue lifted for >= 4.5:1 on dark surfaces) ─
  // The flat brand accents drop below 4.5:1 on darkElevatedSurface/darkCard;
  // use these (or the `...TextOf(context)` helpers) for accent-coloured TEXT.
  static const Color darkEmeraldText = Color(0xFF4CC38A); // >= 4.9:1 on every dark surface
  static const Color darkOrangeText = Color(0xFFF0A050);  // >= 5.1:1 on every dark surface
  static const Color darkCrimsonText = Color(0xFFF1948A); // >= 4.8:1 on every dark surface

  // ── WCAG AA Compliant Button / Status Accents ─────────────────────────────
  // LEGACY raw accents: >= 4.5:1 for white text on the fill. Kept at their
  // original values because many raw text/icon call sites are not dark-aware
  // (darker values would lose contrast on dark surfaces). Run
  // `tool/report_low_contrast_text.sh` for the current usage report.
  static const Color wcagEmerald = Color(0xFF1E8449); // Deep Emerald (4.72:1 with white)
  static const Color wcagCobalt = Color(0xFF2563EB);  // Deep Cobalt (5.17:1 with white)
  static const Color wcagCrimson = Color(0xFFC0392B); // Flat Crimson (5.44:1 with white)
  static const Color wcagOrange = Color(0xFFB45309);  // Deep Amber/Orange (5.02:1 with white)

  // Light-surface-only "Strong" accents: >= 4.5:1 for white text on the fill
  // AND as text on white, Cloud White (#ECF0F1) and the severity tints.
  // Used by button fills, the light theme and the light branch of the
  // `...TextOf(context)` helpers. Verified by test/wcag_contrast_test.dart.
  static const Color wcagEmeraldStrong = Color(0xFF187A3F); // 5.39:1 white, 4.70:1 cloud
  static const Color wcagCobaltStrong = Color(0xFF2357D9);  // 6.11:1 white, 5.33:1 cloud
  static const Color wcagOrangeStrong = Color(0xFFA14A08);  // 6.00:1 white, 5.23:1 cloud

  // ── Neutral Tokens (light-theme greys, surfaces on filled colours) ───────────
  /// Pure white: card surfaces and text/icons on filled (cobalt/emerald/...) backgrounds.
  static const Color white = Color(0xFFFFFFFF);
  /// Pure black: shadows and scrims only (use `.withOpacity`/alpha).
  static const Color black = Color(0xFF000000);
  /// Fully transparent fill/border (keeps widgets free of raw `Colors.transparent`).
  static const Color transparent = Color(0x00000000);
  /// LEGACY raw secondary grey (grey 600). Kept at its original value because
  /// many call sites use it directly without dark-mode awareness; darkening it
  /// would collapse their contrast in dark mode. New code: use
  /// [textSecondaryOf] (light branch = [textSecondaryLight]).
  static const Color textSecondary = Color(0xFF757575);
  /// Light-theme-only secondary text: 5.7:1 on white, 5.0:1 on Cloud White.
  static const Color textSecondaryLight = Color(0xFF666666);
  /// Stronger secondary text on light surfaces (grey 700).
  static const Color textStrong = Color(0xFF616161);
  /// LEGACY raw muted grey (grey 500, 2.7:1 on white). Kept at its original
  /// value because many call sites use it directly, including in dark mode
  /// where it reads 5.1:1 on darkSurface. New code: use [textMutedOf]
  /// (light branch = [textMutedLight]); raw usages migrate via codemod.
  static const Color textMuted = Color(0xFF9E9E9E);
  /// Light-theme-only muted (tertiary) TEXT: 5.4:1 on white, 4.7:1 on Cloud
  /// White — WCAG AA for normal text.
  static const Color textMutedLight = Color(0xFF5F6B7A);
  /// Input placeholders / hint text and decorative disabled icons ONLY
  /// (grey 500, below 4.5:1 — never use it for readable content).
  /// Intentionally a SEPARATE token from [textMuted] even though both are
  /// #9E9E9E today: [textMuted] is legacy readable text awaiting migration to
  /// [textMutedOf], while [hintColor] is the permanent placeholder colour.
  static const Color hintColor = Color(0xFF9E9E9E);


  // ── Semantic Surface / Border / Text Tokens (additive) ────────────────────
  // Light-theme values; use the `...Of(context)` helpers to get the adaptive
  // (light/dark) value. Feature code should prefer these over raw greys.

  /// Primary surface (cards, dialogs, inputs on light theme).
  static const Color surface = Color(0xFFFFFFFF);
  /// Alternate surface: zebra rows, table headers, subtle panels.
  static const Color surfaceAlt = Color(0xFFF7F9FB);
  /// Hairline border for cards, inputs and dividers.
  static const Color border = Color(0xFFE2E8F0);
  /// Stronger border: hovered inputs, outlined buttons, emphasised separators.
  static const Color borderStrong = Color(0xFFCBD5E1);
  /// Primary text on light surfaces (charcoal).
  static const Color textPrimary = charcoal;
  /// LEGACY raw caption colour (slate 500), kept for raw call sites.
  static const Color textCaption = Color(0xFF64748B);
  /// Light-theme-only caption / secondary text (6.2:1 white, 5.4:1 cloud).
  static const Color textCaptionLight = Color(0xFF556274);

  // Severity backgrounds (opaque tints) + foregrounds (WCAG AA on the tint).
  static const Color successBackground = Color(0xFFE8F6EE);
  static const Color warningBackground = Color(0xFFFDF1E4);
  static const Color dangerBackground = Color(0xFFFBEAE8);
  static const Color infoBackground = Color(0xFFE8F3FB);
  static const Color successForeground = wcagEmerald;
  static const Color warningForeground = wcagOrange;
  static const Color dangerForeground = wcagCrimson;
  static const Color infoForeground = wcagCobalt;

  // Dark counterparts of the severity tints.
  static const Color _successBackgroundDark = Color(0xFF16352A);
  static const Color _warningBackgroundDark = Color(0xFF3A2A18);
  static const Color _dangerBackgroundDark = Color(0xFF3B1F20);
  static const Color _infoBackgroundDark = Color(0xFF17304A);

  // ── Radii & Shadows (additive) ────────────────────────────────────────────
  /// Chips, badges, small inner elements.
  static const double radiusSm = 6.0;
  /// Controls: buttons, inputs, menus.
  static const double radiusMd = 8.0;
  /// Containers: cards, panels, dialogs, tables.
  static const double radiusLg = 12.0;
  static const double radiusXl = 16.0;

  /// Soft two-layer elevation for cards and panels (light).
  static const List<BoxShadow> shadowSoft = [
    BoxShadow(color: Color(0x0F1E293B), blurRadius: 12, offset: Offset(0, 4)),
    BoxShadow(color: Color(0x0A1E293B), blurRadius: 2, offset: Offset(0, 1)),
  ];
  /// Slightly stronger shadow for popovers / floating surfaces.
  static const List<BoxShadow> shadowFloating = [
    BoxShadow(color: Color(0x1F1E293B), blurRadius: 24, offset: Offset(0, 8)),
    BoxShadow(color: Color(0x0F1E293B), blurRadius: 4, offset: Offset(0, 2)),
  ];

  /// Adaptive helpers (light/dark).
  static Color surfaceOf(BuildContext context) =>
      isDark(context) ? darkCardBackground : surface;
  static Color surfaceAltOf(BuildContext context) =>
      isDark(context) ? darkInputBackground : surfaceAlt;
  static Color borderOf(BuildContext context) =>
      isDark(context) ? darkBorder : border;
  static Color textPrimaryOf(BuildContext context) =>
      isDark(context) ? darkTextPrimary : textPrimary;
  static Color textSecondaryOf(BuildContext context) =>
      isDark(context) ? darkTextSecondary : textCaptionLight;
  static Color textMutedOf(BuildContext context) =>
      isDark(context) ? darkTextMuted : textMutedLight;
  static Color primaryOf(BuildContext context) => cobalt;
  /// Placeholder / hint colour (light: [hintColor], dark: [darkTextMuted]).
  static Color hintColorOf(BuildContext context) =>
      isDark(context) ? darkTextMuted : hintColor;

  /// Accent-coloured TEXT that stays >= 4.5:1 in both themes. Use these instead
  /// of `TextStyle(color: AppTheme.cobalt|emerald|orange|crimson)`.
  static Color cobaltTextOf(BuildContext context) =>
      isDark(context) ? darkHyperlink : wcagCobaltStrong;
  static Color emeraldTextOf(BuildContext context) =>
      isDark(context) ? darkEmeraldText : wcagEmeraldStrong;
  static Color orangeTextOf(BuildContext context) =>
      isDark(context) ? darkOrangeText : wcagOrangeStrong;
  static Color crimsonTextOf(BuildContext context) =>
      isDark(context) ? darkCrimsonText : wcagCrimson;

  /// Foreground colour of a [AppSeverity].
  static Color severityColor(AppSeverity severity, {bool dark = false}) {
    switch (severity) {
      case AppSeverity.success:
        return dark ? darkEmeraldText : wcagEmeraldStrong;
      case AppSeverity.warning:
        return dark ? darkOrangeText : wcagOrangeStrong;
      case AppSeverity.danger:
        return dark ? darkCrimsonText : dangerForeground;
      case AppSeverity.info:
        return dark ? darkHyperlink : wcagCobaltStrong;
    }
  }

  /// Background tint of a [AppSeverity].
  static Color severityBackground(AppSeverity severity, {bool dark = false}) {
    switch (severity) {
      case AppSeverity.success:
        return dark ? _successBackgroundDark : successBackground;
      case AppSeverity.warning:
        return dark ? _warningBackgroundDark : warningBackground;
      case AppSeverity.danger:
        return dark ? _dangerBackgroundDark : dangerBackground;
      case AppSeverity.info:
        return dark ? _infoBackgroundDark : infoBackground;
    }
  }

  static Color severityForegroundOf(BuildContext context, AppSeverity s) =>
      severityColor(s, dark: isDark(context));
  static Color severityBackgroundOf(BuildContext context, AppSeverity s) =>
      severityBackground(s, dark: isDark(context));

  /// Standard floating, rounded, severity-coloured SnackBar.
  static SnackBar snackBar(
    BuildContext context,
    String message, {
    AppSeverity severity = AppSeverity.info,
    SnackBarAction? action,
    Duration duration = const Duration(seconds: 4),
  }) {
    final icon = switch (severity) {
      AppSeverity.success => Icons.check_circle_outline,
      AppSeverity.warning => Icons.warning_amber_rounded,
      AppSeverity.danger => Icons.error_outline,
      AppSeverity.info => Icons.info_outline,
    };
    final bg = switch (severity) {
      AppSeverity.success => wcagEmerald,
      AppSeverity.warning => wcagOrange,
      AppSeverity.danger => wcagCrimson,
      AppSeverity.info => charcoal,
    };
    return SnackBar(
      backgroundColor: bg,
      duration: duration,
      action: action,
      content: Row(
        children: [
          Icon(icon, color: white, size: 18),
          const SizedBox(width: 10),
          Expanded(child: Text(message, style: const TextStyle(color: white))),
        ],
      ),
    );
  }

  // ── Context-Aware Theme & Decoration Helpers ──────────────────────────────

  /// Detect whether the current context is rendering in Dark Mode.
  static bool isDark(BuildContext context) =>
      Theme.of(context).brightness == Brightness.dark;

  /// Standard card/panel decoration — adaptive to light/dark brightness.
  static BoxDecoration cardDecorationOf(BuildContext context) =>
      isDark(context) ? darkCardDecoration : cardDecoration;

  /// Lighter decoration for toolbar containers — adaptive.
  static BoxDecoration toolbarDecorationOf(BuildContext context) =>
      isDark(context) ? darkToolbarDecoration : toolbarDecoration;

  /// Decoration for action pill containers — adaptive.
  static BoxDecoration pillDecorationOf(BuildContext context) =>
      isDark(context) ? darkPillDecoration : pillDecoration;

  // ── Shared BoxDecorations (Legacy & Static) ───────────────────────────────

  /// Standard card/panel decoration — used in toolbars and form sections (Light).
  static BoxDecoration get cardDecoration => BoxDecoration(
        color: surface,
        borderRadius: BorderRadius.circular(radiusLg),
        border: Border.all(color: border),
        boxShadow: shadowSoft,
      );

  /// Dark card/panel decoration.
  static BoxDecoration get darkCardDecoration => BoxDecoration(
        color: darkCardBackground,
        borderRadius: BorderRadius.circular(radiusLg),
        border: Border.all(color: darkBorder),
        boxShadow: const [
          BoxShadow(color: Color(0x33000000), blurRadius: 8, offset: Offset(0, 2)),
        ],
      );

  /// Lighter decoration for toolbar containers (Light).
  static BoxDecoration get toolbarDecoration => BoxDecoration(
        color: surface,
        borderRadius: BorderRadius.circular(radiusLg),
        border: Border.all(color: border),
        boxShadow: const [
          BoxShadow(color: Color(0x0A1E293B), blurRadius: 6, offset: Offset(0, 2)),
        ],
      );

  /// Dark toolbar decoration.
  static BoxDecoration get darkToolbarDecoration => BoxDecoration(
        color: darkSurface,
        borderRadius: BorderRadius.circular(radiusLg),
        border: Border.all(color: darkBorder),
        boxShadow: const [
          BoxShadow(color: Color(0x29000000), blurRadius: 6, offset: Offset(0, 2)),
        ],
      );

  /// Decoration for action pill containers (Light).
  static BoxDecoration get pillDecoration => BoxDecoration(
        color: surface,
        borderRadius: BorderRadius.circular(radiusMd),
        border: Border.all(color: border),
        boxShadow: const [
          BoxShadow(color: Color(0x081E293B), blurRadius: 3, offset: Offset(0, 1)),
        ],
      );

  /// Dark pill decoration.
  static BoxDecoration get darkPillDecoration => BoxDecoration(
        color: darkSurface,
        borderRadius: BorderRadius.circular(radiusMd),
        border: Border.all(color: darkBorder),
        boxShadow: const [
          BoxShadow(color: Color(0x20000000), blurRadius: 3, offset: Offset(0, 1)),
        ],
      );

  /// Glyph fallback for text styles that set their own `fontFamily` (for
  /// example 'monospace'): Arabic then still renders with Cairo / Windows font.
  static const List<String> fontFamilyFallback = AppTypography.fallbackFonts;

  /// Type scale. Letter spacing is 0 everywhere: positive tracking (the M3
  /// default for body/label styles) breaks Arabic letter joining. Line heights
  /// leave room for Arabic diacritics/ascenders. Every size obeys the >= 11px
  /// strict floor after applying [density.fontSizeDelta].
  static TextTheme _textTheme(
    Color primary,
    Color secondary, {
    DisplayDensityMode density = DisplayDensityMode.comfortable,
  }) {
    final double delta = density.fontSizeDelta;
    TextStyle s(double size, FontWeight w, double h, {Color? c}) => TextStyle(
          fontFamily: AppTypography.uiFontFamily,
          fontFamilyFallback: fontFamilyFallback,
          fontSize: DisplayDensityMode.clampFontSize(size + delta),
          fontWeight: w,
          height: h,
          letterSpacing: 0,
          color: c ?? primary,
        );
    return TextTheme(
      displayLarge: s(40, FontWeight.w700, 1.2),
      displayMedium: s(34, FontWeight.w700, 1.2),
      displaySmall: s(28, FontWeight.w700, 1.25),
      headlineLarge: s(26, FontWeight.w700, 1.3),
      headlineMedium: s(22, FontWeight.w700, 1.3),
      headlineSmall: s(19, FontWeight.w700, 1.35),
      titleLarge: s(17, FontWeight.w700, 1.4),
      titleMedium: s(15, FontWeight.w600, 1.45),
      titleSmall: s(13.5, FontWeight.w600, 1.45),
      bodyLarge: s(14.5, FontWeight.w400, 1.5),
      bodyMedium: s(13.5, FontWeight.w400, 1.5),
      bodySmall: s(12, FontWeight.w400, 1.5, c: secondary),
      labelLarge: s(13, FontWeight.w600, 1.45),
      labelMedium: s(12, FontWeight.w600, 1.45),
      labelSmall: s(11, FontWeight.w500, 1.45, c: secondary),
    );
  }

  /// Legacy classic light theme (retained for backward compatibility).
  static ThemeData get lightTheme =>
      buildTheme(Brightness.light, palette: ThemePalette.classic);

  /// Legacy classic dark theme (retained for backward compatibility).
  static ThemeData get darkTheme =>
      buildTheme(Brightness.dark, palette: ThemePalette.classic);

  /// Owner-approved `palette_tokens` beige light theme (v2.8.0 Wave F1).
  static ThemeData get beigeLightTheme =>
      buildTheme(Brightness.light, palette: ThemePalette.beigePalette);

  /// Owner-approved `palette_tokens` 3-layer navy dark theme (v2.8.0 Wave F1).
  static ThemeData get beigeDarkTheme =>
      buildTheme(Brightness.dark, palette: ThemePalette.beigePalette);

  /// Builds a complete [ThemeData] for the given [brightness], [palette], and
  /// [density] level (`comfortable`, `compact`, `ultraCompact`).
  static ThemeData buildTheme(
    Brightness brightness, {
    ThemePalette palette = ThemePalette.beigePalette,
    DisplayDensityMode density = DisplayDensityMode.comfortable,
  }) {
    final dark = brightness == Brightness.dark;
    final isBeige = palette == ThemePalette.beigePalette;
    final semantic = AppSemanticColors.resolve(
      palette: palette,
      brightness: brightness,
      density: density,
    );

    final Color scaffold =
        isBeige ? semantic.frameBg : (dark ? darkScaffoldBackground : cloudWhite);
    final Color surfaceColor =
        isBeige ? semantic.cardBg : (dark ? darkSurface : surface);
    final Color cardColor =
        isBeige ? semantic.cardBg : (dark ? darkCardBackground : surface);
    final Color borderColor =
        isBeige ? semantic.border : (dark ? darkBorder : border);
    final Color borderStrongColor =
        isBeige ? semantic.borderStrong : (dark ? darkBorderLight : borderStrong);
    final Color onSurface =
        isBeige ? semantic.textPrimary : (dark ? darkTextPrimary : charcoal);
    final Color secondaryText =
        isBeige ? semantic.textMuted : (dark ? darkTextSecondary : textCaptionLight);
    final Color hintText =
        isBeige ? semantic.hint : (dark ? darkTextMuted : hintColor);
    final Color accentText =
        isBeige ? semantic.accentText : (dark ? darkHyperlink : wcagCobaltStrong);
    final Color primaryFill = isBeige ? semantic.buttonFill : wcagCobaltStrong;
    final Color primaryBrand = isBeige ? semantic.accent : cobalt;
    final Color errorColor = isBeige ? semantic.dangerFg : crimson;
    final Color inputFill =
        isBeige ? (dark ? semantic.surfaceSub : semantic.cardBg) : (dark ? darkInputBackground : surfaceAlt);
    final Color headingRow =
        isBeige ? semantic.tableHeaderBg : (dark ? darkInputBackground : const Color(0xFFF1F5F9));
    final Color headingFg =
        isBeige ? semantic.tableHeaderFg : onSurface;
    final Color dialogBg =
        isBeige ? (dark ? semantic.surfaceSub : semantic.cardBg) : (dark ? darkElevatedSurface : surface);
    final Color appBarBg =
        isBeige ? semantic.navBg : (dark ? const Color(0xFF141A22) : charcoal);
    final Color appBarFg = isBeige ? white : cloudWhite;
    final Color chipBg =
        isBeige ? semantic.surfaceSub : (dark ? darkInputBackground : const Color(0xFFF1F5F9));
    final Color hoverRow = isBeige
        ? (dark ? semantic.surfaceSub : semantic.surfaceSub.withValues(alpha: 0.7))
        : (dark ? const Color(0x33FFFFFF) : const Color(0xFFF1F5F9));

    final double rSm = semantic.radiusSm;
    final double rMd = semantic.radiusMd;
    final double rLg = semantic.radiusLg;
    final double rXl = semantic.radiusXl;

    final colorScheme = (dark
            ? ColorScheme.dark(
                primary: isBeige ? semantic.accent : cobalt,
                onPrimary: isBeige ? PaletteTokens.darkFrameBg : white,
                secondary: isBeige ? semantic.successFg : emerald,
                error: errorColor,
                surface: surfaceColor,
                onSurface: onSurface,
                surfaceContainerHighest: dialogBg,
                outline: borderColor,
              )
            : ColorScheme.light(
                primary: primaryBrand,
                onPrimary: white,
                secondary: isBeige ? semantic.successFg : emerald,
                error: errorColor,
                surface: surfaceColor,
                onSurface: onSurface,
                surfaceContainerHighest:
                    isBeige ? semantic.surfaceSub : const Color(0xFFF1F4F8),
                outline: borderColor,
              ))
        .copyWith(outlineVariant: borderColor);

    OutlineInputBorder inputBorder(Color c, [double w = 1]) => OutlineInputBorder(
          borderRadius: BorderRadius.circular(rMd),
          borderSide: BorderSide(color: c, width: w),
        );

    final buttonShape =
        RoundedRectangleBorder(borderRadius: BorderRadius.circular(rMd));

    final EdgeInsets buttonPadding = density.buttonPadding;
    final double buttonFontSize =
        DisplayDensityMode.clampFontSize(density.buttonFontSize);
    final EdgeInsetsDirectional inputPadding = switch (density) {
      DisplayDensityMode.comfortable =>
        const EdgeInsetsDirectional.fromSTEB(14, 12, 14, 12),
      DisplayDensityMode.compact =>
        const EdgeInsetsDirectional.fromSTEB(12, 9, 12, 9),
      DisplayDensityMode.ultraCompact =>
        const EdgeInsetsDirectional.fromSTEB(10, 6, 10, 6),
    };

    return ThemeData(
      useMaterial3: true,
      brightness: brightness,
      primaryColor: primaryBrand,
      scaffoldBackgroundColor: scaffold,
      cardColor: cardColor,
      fontFamily: AppTypography.uiFontFamily,
      fontFamilyFallback: fontFamilyFallback,
      colorScheme: colorScheme,
      textTheme: _textTheme(onSurface, secondaryText, density: density),
      visualDensity: density.visualDensity,
      splashFactory: InkRipple.splashFactory,
      extensions: <ThemeExtension<dynamic>>[semantic],

      // App Bar Theme
      appBarTheme: AppBarTheme(
        backgroundColor: appBarBg,
        foregroundColor: appBarFg,
        elevation: 0,
        scrolledUnderElevation: 0,
        centerTitle: false,
        titleTextStyle: TextStyle(
          fontFamily: AppTypography.uiFontFamily,
          fontFamilyFallback: fontFamilyFallback,
          fontSize: DisplayDensityMode.clampFontSize(17 + density.fontSizeDelta),
          fontWeight: FontWeight.w700,
          color: appBarFg,
          letterSpacing: 0,
        ),
      ),

      // Global Scrollbar Theme across all pages
      scrollbarTheme: ScrollbarThemeData(
        thumbVisibility: WidgetStateProperty.all(true),
        trackVisibility: WidgetStateProperty.all(true),
        thickness: WidgetStateProperty.resolveWith(
            (s) => s.contains(WidgetState.hovered) ? 9.0 : 7.0),
        radius: Radius.circular(isBeige ? rSm : 8),
        thumbColor: WidgetStateProperty.resolveWith((states) {
          if (states.contains(WidgetState.dragged)) return primaryBrand;
          if (states.contains(WidgetState.hovered)) {
            return primaryBrand.withValues(alpha: 0.85);
          }
          return dark ? const Color(0xFF475569) : borderStrongColor;
        }),
        trackColor: WidgetStateProperty.all(
            isBeige ? semantic.frameBg : (dark ? const Color(0xFF1E2631) : const Color(0xFFF1F5F9))),
        trackBorderColor: WidgetStateProperty.all(Colors.transparent),
        crossAxisMargin: 2,
        mainAxisMargin: 2,
      ),

      // Card Theme
      cardTheme: CardThemeData(
        color: cardColor,
        elevation: 0,
        margin: EdgeInsets.zero,
        shadowColor: const Color(0x1A1E293B),
        surfaceTintColor: Colors.transparent,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(rLg),
          side: BorderSide(color: borderColor),
        ),
      ),

      // Dialog Theme
      dialogTheme: DialogThemeData(
        backgroundColor: dialogBg,
        elevation: isBeige ? 8 : 12,
        shadowColor: const Color(0x331E293B),
        surfaceTintColor: Colors.transparent,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(rXl),
          side: (dark || isBeige) ? BorderSide(color: borderColor) : BorderSide.none,
        ),
        titleTextStyle: TextStyle(
          fontFamily: AppTypography.uiFontFamily,
          fontFamilyFallback: fontFamilyFallback,
          fontSize: DisplayDensityMode.clampFontSize(18 + density.fontSizeDelta),
          fontWeight: FontWeight.w700,
          height: 1.4,
          letterSpacing: 0,
          color: onSurface,
        ),
        contentTextStyle: TextStyle(
          fontFamily: AppTypography.uiFontFamily,
          fontFamilyFallback: fontFamilyFallback,
          fontSize: DisplayDensityMode.clampFontSize(13.5 + density.fontSizeDelta),
          height: 1.5,
          letterSpacing: 0,
          color: onSurface,
        ),
      ),

      // Input Decoration Theme (Forms & Inputs)
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: inputFill,
        isDense: true,
        contentPadding: inputPadding,
        labelStyle: TextStyle(
            color: secondaryText,
            fontSize: DisplayDensityMode.clampFontSize(density.inputFontSize + 0.5),
            fontWeight: FontWeight.w500),
        floatingLabelStyle: TextStyle(
            color: accentText,
            fontSize: DisplayDensityMode.clampFontSize(density.inputFontSize + 0.5),
            fontWeight: FontWeight.w600),
        hintStyle: TextStyle(
            color: hintText,
            fontSize: DisplayDensityMode.clampFontSize(density.inputFontSize)),
        helperStyle: TextStyle(
            color: secondaryText,
            fontSize: DisplayDensityMode.clampFontSize(11.5)),
        errorStyle: TextStyle(
            color: errorColor,
            fontSize: DisplayDensityMode.clampFontSize(11.5),
            fontWeight: FontWeight.w500),
        prefixIconColor: secondaryText,
        suffixIconColor: secondaryText,
        border: inputBorder(borderColor),
        enabledBorder: inputBorder(borderColor),
        disabledBorder: inputBorder(borderColor.withValues(alpha: 0.6)),
        focusedBorder: inputBorder(primaryBrand, 1.8),
        errorBorder: inputBorder(errorColor, 1.4),
        focusedErrorBorder: inputBorder(errorColor, 1.8),
      ),

      // Buttons
      elevatedButtonTheme: ElevatedButtonThemeData(
        style: ElevatedButton.styleFrom(
          backgroundColor: primaryFill,
          foregroundColor: white,
          elevation: isBeige ? 0 : 1,
          shadowColor: const Color(0x401E293B),
          padding: buttonPadding,
          shape: buttonShape,
          textStyle: TextStyle(
              fontFamily: AppTypography.uiFontFamily,
              fontFamilyFallback: fontFamilyFallback,
              fontWeight: FontWeight.w700,
              fontSize: buttonFontSize,
              letterSpacing: 0),
        ),
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(
          backgroundColor: primaryFill,
          foregroundColor: white,
          padding: buttonPadding,
          shape: buttonShape,
          textStyle: TextStyle(
              fontFamily: AppTypography.uiFontFamily,
              fontFamilyFallback: fontFamilyFallback,
              fontWeight: FontWeight.w700,
              fontSize: buttonFontSize,
              letterSpacing: 0),
        ),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(
          foregroundColor: onSurface,
          padding: buttonPadding,
          side: BorderSide(color: borderStrongColor),
          shape: buttonShape,
          textStyle: TextStyle(
              fontFamily: AppTypography.uiFontFamily,
              fontFamilyFallback: fontFamilyFallback,
              fontWeight: FontWeight.w600,
              fontSize: buttonFontSize,
              letterSpacing: 0),
        ),
      ),
      textButtonTheme: TextButtonThemeData(
        style: TextButton.styleFrom(
          foregroundColor: accentText,
          shape: buttonShape,
          textStyle: TextStyle(
              fontFamily: AppTypography.uiFontFamily,
              fontFamilyFallback: fontFamilyFallback,
              fontWeight: FontWeight.w600,
              fontSize: buttonFontSize,
              letterSpacing: 0),
        ),
      ),
      iconButtonTheme: IconButtonThemeData(
        style: IconButton.styleFrom(shape: buttonShape),
      ),

      // Divider Theme
      dividerTheme: DividerThemeData(color: borderColor, thickness: 1, space: 1),

      // DataTable Theme
      dataTableTheme: DataTableThemeData(
        headingRowColor: WidgetStateProperty.all(headingRow),
        headingRowHeight: density.tableHeadingHeight,
        dataRowMinHeight: density.tableRowHeight,
        dataRowMaxHeight: density.rowHeight,
        headingTextStyle: TextStyle(
          fontFamily: AppTypography.uiFontFamily,
          fontFamilyFallback: fontFamilyFallback,
          color: headingFg,
          fontWeight: FontWeight.w700,
          fontSize: DisplayDensityMode.clampFontSize(density.tableHeaderFontSize),
          letterSpacing: 0,
        ),
        dataTextStyle: TextStyle(
          fontFamily: AppTypography.uiFontFamily,
          fontFamilyFallback: fontFamilyFallback,
          color: onSurface,
          fontSize: DisplayDensityMode.clampFontSize(density.tableCellPrimaryFontSize),
          letterSpacing: 0,
        ),
        dataRowColor: WidgetStateProperty.resolveWith((states) {
          if (states.contains(WidgetState.selected)) {
            return primaryBrand.withValues(alpha: dark ? 0.22 : 0.12);
          }
          if (states.contains(WidgetState.hovered)) {
            return hoverRow;
          }
          return null;
        }),
        dividerThickness: 1,
        horizontalMargin: density.byDensity(16.0, 12.0, 8.0),
        columnSpacing: density.byDensity(20.0, 14.0, 10.0),
      ),

      // Chips / badges
      chipTheme: ChipThemeData(
        backgroundColor: chipBg,
        selectedColor: primaryBrand.withValues(alpha: 0.15),
        disabledColor: borderColor,
        side: BorderSide(color: borderColor),
        labelStyle: TextStyle(
            color: onSurface,
            fontSize: DisplayDensityMode.clampFontSize(12 + density.fontSizeDelta),
            fontWeight: FontWeight.w600),
        secondaryLabelStyle: TextStyle(
            color: accentText,
            fontSize: DisplayDensityMode.clampFontSize(12 + density.fontSizeDelta),
            fontWeight: FontWeight.w600),
        padding: EdgeInsets.symmetric(
            horizontal: density.byDensity(6.0, 5.0, 4.0),
            vertical: density.byDensity(2.0, 1.5, 1.0)),
        shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(rSm)),
      ),

      // Tabs
      tabBarTheme: TabBarThemeData(
        labelColor: accentText,
        unselectedLabelColor: secondaryText,
        labelStyle: TextStyle(
            fontFamily: AppTypography.uiFontFamily,
            fontFamilyFallback: fontFamilyFallback,
            fontSize: DisplayDensityMode.clampFontSize(13.5 + density.fontSizeDelta),
            fontWeight: FontWeight.w700,
            letterSpacing: 0),
        unselectedLabelStyle: TextStyle(
            fontFamily: AppTypography.uiFontFamily,
            fontFamilyFallback: fontFamilyFallback,
            fontSize: DisplayDensityMode.clampFontSize(13.5 + density.fontSizeDelta),
            fontWeight: FontWeight.w500,
            letterSpacing: 0),
        indicatorColor: primaryBrand,
        indicatorSize: TabBarIndicatorSize.label,
        dividerColor: borderColor,
        overlayColor: WidgetStateProperty.resolveWith((s) =>
            s.contains(WidgetState.hovered) ? primaryBrand.withValues(alpha: 0.08) : null),
      ),

      // Tooltip
      tooltipTheme: TooltipThemeData(
        waitDuration: const Duration(milliseconds: 400),
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
        decoration: BoxDecoration(
          color: isBeige
              ? (dark ? semantic.surfaceSub : PaletteTokens.lightBrand)
              : (dark ? const Color(0xFF0F172A) : charcoal),
          borderRadius: BorderRadius.circular(rMd),
          border: isBeige && dark ? Border.all(color: semantic.border) : null,
          boxShadow: shadowFloating,
        ),
        textStyle: TextStyle(
            fontFamily: AppTypography.uiFontFamily,
            fontFamilyFallback: fontFamilyFallback,
            color: isBeige && dark ? semantic.textPrimary : white,
            fontSize: 12,
            height: 1.4,
            letterSpacing: 0),
      ),

      // SnackBar: floating, rounded
      snackBarTheme: SnackBarThemeData(
        behavior: SnackBarBehavior.floating,
        backgroundColor: isBeige
            ? (dark ? semantic.surfaceSub : PaletteTokens.lightBrand)
            : (dark ? darkElevatedSurface : charcoal),
        contentTextStyle: TextStyle(
            fontFamily: AppTypography.uiFontFamily,
            fontFamilyFallback: fontFamilyFallback,
            color: isBeige && dark ? semantic.textPrimary : white,
            fontSize: 13.5,
            height: 1.4,
            letterSpacing: 0),
        actionTextColor: isBeige && dark
            ? semantic.accentText
            : (dark ? darkHyperlink : const Color(0xFF8FD0FF)),
        elevation: 6,
        insetPadding: const EdgeInsets.all(16),
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(rMd),
          side: isBeige && dark
              ? BorderSide(color: semantic.border)
              : BorderSide.none,
        ),
      ),

      // Menus / popups
      popupMenuTheme: PopupMenuThemeData(
        color: surfaceColor,
        elevation: 8,
        surfaceTintColor: Colors.transparent,
        shadowColor: const Color(0x331E293B),
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(rMd),
          side: BorderSide(color: borderColor),
        ),
        textStyle: TextStyle(
            fontFamily: AppTypography.uiFontFamily,
            fontFamilyFallback: fontFamilyFallback,
            color: onSurface,
            fontSize: DisplayDensityMode.clampFontSize(13.5 + density.fontSizeDelta),
            letterSpacing: 0),
      ),

      // Selection controls
      checkboxTheme: CheckboxThemeData(
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(isBeige ? rSm : 4)),
        side: BorderSide(color: borderStrongColor, width: 1.5),
      ),
      progressIndicatorTheme: ProgressIndicatorThemeData(color: primaryBrand),
      listTileTheme: ListTileThemeData(
        iconColor: secondaryText,
        textColor: onSurface,
      ),
    );
  }
}

/// Semantic severity used by badges, banners and snackbars.
enum AppSeverity { success, warning, danger, info }
