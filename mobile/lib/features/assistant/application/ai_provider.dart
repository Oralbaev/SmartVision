import '../domain/agent_models.dart';
import '../domain/tool_models.dart';
import 'agent_cancellation.dart';

/// Mobile API boundary for an authenticated SmartVision backend.
abstract interface class AiProvider {
  bool get isAvailable;

  Future<AgentResponse> startTurn(
    AgentRequest request, {
    required List<ToolDefinition> mobileTools,
    required AgentCancellation cancellation,
  });

  Future<AgentResponse> resumeTurn({
    required String continuation,
    required String callId,
    required ToolResult result,
    required AgentCancellation cancellation,
  });
}

class UnavailableAiProvider implements AiProvider {
  const UnavailableAiProvider();

  @override
  bool get isAvailable => false;

  @override
  Future<AgentResponse> startTurn(
    AgentRequest request, {
    required List<ToolDefinition> mobileTools,
    required AgentCancellation cancellation,
  }) => _unavailable(cancellation);

  @override
  Future<AgentResponse> resumeTurn({
    required String continuation,
    required String callId,
    required ToolResult result,
    required AgentCancellation cancellation,
  }) => _unavailable(cancellation);

  Future<AgentResponse> _unavailable(AgentCancellation cancellation) async {
    cancellation.throwIfCancelled();
    throw AgentError.unavailable;
  }
}
