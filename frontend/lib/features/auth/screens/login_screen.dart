import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/localization/api_error_text.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/localization/locale_provider.dart';
import '../../../core/theme/app_theme.dart';
import '../../../core/theme/theme_provider.dart';
import '../../../core/widgets/buttons/app_button.dart';
import '../../../core/widgets/copyable_data_helper.dart';
import '../../../main.dart';
import '../providers/auth_provider.dart';
import '../widgets/login_quick_demo_chips.dart';

/// Primary Login Screen for ImportFlow ERP.
/// Strictly complies with the 400-line ceiling and Canonical Design Tokens.
class LoginScreen extends ConsumerStatefulWidget {
  const LoginScreen({super.key, this.showDemoLogins = kDebugMode});

  /// Demo quick-login chips are a developer aid only (defaults to kDebugMode).
  final bool showDemoLogins;

  @override
  ConsumerState<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends ConsumerState<LoginScreen> {
  final _formKey = GlobalKey<FormState>();
  final _usernameCtrl = TextEditingController();
  final _passwordCtrl = TextEditingController();
  bool _obscurePassword = true;
  String? _errorMessage;
  bool _hasAuthError = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      final initialError = ref.read(authProvider).errorMessage;
      if (initialError != null && initialError.isNotEmpty && mounted) {
        setState(() {
          _errorMessage = initialError;
          _hasAuthError = true;
        });
      }
    });
  }

  @override
  void dispose() {
    _usernameCtrl.dispose();
    _passwordCtrl.dispose();
    super.dispose();
  }

  void _clearError() {
    if (_errorMessage != null || _hasAuthError) {
      setState(() {
        _errorMessage = null;
        _hasAuthError = false;
      });
    }
  }

  Future<void> _handleLogin() async {
    final l = context.l10n;
    _clearError();
    if (!_formKey.currentState!.validate()) return;

    final username = _usernameCtrl.text.trim();
    final password = _passwordCtrl.text.trim();

    try {
      final ok = await ref.read(authProvider.notifier).login(username, password);
      if (!ok && mounted) {
        final authState = ref.read(authProvider);
        String err;
        if (ApiErrorText.code(authState.loginError) == ApiErrorCode.authSessionAlreadyActive) {
          err = ApiErrorText.of(
            l,
            authState.loginError,
            fallback: authState.errorMessage ?? l.loginInvalidCredentials,
          );
        } else {
          err = authState.errorMessage ?? l.loginInvalidCredentials;
          if (err.contains('اسم المستخدم أو كلمة المرور') ||
              err.contains('Invalid credentials') ||
              err.contains('Incorrect username or password')) {
            err = l.loginInvalidCredentials;
          }
        }
        setState(() {
          _errorMessage = err;
          _hasAuthError = true;
        });
        AppTheme.snackBar(
          context,
          err,
          severity: AppSeverity.danger,
        );
      } else if (ok && mounted) {
        setState(() {
          _errorMessage = null;
          _hasAuthError = false;
        });
        ref.read(appReloadKeyProvider.notifier).state++;
      }
    } catch (e) {
      if (mounted) {
        final errStr = e.toString();
        setState(() {
          _errorMessage = errStr;
          _hasAuthError = true;
        });
        AppTheme.snackBar(
          context,
          errStr,
          severity: AppSeverity.danger,
        );
      }
    }
  }

  bool get _canShowDemoLogins => widget.showDemoLogins && !kReleaseMode;

  void _quickFill(String user) {
    if (!_canShowDemoLogins) return;
    _clearError();
    _usernameCtrl.text = user;
    _passwordCtrl.text = LoginQuickDemoChips.demoSecretFor(user);
    _handleLogin();
  }

  @override
  Widget build(BuildContext context) {
    final authState = ref.watch(authProvider);
    final currentLocale = ref.watch(localeProvider);
    final isDark = AppTheme.isDark(context);
    final l = context.l10n;

    return Scaffold(
      backgroundColor: isDark ? const Color(0xFF141A22) : AppTheme.charcoal,
      body: Stack(
        children: [
          Positioned.fill(
            child: IgnorePointer(
              child: ExcludeSemantics(
                child: Center(
                  child: Opacity(
                    opacity: isDark ? 0.04 : 0.06,
                    child: Image.asset(
                      'assets/brand/sorour_logo_watermark.png',
                      width: 520,
                      fit: BoxFit.contain,
                      filterQuality: FilterQuality.medium,
                      cacheWidth: 1040,
                    ),
                  ),
                ),
              ),
            ),
          ),
          Center(
            child: SelectionArea(
              child: SingleChildScrollView(
                padding: const EdgeInsetsDirectional.all(24),
                child: Column(
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    ConstrainedBox(
                      constraints: const BoxConstraints(maxWidth: 440),
                      child: Card(
                      elevation: isDark ? 8 : 12,
                      shadowColor: Colors.black.withValues(alpha: isDark ? 0.45 : 0.25),
                      shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(16),
                        side: BorderSide(
                          color: _hasAuthError
                              ? AppTheme.crimson.withValues(alpha: 0.7)
                              : (isDark ? AppTheme.darkBorder : AppTheme.borderOf(context)),
                          width: _hasAuthError ? 1.5 : 1.0,
                        ),
                      ),
                      color: isDark ? AppTheme.darkSurface : AppTheme.cloudWhite,
                      child: Padding(
                        padding: const EdgeInsetsDirectional.all(32),
                        child: Form(
                          key: _formKey,
                          child: Column(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              Align(
                                alignment: AlignmentDirectional.topEnd,
                                child: Row(
                                  mainAxisSize: MainAxisSize.min,
                                  children: [
                                    IconButton(
                                      icon: Icon(
                                        isDark ? Icons.light_mode_outlined : Icons.dark_mode_outlined,
                                        size: 20,
                                      ),
                                      tooltip: l.themeToggleTooltip,
                                      onPressed: () {
                                        ref.read(themeModeProvider.notifier).toggleTheme();
                                      },
                                    ),
                                    TextButton.icon(
                                      icon: const Icon(Icons.language_rounded, size: 18),
                                      label: Text(
                                        currentLocale.languageCode == 'ar' ? 'English' : 'العربية',
                                        style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 12),
                                      ),
                                      onPressed: () {
                                        ref.read(localeProvider.notifier).toggleLocale();
                                      },
                                    ),
                                  ],
                                ),
                              ),
                              Image.asset(
                                isDark
                                    ? 'assets/brand/sorour_logo_dark.png'
                                    : 'assets/brand/sorour_logo_full.png',
                                height: 76,
                                fit: BoxFit.contain,
                              ),
                              const SizedBox(height: 16),
                              Text(
                                l.appTitle,
                                style: TextStyle(
                                  fontSize: 24,
                                  fontWeight: FontWeight.bold,
                                  color: isDark ? AppTheme.cloudWhite : AppTheme.charcoal,
                                  letterSpacing: 0.5,
                                ),
                              ),
                              const SizedBox(height: 4),
                              Text(
                                l.loginScreenSubtitle,
                                textAlign: TextAlign.center,
                                style: TextStyle(
                                  color: AppTheme.textSecondaryOf(context),
                                  fontSize: 13,
                                ),
                              ),
                              const SizedBox(height: 20),
                              if (_errorMessage != null) ...[
                                Container(
                                  width: double.infinity,
                                  margin: const EdgeInsetsDirectional.only(bottom: 16),
                                  padding: const EdgeInsetsDirectional.symmetric(horizontal: 14, vertical: 11),
                                  decoration: BoxDecoration(
                                    color: AppTheme.crimson.withValues(alpha: 0.09),
                                    borderRadius: BorderRadius.circular(8),
                                    border: Border.all(
                                      color: AppTheme.crimson.withValues(alpha: 0.45),
                                      width: 1.2,
                                    ),
                                  ),
                                  child: Row(
                                    crossAxisAlignment: CrossAxisAlignment.start,
                                    children: [
                                      const Padding(
                                        padding: EdgeInsetsDirectional.only(top: 2),
                                        child: Icon(
                                          Icons.error_outline_rounded,
                                          color: AppTheme.crimson,
                                          size: 19,
                                        ),
                                      ),
                                      const SizedBox(width: 10),
                                      Expanded(
                                        child: Text(
                                          _errorMessage!,
                                          style: const TextStyle(
                                            color: AppTheme.crimson,
                                            fontSize: 13,
                                            fontWeight: FontWeight.w600,
                                            height: 1.35,
                                          ),
                                        ),
                                      ),
                                    ],
                                  ),
                                ),
                              ],
                              TextFormField(
                                controller: _usernameCtrl,
                                textDirection: TextDirection.ltr,
                                onChanged: (_) => _clearError(),
                                decoration: InputDecoration(
                                  labelText: l.loginUsernameLabel,
                                  prefixIcon: const Icon(Icons.person_outline_rounded, size: 20),
                                  hintText: l.loginUsernameHint,
                                  enabledBorder: _hasAuthError
                                      ? OutlineInputBorder(
                                          borderRadius: BorderRadius.circular(8),
                                          borderSide: BorderSide(color: AppTheme.crimson.withValues(alpha: 0.8), width: 1.5),
                                        )
                                      : null,
                                  focusedBorder: _hasAuthError
                                      ? OutlineInputBorder(
                                          borderRadius: BorderRadius.circular(8),
                                          borderSide: const BorderSide(color: AppTheme.crimson, width: 2.0),
                                        )
                                      : null,
                                  suffixIcon: IconButton(
                                    icon: const Icon(Icons.copy_rounded, size: 18),
                                    tooltip: l.loginCopyUsernameTooltip,
                                    onPressed: () => CopyHelper.copy(
                                      context,
                                      _usernameCtrl.text,
                                      customMessage: l.loginUsernameCopied,
                                    ),
                                  ),
                                ),
                                validator: (v) => (v == null || v.trim().isEmpty) ? l.loginUsernameRequired : null,
                              ),
                              const SizedBox(height: 16),
                              TextFormField(
                                controller: _passwordCtrl,
                                textDirection: TextDirection.ltr,
                                obscureText: _obscurePassword,
                                onChanged: (_) => _clearError(),
                                decoration: InputDecoration(
                                  labelText: l.loginPasswordLabel,
                                  prefixIcon: const Icon(Icons.lock_outline_rounded, size: 20),
                                  enabledBorder: _hasAuthError
                                      ? OutlineInputBorder(
                                          borderRadius: BorderRadius.circular(8),
                                          borderSide: BorderSide(color: AppTheme.crimson.withValues(alpha: 0.8), width: 1.5),
                                        )
                                      : null,
                                  focusedBorder: _hasAuthError
                                      ? OutlineInputBorder(
                                          borderRadius: BorderRadius.circular(8),
                                          borderSide: const BorderSide(color: AppTheme.crimson, width: 2.0),
                                        )
                                      : null,
                                  suffixIcon: Row(
                                    mainAxisSize: MainAxisSize.min,
                                    children: [
                                      IconButton(
                                        icon: const Icon(Icons.copy_rounded, size: 18),
                                        tooltip: l.loginCopyPasswordTooltip,
                                        onPressed: () => CopyHelper.copy(
                                          context,
                                          _passwordCtrl.text,
                                          customMessage: l.loginPasswordCopied,
                                        ),
                                      ),
                                      IconButton(
                                        icon: Icon(
                                          _obscurePassword ? Icons.visibility_off_outlined : Icons.visibility_outlined,
                                          size: 20,
                                        ),
                                        onPressed: () => setState(() => _obscurePassword = !_obscurePassword),
                                      ),
                                    ],
                                  ),
                                ),
                                validator: (v) => (v == null || v.trim().isEmpty) ? l.loginPasswordRequired : null,
                                onFieldSubmitted: (_) => _handleLogin(),
                              ),
                              const SizedBox(height: 24),
                              SizedBox(
                                width: double.infinity,
                                child: AppButton(
                                  label: authState.isLoading ? l.loginAuthenticating : l.loginButtonLabel,
                                  icon: Icons.login_rounded,
                                  variant: AppButtonVariant.primary,
                                  size: AppButtonSize.large,
                                  isLoading: authState.isLoading,
                                  onPressed: _handleLogin,
                                ),
                              ),
                              if (_canShowDemoLogins)
                                LoginQuickDemoChips(
                                  onQuickFill: _quickFill,
                                ),
                            ],
                          ),
                        ),
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
        ],
      ),
    );
  }
}
