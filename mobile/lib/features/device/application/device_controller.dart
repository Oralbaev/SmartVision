import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../data/models/smart_vision_models.dart';
import '../../../data/repositories/dependencies.dart';
import '../../../data/repositories/repositories.dart';
import '../../history/application/device_events_controller.dart';
import '../../settings/application/preferences_controller.dart';

enum DeviceOperation { search, connect, disconnect }

typedef DeviceState = ({
  List<SmartVisionDevice> devices,
  SmartVisionDevice? connected,
  SmartVisionDevice? attempted,
  bool searched,
  DeviceOperation? busy,
  DeviceOperation? error,
});

final deviceProvider = NotifierProvider<DeviceController, DeviceState>(
  DeviceController.new,
);

class DeviceController extends Notifier<DeviceState> {
  Future<void>? _pending;

  @override
  DeviceState build() {
    final repository = ref.watch(integrationsProvider)?.device;
    var linkActive = false;
    Future<void>? pending;
    if (repository != null) {
      ref.onDispose(() {
        unawaited(() async {
          await pending;
          if (linkActive) {
            try {
              await repository.disconnect();
            } catch (_) {
              // There is no active screen to report a closing error to.
            }
          }
        }());
      });
    }
    _track = (operation) => pending = operation;
    _setLinkActive = (value) => linkActive = value;
    _pending = null;
    return (
      devices: const [],
      connected: null,
      attempted: null,
      searched: false,
      busy: null,
      error: null,
    );
  }

  late void Function(Future<void>) _track;
  late void Function(bool) _setLinkActive;

  Future<void> search() => _run(
    DeviceOperation.search,
    (repository) async => (
      devices: List<SmartVisionDevice>.unmodifiable(
        await repository.discover(),
      ),
      connected: null,
      attempted: null,
      searched: true,
      busy: null,
      error: null,
    ),
  );

  Future<void> connect(SmartVisionDevice device) =>
      _run(DeviceOperation.connect, (repository) async {
        final current = state;
        final setLinkActive = _setLinkActive;
        await repository.connect(device);
        setLinkActive(true);
        return (
          devices: current.devices,
          connected: device,
          attempted: null,
          searched: true,
          busy: null,
          error: null,
        );
      }, attempted: device);

  Future<void> disconnect() =>
      _run(DeviceOperation.disconnect, (repository) async {
        final current = state;
        final setLinkActive = _setLinkActive;
        await repository.disconnect();
        setLinkActive(false);
        return (
          devices: current.devices,
          connected: null,
          attempted: null,
          searched: current.searched,
          busy: null,
          error: null,
        );
      });

  Future<void> _run(
    DeviceOperation operation,
    Future<DeviceState> Function(DeviceRepository) work, {
    SmartVisionDevice? attempted,
  }) {
    final repository = ref.read(integrationsProvider)?.device;
    final previous = state;
    if (repository == null ||
        _pending != null ||
        (operation == DeviceOperation.disconnect) !=
            (previous.connected != null)) {
      return Future.value();
    }
    final operationRef = ref;
    final demo = ref.read(demoEnabledProvider);
    state = (
      devices: previous.devices,
      connected: previous.connected,
      attempted: attempted,
      searched: previous.searched,
      busy: operation,
      error: null,
    );
    final pending = Future<void>.microtask(() async {
      // If the integration changed before work started, this action is obsolete.
      if (!operationRef.mounted) return;
      try {
        final next = await work(repository);
        if (operationRef.mounted) {
          state = next;
          if (operation != DeviceOperation.search) {
            _recordEvent(
              operation == DeviceOperation.connect
                  ? DeviceEventKind.connected
                  : DeviceEventKind.disconnected,
              demo,
              attempted?.name ?? previous.connected?.name,
            );
          }
        }
      } catch (_) {
        if (operationRef.mounted) {
          state = (
            devices: previous.devices,
            connected: previous.connected,
            attempted: attempted,
            searched: previous.searched,
            busy: null,
            error: operation,
          );
          _recordEvent(
            switch (operation) {
              DeviceOperation.search => DeviceEventKind.searchFailure,
              DeviceOperation.connect => DeviceEventKind.connectFailure,
              DeviceOperation.disconnect => DeviceEventKind.disconnectFailure,
            },
            demo,
            attempted?.name ?? previous.connected?.name,
          );
        }
      } finally {
        if (operationRef.mounted) _pending = null;
      }
    });
    _pending = pending;
    _track(pending);
    return pending;
  }

  void _recordEvent(DeviceEventKind kind, bool demonstration, String? name) {
    ref
        .read(deviceEventsProvider.notifier)
        .append(
          DeviceHistoryEvent(
            time: DateTime.now(),
            kind: kind,
            demonstration: demonstration,
            name: name,
          ),
        );
  }
}
