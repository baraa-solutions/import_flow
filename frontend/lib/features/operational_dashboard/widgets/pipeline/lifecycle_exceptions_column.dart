import 'package:flutter/material.dart';
import '../../../../core/theme/app_theme.dart';
import 'pipeline_models.dart';

/// Red-accented 10th column displaying out-of-track operational exceptions.
class LifecycleExceptionsColumn extends StatelessWidget {
  final List<PipelineExceptionItem> exceptions;
  final ExceptionCategoryType? selectedCategory;
  final ValueChanged<ExceptionCategoryType>? onSelectException;
  final VoidCallback? onClearExceptionFilter;
  final double width;

  const LifecycleExceptionsColumn({
    super.key,
    this.exceptions = kDefaultCanonicalPipelineExceptions,
    this.selectedCategory,
    this.onSelectException,
    this.onClearExceptionFilter,
    this.width = 158.0,
  });

  int get _totalExceptions =>
      exceptions.fold<int>(0, (sum, item) => sum + item.count);

  @override
  Widget build(BuildContext context) {
    final isDark = AppTheme.isDark(context);
    final isArabic = Directionality.of(context) == TextDirection.rtl ||
        Localizations.maybeLocaleOf(context)?.languageCode == 'ar';

    return SelectionArea(
      child: Container(
        width: width,
        decoration: BoxDecoration(
          color: isDark ? AppTheme.darkCardBackground : AppTheme.white,
          borderRadius: BorderRadius.circular(8),
          border: Border.all(
            color: selectedCategory != null
                ? AppTheme.crimson
                : (isDark ? AppTheme.crimsonBorder : AppTheme.crimsonBorder),
            width: selectedCategory != null ? 1.8 : 1.0,
          ),
        ),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            _buildCrimsonHeader(isDark, isArabic),
            Padding(
              padding: const EdgeInsetsDirectional.fromSTEB(6, 6, 6, 6),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  for (final item in exceptions)
                    _buildExceptionTile(item, isDark, isArabic),
                  if (selectedCategory != null && onClearExceptionFilter != null)
                    _buildClearFilterTile(isDark, isArabic),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildCrimsonHeader(bool isDark, bool isArabic) {
    return Container(
      padding: const EdgeInsetsDirectional.fromSTEB(8, 8, 8, 8),
      decoration: const BoxDecoration(
        color: AppTheme.crimson,
        borderRadius: BorderRadiusDirectional.only(
          topStart: Radius.circular(7),
          topEnd: Radius.circular(7),
        ),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(
                Icons.warning_amber_rounded,
                size: 14,
                color: AppTheme.white,
              ),
              const SizedBox(width: 4),
              Expanded(
                child: Text(
                  isArabic ? 'استثناءات خارج المسار' : 'Out-of-Track Exceptions',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    fontSize: 11.5,
                    fontWeight: FontWeight.bold,
                    color: AppTheme.white,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 5),
          Container(
            padding: const EdgeInsetsDirectional.fromSTEB(5, 2, 5, 2),
            decoration: BoxDecoration(
              color: AppTheme.charcoal,
              borderRadius: BorderRadius.circular(10),
              border: Border.all(color: AppTheme.crimsonBorder, width: 0.8),
            ),
            child: Text(
              isArabic
                  ? '\u200E$_totalExceptions\u200E حالة خارج المسار'
                  : '\u200E$_totalExceptions\u200E ${_totalExceptions == 1 ? "Exception" : "Exceptions"}',
              style: const TextStyle(
                fontSize: 11,
                fontWeight: FontWeight.bold,
                color: AppTheme.white,
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildExceptionTile(PipelineExceptionItem item, bool isDark, bool isArabic) {
    final isSelected = selectedCategory == item.category;

    return Padding(
      padding: const EdgeInsetsDirectional.only(bottom: 5),
      child: Material(
        color: isSelected
            ? (isDark ? AppTheme.crimsonLight : AppTheme.crimsonLight)
            : (isDark ? AppTheme.darkInputBackground : AppTheme.sorourSurfaceTint),
        borderRadius: BorderRadius.circular(6),
        child: InkWell(
          onTap: () => onSelectException?.call(item.category),
          borderRadius: BorderRadius.circular(6),
          child: Container(
            padding: const EdgeInsetsDirectional.fromSTEB(6, 6, 6, 6),
            decoration: BoxDecoration(
              borderRadius: BorderRadius.circular(6),
              border: Border.all(
                color: isSelected
                    ? AppTheme.crimson
                    : (isDark ? AppTheme.crimsonBorder : AppTheme.border),
                width: isSelected ? 1.4 : 0.7,
              ),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              mainAxisSize: MainAxisSize.min,
              children: [
                Row(
                  children: [
                    Icon(
                      item.icon,
                      size: 13,
                      color: AppTheme.crimson,
                    ),
                    const SizedBox(width: 4),
                    Expanded(
                      child: Text(
                        item.localizedTitle(isArabic),
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: TextStyle(
                          fontSize: 11,
                          fontWeight: isSelected ? FontWeight.bold : FontWeight.w600,
                          color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
                        ),
                      ),
                    ),
                    const SizedBox(width: 4),
                    Container(
                      padding: const EdgeInsetsDirectional.fromSTEB(5, 1, 5, 1),
                      decoration: BoxDecoration(
                        color: AppTheme.crimson,
                        borderRadius: BorderRadius.circular(10),
                      ),
                      child: Text(
                        '\u200E${item.count}\u200E',
                        style: const TextStyle(
                          fontSize: 11,
                          fontWeight: FontWeight.bold,
                          color: AppTheme.white,
                        ),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 3),
                Text(
                  item.localizedSubtitle(isArabic),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(
                    fontSize: 11,
                    color: isDark ? AppTheme.darkTextMuted : AppTheme.textSecondary,
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Widget _buildClearFilterTile(bool isDark, bool isArabic) {
    return Padding(
      padding: const EdgeInsetsDirectional.only(top: 2),
      child: Material(
        color: isDark ? AppTheme.darkSurface : AppTheme.charcoalSurface,
        borderRadius: BorderRadius.circular(10),
        child: InkWell(
          onTap: onClearExceptionFilter,
          borderRadius: BorderRadius.circular(10),
          child: Container(
            padding: const EdgeInsetsDirectional.fromSTEB(6, 4, 6, 4),
            alignment: Alignment.center,
            child: Row(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                const Icon(
                  Icons.close_rounded,
                  size: 13,
                  color: AppTheme.crimson,
                ),
                const SizedBox(width: 3),
                Text(
                  isArabic ? 'إلغاء تصفية الاستثناءات' : 'Clear Exceptions Filter',
                  style: TextStyle(
                    fontSize: 11,
                    fontWeight: FontWeight.bold,
                    color: isDark ? AppTheme.darkTextPrimary : AppTheme.charcoal,
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
