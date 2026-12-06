import 'dart:async';

import '../domain/agent_models.dart';
import '../domain/tool_models.dart';
import 'agent_cancellation.dart';

typedef ToolHandler = FutureOr<ToolResult> Function(
  ToolArguments arguments,
  AgentCancellation cancellation,
);

typedef ToolConfirmation = Future<bool> Function(ToolCall call);

class ToolBinding {
  const ToolBinding(this.run, {this.unavailableReason});

  final ToolHandler run;

  /// Returns a reason when the current device, permissions or data are missing.
  final String? Function()? unavailableReason;
}

class ToolRegistry {
  ToolRegistry(
    Iterable<ToolDefinition> definitions, {
    Map<String, ToolBinding> mobileBindings = const {},
  }) : _bindings = Map.unmodifiable(mobileBindings) {
    for (final definition in definitions) {
      if (_definitions.containsKey(definition.name)) {
        throw ArgumentError('Duplicate tool: ${definition.name}');
      }
      _definitions[definition.name] = definition;
    }
    for (final name in _bindings.keys) {
      if (_definitions[name]?.target != ToolTarget.mobile) {
        throw ArgumentError('Invalid mobile binding: $name');
      }
    }
  }

  final _definitions = <String, ToolDefinition>{};
  final Map<String, ToolBinding> _bindings;

  Iterable<ToolDefinition> get definitions => _definitions.values;

  String? unavailableReason(String name) {
    final definition = _definitions[name];
    if (definition == null) return 'This tool is unknown.';
    if (definition.target == ToolTarget.backend) {
      return 'This tool runs on the backend.';
    }
    final binding = _bindings[name];
    if (binding == null) return 'This tool has no mobile integration.';
    return binding.unavailableReason?.call();
  }

  Iterable<ToolDefinition> get availableMobileTools =>
      definitions.where((tool) => unavailableReason(tool.name) == null);
}

class ToolExecutor {
  const ToolExecutor(this.registry);

  final ToolRegistry registry;

  Future<ToolResult> execute(
    ToolCall call, {
    required AgentCancellation cancellation,
    ToolConfirmation? confirm,
  }) async {
    cancellation.throwIfCancelled();
    final definition = registry._definitions[call.name];
    if (definition == null) {
      return const ToolResult.unavailable('This tool is unknown.');
    }
    final arguments = definition.validate(call.arguments);
    if (arguments == null) {
      return const ToolResult.invalidArguments(
        'Arguments do not match the tool schema.',
      );
    }
    try {
      final unavailable = registry.unavailableReason(call.name);
      if (unavailable != null) return ToolResult.unavailable(unavailable);
      if (definition.requiresConfirmation) {
        final approved =
            confirm != null &&
            await Future.any([
              confirm(call),
              cancellation.whenCancelled.then((_) => false),
            ]);
        cancellation.throwIfCancelled();
        if (!approved) {
          return const ToolResult.rejected('The tool call was not approved.');
        }
        final unavailable = registry.unavailableReason(call.name);
        if (unavailable != null) return ToolResult.unavailable(unavailable);
      }
      cancellation.throwIfCancelled();
      final result = await registry._bindings[call.name]!.run(
        arguments,
        cancellation,
      );
      cancellation.throwIfCancelled();
      return result;
    } on AgentError catch (error) {
      if (error.code == AgentErrorCode.cancelled) rethrow;
      cancellation.throwIfCancelled();
      return const ToolResult.failed('The mobile tool failed.');
    } catch (_) {
      cancellation.throwIfCancelled();
      return const ToolResult.failed('The mobile tool failed.');
    }
  }
}
