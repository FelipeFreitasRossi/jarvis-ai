# Arquitetura

```
┌──────────────────────────── Frontend (React + Vite) ────────────────────────────┐
│  useJarvis (WebSocket + REST)  →  Overview · Conversas · Agentes · Logs · Config │
└───────────────────────────────┬──────────────────────────────────────────────────┘
                                │  /ws (eventos)   /api (REST)   — proxy do Vite
┌───────────────────────────────▼──────────── Backend (FastAPI) ───────────────────┐
│ api/ws.py ─── EventBus ◄── metrics_loop (psutil, a cada 2 s)                     │
│     │                                                                            │
│     ▼                                                                            │
│ ai/engine.py  JarvisEngine ── persona ── histórico (memory/conversations.py)     │
│     │  laço: modelo → tool_calls → registry.execute → resultado → modelo …       │
│     ▼                                                                            │
│ ai/tools.py   ToolRegistry: validação Pydantic → permissão → confirmação         │
│               → timeout → execução → auditoria (ActionLog)                       │
│     │                                                                            │
│     ├─ monitoring/tools.py   (agente SYSTEM, nível SAFE)                         │
│     ├─ computer/   (Etapa 5)   browser/ (Etapa 7)   vision/ (Etapa 9) …          │
│     ▼                                                                            │
│ security/  permissions · paths (PathGuard) · redact                              │
│ database/  SQLAlchemy + SQLite (data/jarvis.db)                                  │
└──────────────────────────────────────────────────────────────────────────────────┘
```

## Princípios

1. **A IA nunca executa código arbitrário.** Ela só chama ferramentas registradas; cada uma tem um modelo Pydantic de argumentos, um nível de permissão, um agente dono e um tempo limite.
2. **Verificar, não presumir.** O laço devolve o resultado real de cada ferramenta ao modelo antes da resposta final; a persona instrui a só declarar uma tarefa concluída após verificar.
3. **Falhas são contidas.** Exceções de ferramentas viram mensagens de erro para o modelo; a auditoria nunca derruba a execução; a ausência da API Key não impede o restante do sistema.
4. **Local por padrão.** O backend escuta apenas em `127.0.0.1` e o WebSocket recusa origens desconhecidas.

## Níveis de permissão

| Nível | Exemplos | Comportamento |
|---|---|---|
| `SAFE` | métricas, consultas | executa direto |
| `CONTROLLED` | abrir programa, criar arquivo | executa direto se habilitada |
| `SENSITIVE` | excluir, enviar, alterar contas, admin | **exige confirmação** na interface; sem resposta em 90 s = negado |

Toda execução (inclusive negadas, bloqueadas e com timeout) é registrada em `action_logs` com argumentos já redigidos.

## Protocolo WebSocket

Cliente → servidor: `chat`, `confirm`, `cancel`, `ping`.
Servidor → cliente: `hello`, `state`, `message`, `tool_started`, `tool_finished`, `confirmation_request`, `confirmation_resolved`, `metrics`, `error`, `pong`.

## Agentes

`agents/profiles.py` define CORE, SYSTEM, WEB, VISION, DEVELOPER e MEMORY. Cada ferramenta declara seu agente. Nesta fase o CORE enxerga as ferramentas de todos os agentes ativos; a delegação a sub-planejadores especializados entra na Etapa 10, sem criar agentes para operações simples.

## Persistência

- `conversations` / `messages`: memória de curto prazo (as últimas `JARVIS_AI_HISTORY_MESSAGES` mensagens entram no contexto).
- `action_logs`: auditoria.
- Memória de longo prazo com histórico de alterações: Etapa 6.
