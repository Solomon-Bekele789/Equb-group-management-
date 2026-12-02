import 'package:equb_app/core/l10n/app_localizations.dart';
import 'package:equb_app/core/theme/app_tokens.dart';
import 'package:equb_app/core/utils/ethiopian_calendar.dart';
import 'package:equb_app/core/utils/money_formatter.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

class AppButton extends StatelessWidget {
  const AppButton({
    required this.label,
    required this.onPressed,
    this.isLoading = false,
    this.danger = false,
    this.secondary = false,
    super.key,
  });

  final String label;
  final VoidCallback? onPressed;
  final bool isLoading;
  final bool danger;
  final bool secondary;

  @override
  Widget build(BuildContext context) {
    final bg = danger
        ? AppColorTokens.light.danger
        : secondary
            ? Theme.of(context).colorScheme.surface
            : Theme.of(context).colorScheme.primary;
    final fg = secondary ? Theme.of(context).colorScheme.onSurface : Colors.white;

    return ConstrainedBox(
      constraints: const BoxConstraints(minHeight: 48),
      child: FilledButton(
        style: FilledButton.styleFrom(
          backgroundColor: bg,
          foregroundColor: fg,
          side: secondary ? BorderSide(color: Theme.of(context).dividerColor) : null,
        ),
        onPressed: isLoading ? null : onPressed,
        child: isLoading
            ? const SizedBox(
                width: 18,
                height: 18,
                child: CircularProgressIndicator(strokeWidth: 2),
              )
            : Text(label),
      ),
    );
  }
}

class MoneyText extends StatelessWidget {
  const MoneyText(
    this.amount, {
    this.currency = 'ETB',
    this.locale = 'en',
    this.style,
    super.key,
  });

  final String amount;
  final String currency;
  final String locale;
  final TextStyle? style;

  @override
  Widget build(BuildContext context) {
    final isNeg = MoneyFormatter.isNegative(amount);
    final baseStyle = style ?? Theme.of(context).textTheme.bodyMedium;
    return Text(
      MoneyFormatter.format(amount, currency: currency, locale: locale),
      style: baseStyle?.copyWith(
        fontFeatures: const [FontFeature.tabularFigures()],
        color: isNeg ? AppColorTokens.light.danger : baseStyle.color,
      ),
    );
  }
}

class MoneyInput extends StatelessWidget {
  const MoneyInput({
    required this.controller,
    required this.label,
    this.errorText,
    super.key,
  });

  final TextEditingController controller;
  final String label;
  final String? errorText;

  @override
  Widget build(BuildContext context) => TextFormField(
        controller: controller,
        keyboardType: const TextInputType.numberWithOptions(decimal: true),
        inputFormatters: [
          FilteringTextInputFormatter.allow(RegExp(r'^\d*\.?\d{0,2}$')),
        ],
        decoration: InputDecoration(
          labelText: label,
          errorText: errorText,
        ),
      );
}

class DateDisplay extends StatelessWidget {
  const DateDisplay({
    required this.isoDate,
    required this.calendar,
    required this.locale,
    super.key,
  });

  final String isoDate;
  final String calendar;
  final String locale;

  @override
  Widget build(BuildContext context) => Text(
        EthiopianCalendar.format(isoDate, calendar: calendar, locale: locale),
      );
}

class StatusBadge extends StatelessWidget {
  const StatusBadge({required this.status, super.key});

  final String status;

  @override
  Widget build(BuildContext context) {
    final color = switch (status) {
      'verified' || 'completed' || 'approved' || 'paid' || 'active' || 'passed' || 'matched' =>
        AppColorTokens.light.success,
      'pending' || 'submitted' || 'partial' || 'open' || 'late' || 'scheduled' =>
        AppColorTokens.light.warning,
      'rejected' || 'overdue' || 'cancelled' || 'suspended' || 'removed' =>
        AppColorTokens.light.danger,
      _ => AppColorTokens.light.info,
    };
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.14),
        borderRadius: BorderRadius.circular(999),
      ),
      child: Text(
        status,
        style: TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: color),
      ),
    );
  }
}

class StatCard extends StatelessWidget {
  const StatCard({
    required this.label,
    required this.value,
    this.onTap,
    super.key,
  });

  final String label;
  final Widget value;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) => Card(
        child: InkWell(
          onTap: onTap,
          borderRadius: BorderRadius.circular(12),
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(label, style: Theme.of(context).textTheme.bodySmall),
                const SizedBox(height: 6),
                value,
              ],
            ),
          ),
        ),
      );
}

class OfflineBanner extends StatelessWidget {
  const OfflineBanner({
    required this.isOffline,
    this.pendingCount = 0,
    super.key,
  });

  final bool isOffline;
  final int pendingCount;

  @override
  Widget build(BuildContext context) {
    if (!isOffline && pendingCount == 0) return const SizedBox.shrink();
    final l10n = AppLocalizations.of(context);
    final msg = isOffline
        ? '${l10n.t('common.offlineBanner')} ($pendingCount queued)'
        : 'Syncing $pendingCount pending action(s)...';
    return MaterialBanner(
      backgroundColor: AppColorTokens.light.warning.withValues(alpha: 0.16),
      content: Text(msg),
      actions: const [SizedBox.shrink()],
    );
  }
}

class EmptyState extends StatelessWidget {
  const EmptyState({
    required this.title,
    this.description,
    this.action,
    super.key,
  });

  final String title;
  final String? description;
  final Widget? action;

  @override
  Widget build(BuildContext context) => Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(Icons.inbox_outlined, size: 42),
              const SizedBox(height: 12),
              Text(title, style: Theme.of(context).textTheme.titleMedium),
              if (description != null) ...[
                const SizedBox(height: 6),
                Text(description!, textAlign: TextAlign.center),
              ],
              if (action != null) ...[
                const SizedBox(height: 14),
                action!,
              ],
            ],
          ),
        ),
      );
}

class ErrorState extends StatelessWidget {
  const ErrorState({
    required this.message,
    required this.onRetry,
    super.key,
  });

  final String message;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(Icons.error_outline, size: 42, color: AppColorTokens.light.danger),
            const SizedBox(height: 12),
            Text(message, textAlign: TextAlign.center),
            const SizedBox(height: 14),
            AppButton(label: l10n.t('common.retry'), onPressed: onRetry),
          ],
        ),
      ),
    );
  }
}

class LoadingSkeleton extends StatelessWidget {
  const LoadingSkeleton({super.key});

  @override
  Widget build(BuildContext context) => ListView.builder(
        shrinkWrap: true,
        physics: const NeverScrollableScrollPhysics(),
        itemCount: 3,
        itemBuilder: (_, __) => const Card(
          margin: EdgeInsets.symmetric(horizontal: 16, vertical: 8),
          child: SizedBox(height: 76),
        ),
      );
}

class ForbiddenState extends StatelessWidget {
  const ForbiddenState({required this.requiredRoles, super.key});

  final String requiredRoles;

  @override
  Widget build(BuildContext context) => Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(Icons.lock_outline, size: 42),
              const SizedBox(height: 10),
              Text('Requires role: $requiredRoles', textAlign: TextAlign.center),
            ],
          ),
        ),
      );
}

class RoleGuard extends StatelessWidget {
  const RoleGuard({
    required this.allowedRoles,
    required this.currentRole,
    required this.child,
    super.key,
  });

  final Set<String> allowedRoles;
  final String? currentRole;
  final Widget child;

  @override
  Widget build(BuildContext context) =>
      currentRole != null && allowedRoles.contains(currentRole)
          ? child
          : const SizedBox.shrink();
}

Future<bool> showAppConfirmDialog(
  BuildContext context, {
  required String title,
  required String body,
  bool danger = false,
}) async {
  final l10n = AppLocalizations.of(context);
  final res = await showDialog<bool>(
    context: context,
    builder: (ctx) => AlertDialog(
      title: Text(title),
      content: Text(body),
      actions: [
        TextButton(
          onPressed: () => Navigator.of(ctx).pop(false),
          child: Text(l10n.t('common.cancel')),
        ),
        FilledButton(
          style: danger
              ? FilledButton.styleFrom(backgroundColor: AppColorTokens.light.danger)
              : null,
          onPressed: () => Navigator.of(ctx).pop(true),
          child: Text(l10n.t('common.confirm')),
        ),
      ],
    ),
  );
  return res ?? false;
}
