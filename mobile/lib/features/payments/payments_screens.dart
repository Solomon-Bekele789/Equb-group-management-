import 'dart:typed_data';

import 'package:equb_app/app/providers.dart';
import 'package:equb_app/core/l10n/app_localizations.dart';
import 'package:equb_app/core/security/screenshot_guard.dart';
import 'package:equb_app/core/widgets/shared_widgets.dart';
import 'package:flutter/material.dart';
import 'package:flutter_image_compress/flutter_image_compress.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:image_picker/image_picker.dart';

class SubmitPaymentScreen extends ConsumerStatefulWidget {
  const SubmitPaymentScreen({
    required this.groupId,
    required this.obligationId,
    super.key,
  });

  final String groupId;
  final String obligationId;

  @override
  ConsumerState<SubmitPaymentScreen> createState() => _SubmitPaymentScreenState();
}

class _SubmitPaymentScreenState extends ConsumerState<SubmitPaymentScreen> {
  final _amountCtrl = TextEditingController(text: '1000.00');
  final _refCtrl = TextEditingController();
  String _method = 'bank_transfer';
  bool _busy = false;
  Uint8List? _compressedEvidence;

  @override
  void dispose() {
    _amountCtrl.dispose();
    _refCtrl.dispose();
    super.dispose();
  }

  Future<void> _pickAndCompressEvidence() async {
    final picker = ImagePicker();
    final xfile = await picker.pickImage(source: ImageSource.gallery);
    if (xfile == null) return;
    final bytes = await xfile.readAsBytes();
    final out = await FlutterImageCompress.compressWithList(
      bytes,
      minWidth: 1280,
      minHeight: 1280,
      quality: 75,
    );
    if (out.length > 2 * 1024 * 1024) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Compressed image still exceeds 2 MB limit.')),
        );
      }
      return;
    }
    setState(() => _compressedEvidence = Uint8List.fromList(out));
  }

  Future<void> _submit() async {
    setState(() => _busy = true);
    try {
      final online = ref.read(connectivityProvider);
      final payload = <String, Object?>{
        'obligation_id': widget.obligationId,
        'amount': _amountCtrl.text.trim(),
        'method': _method,
        'paid_on': DateTime.now().toUtc().toIso8601String().substring(0, 10),
        if (_refCtrl.text.trim().isNotEmpty) 'reference': _refCtrl.text.trim(),
        'document_ids': <String>[],
      };

      if (!online) {
        await ref.read(syncServiceProvider).queueOfflineAction(
              actionType: 'payment_submit',
              payload: payload,
              groupId: widget.groupId,
            );
        if (mounted) {
          ScaffoldMessenger.of(context).showSnackBar(
            SnackBar(content: Text(AppLocalizations.of(context).t('common.queuedOffline'))),
          );
        }
        return;
      }

      await ref.read(apiClientProvider).post<Object?>(
        '/api/v1/obligations/${widget.obligationId}/payments',
        data: payload,
      );
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Payment submitted for verification.')),
        );
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Submit Payment')),
        body: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            MoneyInput(controller: _amountCtrl, label: 'Amount'),
            const SizedBox(height: 12),
            DropdownButtonFormField<String>(
              initialValue: _method,
              decoration: const InputDecoration(labelText: 'Method'),
              items: const [
                DropdownMenuItem(value: 'cash', child: Text('Cash')),
                DropdownMenuItem(value: 'bank_transfer', child: Text('Bank Transfer')),
                DropdownMenuItem(value: 'mobile_money', child: Text('Mobile Money')),
              ],
              onChanged: (v) => setState(() => _method = v ?? 'bank_transfer'),
            ),
            const SizedBox(height: 12),
            TextFormField(
              controller: _refCtrl,
              decoration: const InputDecoration(labelText: 'Reference'),
            ),
            const SizedBox(height: 12),
            OutlinedButton.icon(
              onPressed: _pickAndCompressEvidence,
              icon: const Icon(Icons.camera_alt_outlined),
              label: Text(
                _compressedEvidence == null
                    ? 'Attach evidence (< 2 MB)'
                    : 'Evidence attached (${(_compressedEvidence!.length / 1024).round()} KB)',
              ),
            ),
            const SizedBox(height: 18),
            AppButton(label: 'Submit payment', isLoading: _busy, onPressed: _submit),
          ],
        ),
      );
}

class PaymentListScreen extends StatelessWidget {
  const PaymentListScreen({required this.groupId, super.key});
  final String groupId;

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Payments')),
        body: const EmptyState(title: 'Payment submissions'),
      );
}

class PaymentDetailScreen extends StatelessWidget {
  const PaymentDetailScreen({required this.groupId, required this.paymentId, super.key});
  final String groupId;
  final String paymentId;

  @override
  Widget build(BuildContext context) => ScreenshotGuard(
        child: Scaffold(
          appBar: AppBar(title: Text('Payment $paymentId')),
          body: const EmptyState(title: 'Payment details & evidence (screenshot protected)'),
        ),
      );
}

class VerifyPaymentScreen extends StatelessWidget {
  const VerifyPaymentScreen({required this.groupId, required this.paymentId, super.key});
  final String groupId;
  final String paymentId;

  @override
  Widget build(BuildContext context) => ScreenshotGuard(
        child: Scaffold(
          appBar: AppBar(title: const Text('Verify Payment')),
          body: const EmptyState(title: 'Verify payment submission'),
        ),
      );
}

class ReceiptScreen extends StatelessWidget {
  const ReceiptScreen({required this.groupId, required this.receiptId, super.key});
  final String groupId;
  final String receiptId;

  @override
  Widget build(BuildContext context) => ScreenshotGuard(
        child: Scaffold(
          appBar: AppBar(title: const Text('Official Receipt')),
          body: EmptyState(title: 'Receipt $receiptId (screenshot protected)'),
        ),
      );
}

class DocumentListScreen extends StatelessWidget {
  const DocumentListScreen({required this.groupId, super.key});
  final String groupId;

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Documents')),
        body: const EmptyState(title: 'Group documents & agreements'),
      );
}

class DocumentDetailScreen extends StatelessWidget {
  const DocumentDetailScreen({required this.groupId, required this.documentId, super.key});
  final String groupId;
  final String documentId;

  @override
  Widget build(BuildContext context) => ScreenshotGuard(
        child: Scaffold(
          appBar: AppBar(title: Text('Document $documentId')),
          body: const EmptyState(title: 'Document viewer'),
        ),
      );
}
