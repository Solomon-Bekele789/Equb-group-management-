import 'dart:async';

import 'package:flutter/services.dart';
import 'package:flutter/widgets.dart';

/// Enables Android FLAG_SECURE & iOS screenshot protection while viewing sensitive evidence/receipts (D05 §9.4).
class ScreenshotGuard extends StatefulWidget {
  const ScreenshotGuard({required this.child, super.key});

  final Widget child;

  static const MethodChannel _channel = MethodChannel('equb/security');

  @override
  State<ScreenshotGuard> createState() => _ScreenshotGuardState();
}

class _ScreenshotGuardState extends State<ScreenshotGuard> {
  @override
  void initState() {
    super.initState();
    unawaited(_setProtected(true));
  }

  @override
  void dispose() {
    unawaited(_setProtected(false));
    super.dispose();
  }

  Future<void> _setProtected(bool enabled) async {
    try {
      await ScreenshotGuard._channel.invokeMethod<void>(
        'setScreenshotProtection',
        {'enabled': enabled},
      );
    } on Object catch (_) {
      // No-op when running on desktop/widget tests without native channel handler.
    }
  }

  @override
  Widget build(BuildContext context) => widget.child;
}
