import 'package:flutter/material.dart';

import '../../../core/constants/app_constants.dart';

class HomeScreen extends StatelessWidget {
  const HomeScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text(AppConstants.appName)),
      body: SafeArea(
        child: Center(
          child: Padding(
            padding: const EdgeInsets.all(24),
            child: Column(
              mainAxisAlignment: MainAxisAlignment.center,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const Icon(
                  Icons.visibility_outlined,
                  size: 80,
                  semanticLabel: 'SmartVision',
                ),
                const SizedBox(height: 24),
                Text(
                  'SmartVision',
                  textAlign: TextAlign.center,
                  style: Theme.of(context).textTheme.headlineMedium,
                ),
                const SizedBox(height: 12),
                const Text(
                  'Помощник для безопасного ориентирования',
                  textAlign: TextAlign.center,
                ),
                const SizedBox(height: 32),
                Semantics(
                  button: true,
                  label: 'Подключить устройство SmartVision',
                  child: FilledButton(
                    onPressed: null,
                    child: const Text('Подключить устройство'),
                  ),
                ),
                const SizedBox(height: 12),
                Semantics(
                  button: true,
                  label: 'Открыть настройки',
                  child: OutlinedButton(
                    onPressed: null,
                    child: const Text('Настройки'),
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
