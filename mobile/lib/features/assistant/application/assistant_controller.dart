import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../domain/agent_models.dart';
import '../domain/tool_models.dart';
import 'agent_cancellation.dart';
import 'agent_orchestrator.dart';
import 'ai_provider.dart';
import 'assistant_tools.dart';
import 'conversation_manager.dart';
import 'tool_registry.dart';

enum AssistantPhase {
  idle,
  listening,
  thinking,
  executingTool,
  speaking,
  awaitingConfirmation,
  error,
  unavailable,
}

typedef AssistantState = ({
  AssistantPhase phase,
  ConversationSession session,
  ToolCall? pendingTool,
  AgentError? error,
});

final aiProvider = Provider<AiProvider>((ref) => const UnavailableAiProvider());

final assistantToolRegistryProvider = Provider<ToolRegistry>(
  (ref) => createAssistantToolRegistry(),
);

final aiAgentServiceProvider = Provider<AiAgentService>((ref) {
  return AgentOrchestrator(
    ref.watch(aiProvider),
    ToolExecutor(ref.watch(assistantToolRegistryProvider)),
  );
});

final assistantProvider = NotifierProvider<AssistantController, AssistantState>(
  AssistantController.new,
);

class AssistantController extends Notifier<AssistantState> {
  final _conversation = ConversationManager();
  AgentCancellation? _operation;
  Completer<bool>? _confirmation;

  @override
  AssistantState build() {
    final service = ref.watch(aiAgentServiceProvider);
    ref.onDispose(() {
      cancel();
      _operation = null;
      _confirmation = null;
    });
    return (
      phase: service.isAvailable
          ? AssistantPhase.idle
          : AssistantPhase.unavailable,
      session: _conversation.session,
      pendingTool: null,
      error: service.isAvailable ? null : AgentError.unavailable,
    );
  }

  void startSession() {
    if (_operation != null) return;
    _conversation.startSession();
    final available = ref.read(aiAgentServiceProvider).isAvailable;
    _settle(available ? null : AgentError.unavailable);
  }

  /// Runs one text turn at a time. The active turn must settle before retrying.
  Future<void> send(String text, {required String locale}) async {
    if (_operation != null || text.trim().isEmpty) return;
    final service = ref.read(aiAgentServiceProvider);
    final operationRef = ref;
    final cancellation = _operation = AgentCancellation();
    final request = AgentRequest(
      session: _conversation.session,
      text: text.trim(),
      locale: locale,
    );

    bool isActive() =>
        operationRef.mounted &&
        identical(_operation, cancellation) &&
        !cancellation.isCancelled;

    AgentError? failure;
    try {
      _setPhase(AssistantPhase.thinking);
      final reply = await service.run(
        request,
        cancellation: cancellation,
        onActivity: (activity) {
          if (isActive()) {
            _setPhase(switch (activity) {
              AgentActivity.thinking => AssistantPhase.thinking,
              AgentActivity.executingTool => AssistantPhase.executingTool,
            });
          }
        },
        confirmTool: (call) async {
          if (!isActive()) return false;
          final decision = _confirmation = Completer<bool>();
          _setPhase(AssistantPhase.awaitingConfirmation, pendingTool: call);
          final approved = await decision.future;
          if (isActive()) _setPhase(AssistantPhase.executingTool);
          return approved;
        },
      );
      if (isActive()) _conversation.recordTurn(request, reply);
    } on AgentError catch (error) {
      if (error.code != AgentErrorCode.cancelled) failure = error;
    } catch (_) {
      failure = const AgentError(
        AgentErrorCode.requestFailed,
        'The assistant request failed.',
      );
    } finally {
      if (operationRef.mounted && identical(_operation, cancellation)) {
        _operation = null;
        _confirmation = null;
        _settle(
          cancellation.isCancelled
              ? (service.isAvailable ? null : AgentError.unavailable)
              : failure,
        );
      }
    }
  }

  void confirmTool(ToolCall call, {required bool approved}) {
    if (identical(state.pendingTool, call)) _completeConfirmation(approved);
  }

  void cancel() {
    _operation?.cancel();
    _completeConfirmation(false);
  }

  void _completeConfirmation(bool approved) {
    final confirmation = _confirmation;
    if (confirmation != null && !confirmation.isCompleted) {
      confirmation.complete(approved);
    }
  }

  void _settle(AgentError? error) {
    final phase = switch (error?.code) {
      null => AssistantPhase.idle,
      AgentErrorCode.unavailable => AssistantPhase.unavailable,
      _ => AssistantPhase.error,
    };
    _setPhase(phase, error: error);
  }

  void _setPhase(
    AssistantPhase phase, {
    ToolCall? pendingTool,
    AgentError? error,
  }) {
    state = (
      phase: phase,
      session: _conversation.session,
      pendingTool: pendingTool,
      error: error,
    );
  }
}
