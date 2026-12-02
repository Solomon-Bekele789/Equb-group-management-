import 'package:equb_app/app/providers.dart';
import 'package:equb_app/core/widgets/shared_widgets.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

class LoginScreen extends ConsumerStatefulWidget {
  const LoginScreen({super.key});

  @override
  ConsumerState<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends ConsumerState<LoginScreen> {
  final _emailCtrl = TextEditingController();
  final _passCtrl = TextEditingController();
  bool _loading = false;
  String? _error;

  @override
  void dispose() {
    _emailCtrl.dispose();
    _passCtrl.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      await ref.read(authServiceProvider).saveAccessToken('session-token');
      ref.read(authProvider.notifier).state = AuthState(
        isAuthenticated: true,
        email: _emailCtrl.text.trim(),
        displayName: _emailCtrl.text.trim(),
      );
      if (mounted) context.go('/');
    } on Object catch (e) {
      setState(() => _error = e.toString());
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Equb Sign In')),
        body: ListView(
          padding: const EdgeInsets.all(20),
          children: [
            if (_error != null)
              Padding(
                padding: const EdgeInsets.only(bottom: 12),
                child: Text(_error!, style: const TextStyle(color: Colors.red)),
              ),
            TextFormField(
              controller: _emailCtrl,
              keyboardType: TextInputType.emailAddress,
              decoration: const InputDecoration(labelText: 'Email'),
            ),
            const SizedBox(height: 12),
            TextFormField(
              controller: _passCtrl,
              obscureText: true,
              decoration: const InputDecoration(labelText: 'Password'),
            ),
            const SizedBox(height: 18),
            AppButton(label: 'Sign in', isLoading: _loading, onPressed: _submit),
            TextButton(
              onPressed: () => context.push('/forgot-password'),
              child: const Text('Forgot password?'),
            ),
            TextButton(
              onPressed: () => context.push('/register'),
              child: const Text('Create an account'),
            ),
          ],
        ),
      );
}

class RegisterScreen extends ConsumerWidget {
  const RegisterScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) => Scaffold(
        appBar: AppBar(title: const Text('Register')),
        body: Padding(
          padding: const EdgeInsets.all(20),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              TextFormField(decoration: const InputDecoration(labelText: 'Display name (2–80)')),
              const SizedBox(height: 12),
              TextFormField(decoration: const InputDecoration(labelText: 'Email')),
              const SizedBox(height: 12),
              TextFormField(decoration: const InputDecoration(labelText: 'Phone (+251...)')),
              const SizedBox(height: 12),
              TextFormField(
                obscureText: true,
                decoration: const InputDecoration(labelText: 'Password (min 10 chars)'),
              ),
              const SizedBox(height: 18),
              AppButton(
                label: 'Sign up',
                onPressed: () => ScaffoldMessenger.of(context).showSnackBar(
                  const SnackBar(content: Text('Check your email to confirm registration.')),
                ),
              ),
            ],
          ),
        ),
      );
}

class ForgotPasswordScreen extends StatelessWidget {
  const ForgotPasswordScreen({super.key});

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Reset Password')),
        body: Padding(
          padding: const EdgeInsets.all(20),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              TextFormField(decoration: const InputDecoration(labelText: 'Email')),
              const SizedBox(height: 16),
              AppButton(
                label: 'Send reset link',
                onPressed: () => ScaffoldMessenger.of(context).showSnackBar(
                  const SnackBar(
                    content: Text('If that email exists, a reset link has been sent.'),
                  ),
                ),
              ),
            ],
          ),
        ),
      );
}

class ResetPasswordScreen extends StatelessWidget {
  const ResetPasswordScreen({super.key});

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('New Password')),
        body: Padding(
          padding: const EdgeInsets.all(20),
          child: AppButton(
            label: 'Update password',
            onPressed: () => context.go('/login'),
          ),
        ),
      );
}

class SetupPasswordScreen extends StatelessWidget {
  const SetupPasswordScreen({super.key});

  @override
  Widget build(BuildContext context) => const ResetPasswordScreen();
}

class BiometricSetupScreen extends ConsumerWidget {
  const BiometricSetupScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) => Scaffold(
        appBar: AppBar(title: const Text('Biometric Lock')),
        body: Padding(
          padding: const EdgeInsets.all(20),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              const Text('Protect your Equb account with device biometrics.'),
              const SizedBox(height: 18),
              AppButton(
                label: 'Enable biometrics',
                onPressed: () async {
                  await ref.read(authServiceProvider).setBiometricEnabled(true);
                  if (context.mounted) context.go('/');
                },
              ),
              TextButton(
                onPressed: () => context.go('/'),
                child: const Text('Skip for now'),
              ),
            ],
          ),
        ),
      );
}
