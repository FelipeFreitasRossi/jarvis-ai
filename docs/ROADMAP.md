# Roadmap e status

| Etapa | Escopo | Status |
|---|---|---|
| 1 | Estrutura, backend, frontend, interface principal | ✅ Concluída |
| 2 | Comunicação com IA, chat funcional, tool calling | ✅ Concluída |
| 3 | Reconhecimento e síntese de voz | ✅ Fala neural (Edge TTS, gratuita) com reserva na voz do navegador; escuta pelo reconhecimento do Chrome/Edge |
| 4 | Palavra-chave “Jarvis” contínua, interrupção da fala | ✅ Inclui modo conversa e comandos de painel por voz. Pendente: opção 100% offline (faster-whisper + openWakeWord) e seleção de dispositivos |
| 5 | Controle do Windows: aplicativos, janelas, arquivos | 🟡 Aplicativos, janelas, pastas e sites prontos; criar/mover/copiar/renomear arquivos pendente |
| 6 | Memória de longo prazo + tela de gerenciamento | ⏳ Pendente |
| 7 | Automação de navegador (Playwright) | ⏳ Pendente |
| 8 | Painel de monitoramento completo | 🟡 Parcial: métricas, processos, rede, discos e conectividade já são reais; faltam aplicativos abertos, serviços do JARVIS e histórico de automações |
| 9 | Visão computacional (tela sob demanda, webcam opcional) | ⏳ Pendente |
| 10 | Rotinas automatizadas e agentes especializados | ⏳ Pendente (perfis de agentes já existem) |
| 11 | Segurança completa, testes e documentação | 🟡 Parcial: base de segurança, auditoria e testes já existem; faltam autenticação local para configurações sensíveis e edição de configurações pela interface |

## Etapas 1–2: verificação

- Testes de segurança (caminhos, redação, confirmações): executados e aprovados no ambiente de desenvolvimento.
- Testes do registro de ferramentas, do motor de IA (cliente falso), da API e do WebSocket: escritos; rode `python -m pytest` em `backend` após o `install.bat`.
- Frontend: todos os módulos compilam e as importações resolvem; execute `npm run build` para a checagem de tipos completa.

## Dependências externas previstas

| Recurso | Dependência | Alternativa sem custo |
|---|---|---|
| Chat / raciocínio | OpenAI API (paga, opcional) | **IA embutida: llama.cpp + Qwen2.5 dentro do backend (padrão, gratuita, offline)** |
| Transcrição | Whisper API (paga) | **Reconhecimento do navegador (em uso, gratuito)**; faster-whisper local planejado |
| Palavra-chave | — | openWakeWord ou Vosk (local) |
| Síntese de voz | **Edge TTS (em uso, gratuito, online)** | **Piper local (em uso como reserva automática)**; voz do navegador como último recurso |
| Visão | modelo multimodal (pago) | OCR local + OpenCV para tarefas simples |
| Temperatura | sensores do hardware | LibreHardwareMonitor (WMI) |
