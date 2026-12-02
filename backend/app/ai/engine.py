"""Motor de raciocínio: laço de tool calling com a OpenAI API.

Fluxo por solicitação:
  1. Persiste a mensagem do usuário.
  2. Monta contexto (persona + histórico recente).
  3. Chama o modelo com as ferramentas disponíveis.
  4. Executa as ferramentas pedidas (validadas, com permissão e timeout),
     devolve os resultados ao modelo e repete até haver resposta final
     ou atingir o limite de etapas.
  5. Persiste e publica a resposta.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import uuid
from typing import Any, Protocol

from app.agents.profiles import active_agent_ids
from app.ai import skills
from app.ai.routing import is_conversational  # noqa: F401  (usado em _reason)
from app.ai.local_llm import EmbeddedChatClient, LocalLLM
from app.ai.persona import system_prompt
from app.core.config import DATA_DIR
from app.ai.tools import ToolContext, ToolRegistry
from app.core.config import Settings
from app.core.events import AssistantState, EventBus
from app.memory import conversations as store
from app.security.permissions import ConfirmationManager, PermissionLevel

log = logging.getLogger(__name__)

NO_KEY_MESSAGE = (
    "Meu cérebro de inteligência artificial ainda não está pronto: falta baixar o modelo de IA. "
    "Aperte A, vá em Configurações e clique em Baixar no modelo de IA. É gratuito e roda no seu computador. "
    "Enquanto isso, comandos como abrir e fechar programas já funcionam."
)

EXTERNAL_MISSING_MESSAGE = (
    "A IA externa não está configurada. Rode setup_env.bat e escolha a IA embutida gratuita, "
    "ou informe uma chave de API."
)

_THINK = re.compile(r"<think>.*?</think>", re.S | re.I)


def _clean(text: str | None) -> str | None:
    """Remove blocos de raciocínio que alguns modelos locais (ex.: Qwen3) incluem na resposta."""
    if text is None:
        return None
    return _THINK.sub("", text).strip()


class ChatClient(Protocol):
    async def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> dict[str, Any]:
        """Retorna {"content": str|None, "tool_calls": [{"id","name","arguments"}]}"""


class OpenAIChatClient:
    def __init__(self, settings: Settings):
        from openai import AsyncOpenAI  # import tardio: o app sobe mesmo sem o pacote configurado

        # Servidores locais (Ollama) não exigem chave, mas o SDK precisa de um valor não vazio.
        kwargs: dict[str, Any] = {
            "api_key": settings.openai_api_key or "local",
            "timeout": float(settings.ai_timeout_seconds),
            "max_retries": 1 if settings.ai_is_local else 2,
        }
        if settings.openai_base_url:
            kwargs["base_url"] = settings.openai_base_url
        self._client = AsyncOpenAI(**kwargs)
        self._model = settings.openai_model

    async def complete(self, messages, tools):
        kwargs: dict[str, Any] = {"model": self._model, "messages": messages}
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"
        resp = await self._client.chat.completions.create(**kwargs)
        msg = resp.choices[0].message
        return {
            "content": _clean(msg.content),
            "tool_calls": [
                {"id": tc.id, "name": tc.function.name, "arguments": tc.function.arguments}
                for tc in (msg.tool_calls or [])
            ],
        }


class JarvisEngine:
    def __init__(
        self,
        settings: Settings,
        registry: ToolRegistry,
        bus: EventBus,
        confirmations: ConfirmationManager,
        client: ChatClient | None = None,
    ):
        self.settings = settings
        self.registry = registry
        self.bus = bus
        self.confirmations = confirmations
        self._client = client
        self._lock = asyncio.Lock()
        self._client_error: str | None = None
        self.local = LocalLLM(
            DATA_DIR / "models",
            model_id=settings.local_model,
            n_ctx=settings.llm_ctx,
            n_threads=settings.llm_threads or None,
        )

    # ----------------------------------------------------------------- estado
    @property
    def client(self) -> ChatClient | None:
        if self._client is not None:
            return self._client
        if self.settings.embedded_ai:
            st = self.local.status()
            return EmbeddedChatClient(self.local) if st["package"] and self.local.active_model() and not self.local.error else None
        if self.settings.ai_available and self._client_error is None:
            try:
                self._client = OpenAIChatClient(self.settings)
            except Exception as exc:  # pacote ausente, configuração inválida...
                self._client_error = str(exc)
                log.error("Não foi possível inicializar o cliente de IA: %s", exc)
        return self._client

    def status(self) -> dict[str, Any]:
        available = self.client is not None
        if self.settings.embedded_ai and self._client is None:
            st = self.local.status()
            return {
                "available": available,
                "provider": "embutida (llama.cpp)",
                "model": st["model"] or "nenhum baixado",
                "reason": None if available else st["reason"],
                "loading": st["loading"],
            }
        return {
            "available": available,
            "provider": "servidor compatível" if self.settings.ai_is_local else "openai",
            "model": self.settings.openai_model,
            "reason": None if available else (self._client_error or "IA externa não configurada."),
        }

    def warmup_prompt(self, with_tools: bool = True) -> str:
        from app.ai.local_llm import build_prompt

        tools = self.registry.openai_tools(active_agent_ids()) if with_tools else []
        system = system_prompt([t["function"]["name"] for t in tools])
        return build_prompt([{"role": "system", "content": system}], tools).rsplit("<|im_start|>assistant", 1)[0]

    def warmup(self) -> None:
        """Pré-processa os dois prompts fixos (conversa e ferramentas), cada um em um slot do motor."""
        self.local.warmup(self.warmup_prompt(with_tools=False))
        self.local.warmup(self.warmup_prompt(with_tools=True))

    # ------------------------------------------------------------- execução
    async def handle(self, text: str, conversation_id: int | None = None, source: str = "text") -> dict[str, Any]:
        text = (text or "").strip()
        if not text:
            return {"conversation_id": conversation_id, "content": ""}

        conv_id = await asyncio.to_thread(store.ensure_conversation, conversation_id, text)
        user_msg = await asyncio.to_thread(store.add_message, conv_id, "user", text, source)
        await self.bus.publish("message", user_msg)

        # Comandos diretos (abrir apps, volume, lembretes…) rodam na hora,
        # mesmo que a IA esteja ocupada pensando em outra pergunta.
        try:
            reply = await self._direct_command(text, conv_id)
        except asyncio.CancelledError:
            raise
        if reply is not None:
            return await self._finish(conv_id, reply, source)

        if self._lock.locked():
            await self.bus.publish("info", {"message": "Ainda estou pensando na pergunta anterior; respondo esta em seguida."})

        async with self._lock:
            try:
                if self.client is None:
                    reason = self.status().get("reason")
                    if not self.settings.embedded_ai:
                        reply = EXTERNAL_MISSING_MESSAGE
                    elif "baixad" in (reason or ""):
                        reply = NO_KEY_MESSAGE
                    else:
                        reply = f"Minha inteligência artificial está indisponível: {reason}"
                    await self.bus.set_state(AssistantState.ERROR, "IA indisponível")
                else:
                    reply = await self._reason(conv_id)
            except asyncio.CancelledError:
                reply = "Operação cancelada."
                await self._finish(conv_id, reply, source)
                raise
            except Exception as exc:
                log.exception("Falha no raciocínio")
                reply = (f"Tive um problema na minha IA embutida: {exc}" if self.settings.embedded_ai
                         else _friendly_error(exc, self.settings.ai_is_local))
                await self.bus.set_state(AssistantState.ERROR, str(exc)[:200])

            return await self._finish(conv_id, reply, source)

    async def _finish(self, conv_id: int, reply: str, source: str) -> dict[str, Any]:
        msg = await asyncio.to_thread(store.add_message, conv_id, "assistant", reply, source)
        await self.bus.publish("message", msg)
        if self.bus.state is not AssistantState.ERROR:
            await self.bus.set_state(AssistantState.ONLINE)
        else:
            # mantém o alerta visível por um instante e volta ao normal
            asyncio.get_running_loop().call_later(4, lambda: asyncio.ensure_future(self.bus.set_state(AssistantState.ONLINE)))
        return msg

    async def _reason(self, conv_id: int) -> str:
        assert self.client is not None
        agents = active_agent_ids()
        history = await asyncio.to_thread(store.recent_messages, conv_id, self.settings.ai_history_messages)
        last_user = next((m["content"] for m in reversed(history) if m["role"] == "user"), "")
        # Perguntas de conversa não precisam das ~30 ferramentas: o prompt fica bem menor e a resposta sai mais rápido.
        tools = [] if is_conversational(last_user) else self.registry.openai_tools(agents)
        tool_names = [t["function"]["name"] for t in tools]
        streaming = getattr(self.client, "supports_streaming", False)
        stream_id = uuid.uuid4().hex[:10]
        messages: list[dict[str, Any]] = [{"role": "system", "content": system_prompt(tool_names)}]
        messages += [{"role": m["role"], "content": m["content"]} for m in history if m["role"] in ("user", "assistant")]

        ctx = ToolContext(
            confirm=self._confirm,
            audit=lambda entry: asyncio.to_thread(store.write_audit, entry),
            conversation_id=conv_id,
            default_timeout=self.settings.tool_timeout_seconds,
        )

        for step in range(1, self.settings.ai_max_steps + 1):
            await self.bus.set_state(AssistantState.THINKING, f"Etapa {step}")
            if streaming:
                async def on_delta(text: str, _seg=step) -> None:
                    await self.bus.publish("delta", {"stream_id": stream_id, "segment": _seg, "text": text, "conversation_id": conv_id})
                result = await self.client.complete(messages, tools, on_delta=on_delta)
            else:
                result = await self.client.complete(messages, tools)
            calls = result.get("tool_calls") or []

            if not calls:
                if streaming:
                    await self.bus.publish("delta_end", {"stream_id": stream_id, "segment": step, "conversation_id": conv_id})
                return (result.get("content") or "").strip() or "Concluído."

            messages.append({
                "role": "assistant",
                "content": result.get("content"),
                "tool_calls": [
                    {"id": c["id"], "type": "function", "function": {"name": c["name"], "arguments": c["arguments"] or "{}"}}
                    for c in calls
                ],
            })

            for call in calls:
                await self.bus.set_state(AssistantState.EXECUTING, call["name"])
                await self.bus.publish("tool_started", {"id": call["id"], "name": call["name"], "conversation_id": conv_id})
                outcome = await self.registry.execute(call["name"], call["arguments"], ctx)
                await self.bus.publish("tool_finished", {
                    "id": call["id"], "name": call["name"], "ok": outcome["ok"],
                    "error": outcome.get("error"), "conversation_id": conv_id,
                })
                messages.append({
                    "role": "tool",
                    "tool_call_id": call["id"],
                    "content": json.dumps(outcome, ensure_ascii=False, default=str)[:12000],
                })

        return (
            "Atingi o limite de etapas para esta solicitação sem chegar a uma conclusão verificada. "
            "Pode reformular ou dividir a tarefa?"
        )

    def _tool_runner(self, conv_id: int | None):
        ctx = ToolContext(
            confirm=self._confirm,
            audit=lambda entry: asyncio.to_thread(store.write_audit, entry),
            conversation_id=conv_id,
            default_timeout=self.settings.tool_timeout_seconds,
        )

        async def run(name: str, args: dict[str, Any]) -> dict[str, Any]:
            call_id = f"direct-{name}-{id(args)}"
            await self.bus.set_state(AssistantState.EXECUTING, name)
            await self.bus.publish("tool_started", {"id": call_id, "name": name, "conversation_id": conv_id})
            out = await self.registry.execute(name, args, ctx)
            await self.bus.publish("tool_finished", {"id": call_id, "name": name, "ok": out["ok"],
                                                     "error": out.get("error"), "conversation_id": conv_id})
            return out

        return run

    async def _direct_command(self, text: str, conv_id: int) -> str | None:
        try:
            return await skills.handle(text, self._tool_runner(conv_id))
        except Exception:
            log.exception("Falha no comando direto; repassando para a IA")
            return None

    async def run_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """Executa uma ferramenta a pedido da interface, com as mesmas regras da IA."""
        ctx = ToolContext(
            confirm=self._confirm,
            audit=lambda entry: asyncio.to_thread(store.write_audit, {**entry, "agent": "ui"}),
            default_timeout=self.settings.tool_timeout_seconds,
        )
        await self.bus.set_state(AssistantState.EXECUTING, name)
        try:
            return await self.registry.execute(name, arguments, ctx)
        finally:
            await self.bus.set_state(AssistantState.ONLINE)

    async def _confirm(self, tool: str, summary: str, args: dict[str, Any], level: PermissionLevel) -> bool:
        await self.bus.set_state(AssistantState.EXECUTING, "Aguardando confirmação")

        async def notify(payload: dict[str, Any]) -> None:
            await self.bus.publish("confirmation_request", payload)

        approved = await self.confirmations.request(tool, summary, args, level, notify)
        await self.bus.publish("confirmation_resolved", {"tool": tool, "approved": approved})
        return approved


def _friendly_error(exc: Exception, local: bool = False) -> str:
    name = type(exc).__name__
    text = str(exc).lower()
    if local:
        if "connection" in name.lower() or "connect" in text:
            return "Não consegui falar com o servidor de IA configurado. Rode setup_env.bat e escolha a IA embutida gratuita."
        if "timeout" in name.lower():
            return "O modelo local demorou demais para responder. Experimente um modelo menor ou aumente JARVIS_AI_TIMEOUT no .env."
        if "not found" in text or "404" in text:
            return "O modelo configurado não foi encontrado no servidor de IA."
        if "does not support tools" in text:
            return "Este modelo local não suporta ferramentas. Use um modelo como qwen3:8b ou qwen3:4b."
    if "authentication" in name.lower() or "401" in text or "invalid api key" in text:
        return "A chave da OpenAI foi recusada. Verifique a OPENAI_API_KEY em backend/.env."
    if "ratelimit" in name.lower() or "429" in text or "quota" in text:
        return "A OpenAI recusou a solicitação por limite de uso ou cota. Verifique seu plano e tente novamente em instantes."
    if "connection" in name.lower() or "timeout" in name.lower():
        return "Não consegui me conectar ao serviço de IA. Verifique sua conexão com a internet."
    if "notfound" in name.lower() or "model" in text and "not" in text:
        return "O modelo configurado em OPENAI_MODEL não está disponível para sua conta."
    return f"Encontrei um erro inesperado ao processar sua solicitação ({name}). Os detalhes estão nos logs."
