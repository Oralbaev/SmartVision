import '../domain/agent_models.dart';
import 'agent_cancellation.dart';
import 'ai_provider.dart';
import 'tool_registry.dart';

enum AgentActivity { thinking, executingTool }

abstract interface class AiAgentService {
  bool get isAvailable;

  Future<AgentReply> run(
    AgentRequest request, {
    required AgentCancellation cancellation,
    void Function(AgentActivity)? onActivity,
    ToolConfirmation? confirmTool,
  });
}

/// Coordinates a mobile turn while the backend owns the model tool loop.
class AgentOrchestrator implements AiAgentService {
  const AgentOrchestrator(this._provider, this._tools);

  static const _maxMobileCalls = 8;

  final AiProvider _provider;
  final ToolExecutor _tools;

  @override
  bool get isAvailable => _provider.isAvailable;

  @override
  Future<AgentReply> run(
    AgentRequest request, {
    required AgentCancellation cancellation,
    void Function(AgentActivity)? onActivity,
    ToolConfirmation? confirmTool,
  }) async {
    cancellation.throwIfCancelled();
    if (request.text.trim().isEmpty || request.locale.trim().isEmpty) {
      throw const AgentError(
        AgentErrorCode.invalidRequest,
        'A user message and locale are required.',
      );
    }
    if (!isAvailable) throw AgentError.unavailable;

    onActivity?.call(AgentActivity.thinking);
    cancellation.throwIfCancelled();
    var response = await _provider.startTurn(
      request,
      mobileTools: List.unmodifiable(_tools.registry.availableMobileTools),
      cancellation: cancellation,
    );

    final handledCalls = <String>{};
    while (response is AgentToolRequest) {
      final AgentToolRequest(:continuation, :call) = response;
      cancellation.throwIfCancelled();
      if (continuation.trim().isEmpty ||
          call.id.trim().isEmpty ||
          handledCalls.length >= _maxMobileCalls ||
          !handledCalls.add(call.id)) {
        throw const AgentError(
          AgentErrorCode.invalidResponse,
          'The backend returned an invalid or repeated tool request.',
        );
      }
      onActivity?.call(AgentActivity.executingTool);
      final result = await _tools.execute(
        call,
        cancellation: cancellation,
        confirm: confirmTool,
      );
      cancellation.throwIfCancelled();
      onActivity?.call(AgentActivity.thinking);
      cancellation.throwIfCancelled();
      response = await _provider.resumeTurn(
        continuation: continuation,
        callId: call.id,
        result: result,
        cancellation: cancellation,
      );
    }

    cancellation.throwIfCancelled();
    if (response case AgentReply(:final text) when text.trim().isNotEmpty) {
      return response;
    }
    throw const AgentError(
      AgentErrorCode.invalidResponse,
      'The backend returned an empty assistant reply.',
    );
  }
}
