import 'package:flutter/material.dart';

import '../theme/app_theme.dart';

class BrandMark extends StatelessWidget {
  const BrandMark({super.key, this.size = 48});

  final double size;

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    return ExcludeSemantics(
      child: Container(
        width: size,
        height: size,
        decoration: BoxDecoration(
          gradient: LinearGradient(
            begin: AlignmentDirectional.topStart,
            end: AlignmentDirectional.bottomEnd,
            colors: [AppTheme.actionFill(colors), AppTheme.brandShade],
          ),
          borderRadius: BorderRadius.circular(AppShape.control),
        ),
        alignment: Alignment.center,
        child: Icon(
          Icons.graphic_eq_rounded,
          color: Colors.white,
          size: size * .58,
        ),
      ),
    );
  }
}

class FeaturePanel extends StatelessWidget {
  const FeaturePanel({super.key, required this.child, this.signal});

  final Widget child;
  final IconData? signal;

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    return DecoratedBox(
      decoration: BoxDecoration(
        gradient: AppTheme.featureGradient(colors),
        borderRadius: BorderRadius.circular(AppShape.panel),
      ),
      child: Padding(
        padding: const EdgeInsets.all(AppSpacing.page),
        child: LayoutBuilder(
          builder: (context, constraints) {
            final showSignal =
                signal != null &&
                constraints.maxWidth >= 255 &&
                MediaQuery.textScalerOf(context).scale(14) <= 19;
            if (!showSignal) return child;
            return Row(
              children: [
                Expanded(child: child),
                const SizedBox(width: AppSpacing.small),
                _SignalMark(signal!, colors.primary),
              ],
            );
          },
        ),
      ),
    );
  }
}

class _SignalMark extends StatelessWidget {
  const _SignalMark(this.icon, this.color);

  final IconData icon;
  final Color color;

  @override
  Widget build(BuildContext context) => ExcludeSemantics(
    child: CustomPaint(
      painter: _SignalRings(color),
      child: SizedBox.square(
        dimension: 76,
        child: Icon(icon, color: color, size: 28),
      ),
    ),
  );
}

class _SignalRings extends CustomPainter {
  const _SignalRings(this.color);

  final Color color;

  @override
  void paint(Canvas canvas, Size size) {
    final center = size.center(Offset.zero);
    final paint = Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1;
    for (final (radius, opacity) in [(24.0, .38), (31.0, .25), (36.0, .13)]) {
      canvas.drawCircle(
        center,
        radius,
        paint..color = color.withValues(alpha: opacity),
      );
    }
  }

  @override
  bool shouldRepaint(_SignalRings oldDelegate) => oldDelegate.color != color;
}

class StatusBadge extends StatelessWidget {
  const StatusBadge(this.label, {super.key, this.tone = StatusTone.neutral});

  final String label;
  final StatusTone tone;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final colors = AppTheme.status(theme.colorScheme, tone);
    return DecoratedBox(
      decoration: BoxDecoration(
        color: colors.background,
        borderRadius: BorderRadius.circular(24),
      ),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 5),
        child: Text(
          label,
          style: theme.textTheme.labelLarge?.copyWith(color: colors.foreground),
        ),
      ),
    );
  }
}
