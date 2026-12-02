# Jarvis

Assistente pessoal de IA para Windows, com backend Python (FastAPI) e interface em React.

> **Nome:** o assistente se chama **Jarvis**. Se quiser outro nome, troque em **Painel (tecla A) → Configurações → Nome do assistente**;
> o nome novo vale na tela, na voz e na palavra de ativação, e ele continua atendendo por “Jarvis” também.

> **Status atual:** Etapas 1–5 operacionais (núcleo, chat com IA, voz, palavra de ativação, aplicativos e janelas).
> Ainda pendentes: gestão de arquivos, memória de longo prazo, automação de navegador, visão e rotinas. Veja [docs/ROADMAP.md](docs/ROADMAP.md).
> **Tudo funciona sem pagar nada e sem programas externos:** IA embutida (llama.cpp + Qwen2.5), voz neural gratuita (Edge TTS + Piper local) e reconhecimento de fala do navegador.

## Como usar

A tela principal mostra só o núcleo do assistente. O painel completo fica escondido.

| Ação | Como |
|---|---|
| Abrir/fechar o painel | Tecla **A**, ou diga **“Jarvis, aparecer painel”** / **“Jarvis, esconder painel”** |
| Falar com o Jarvis | Ligue o microfone (botão à esquerda da barra) e diga **“Jarvis, …”** |
| Só chamar | **“Jarvis”** → ele responde “À sua disposição” e espera o pedido |
| Continuar a conversa | Depois que ele responde, você tem alguns segundos para falar sem repetir “Jarvis” |
| Interromper a fala | Diga **“Jarvis”** (ou “Jarvis, para”) ou aperte **Esc** |
| Digitar | Enter ou **/** foca o campo de texto |
| Silenciar a voz dele | Botão do alto-falante ao lado da barra |

**Repertório:** são mais de 50 frases prontas, que respondem na hora sem passar pela IA. Elas cobrem aplicativos, música e volume, lembretes e timers, pesquisas, pastas e janelas, estado do computador, hora e data, contas, bloquear, desligar ou reiniciar o PC e conversa. A lista completa, com um botão para experimentar cada frase, fica em **Painel (tecla A) → Comandos**. Qualquer outra frase vai para a IA, que entende conversa livre.

Alguns exemplos:
- “Jarvis, me lembra de beber água em 20 minutos”, “Jarvis, timer de 5 minutos”, “Jarvis, me lembra amanhã às 9h de pagar a conta”
- “Jarvis, pausa”, “Jarvis, próxima música”, “Jarvis, volume em 40”, “Jarvis, mudo”
- “Jarvis, pesquisa receita de bolo”, “Jarvis, toca lo-fi no YouTube”
- “Jarvis, abre a pasta Downloads”, “Jarvis, minimiza tudo”, “Jarvis, alterna para o VS Code”
- “Jarvis, quanto é 20% de 150?”, “Jarvis, que horas são?”, “Jarvis, o que está pesando no PC?”
- “Jarvis, desliga o computador” (pede confirmação e dá 30 s para cancelar), “Jarvis, bloqueia a tela”

Os lembretes ficam salvos e o JARVIS avisa falando na hora; se ele estiver desligado no horário, avisa assim que for ligado.

### Voz

- **Fala, em duas camadas gratuitas:**
  1. **Edge TTS (online):** vozes neurais da Microsoft (Antonio, Francisca, Thalita), as mais humanas. A Microsoft às vezes limita o uso; quando isso acontece o JARVIS troca sozinho para a voz local.
  2. **Piper (local):** voz neural que roda no seu PC, sem internet e sem limites. A voz **Faber** é baixada pelo `install.bat`; **Cadu** e **Jeff** podem ser baixadas com um clique em Configurações → Voz.
  - Vozes online disponíveis: **Antonio, Francisca e Thalita** (brasileiras) e **Andrew, Brian, Ava e Emma** (multilíngues, falam português com leve sotaque). Estas são todas as vozes brasileiras gratuitas que a Microsoft oferece.
  A voz do navegador (robótica) só é usada se as duas falharem; nesse caso aparece um aviso. Em **Painel → Configurações → Voz** você vê qual voz está em uso e ajusta motor, voz, velocidade, tom e volume.
- **Fala natural:** a resposta é falada frase a frase (ele começa a falar enquanto prepara o resto), e siglas, unidades e caminhos de pasta são convertidos para soar bem.
- **Escuta:** reconhecimento de fala do **Chrome ou Edge** (gratuito). Nesses navegadores, o áudio é transcrito pelos servidores do Google/Microsoft. O Firefox não tem esse recurso.
- **Núcleo reativo:** enquanto o JARVIS fala, o orbe reage à voz real dele; enquanto você fala, reage ao seu microfone.
- Na primeira vez, o navegador pede permissão do microfone. Se o som não sair, clique uma vez na tela (regra de reprodução automática dos navegadores).

### Aplicativos

**Comandos diretos (instantâneos, funcionam até sem IA):**

| Você diz | O que acontece |
|---|---|
| “Jarvis, abrir Spotify” / “abre o Spotify” / “pode abrir o Spotify pra mim?” | Abre o Spotify e confirma |
| “Jarvis, abre o Chrome e o Discord” | Abre os dois |
| “Jarvis, abre o YouTube” | Sem app com esse nome, abre o site |
| “Jarvis, fecha o Spotify” | Fecha normalmente (o app pode pedir para salvar) |
| “Jarvis, fecha o Chrome que travou” | Encerra à força, **depois de você confirmar** na tela |

Ele entende variações de fala (“espotifai”, “crome”, “zap”, “vs code”) e encontra também os apps da **Microsoft Store** (Spotify, WhatsApp, Netflix…). Pedidos que não são comandos diretos seguem para a IA.

O JARVIS abre programas do Menu Iniciar (com apelidos como “chrome”, “vs code”, “calculadora”), confere se o processo realmente iniciou, alterna/minimiza/maximiza janelas e fecha aplicativos. O fechamento forçado de um programa travado pede confirmação. Terminais, PowerShell, editor de registro e desinstaladores são bloqueados; adicione outros em `JARVIS_BLOCKED_APPS`.

### Também incluído

- Chat com IA e *tool calling* real, histórico em SQLite, monitoramento real do sistema (CPU, RAM, disco, rede, processos).
- Segurança: três níveis de permissão, confirmação para ações sensíveis, argumentos validados, tempo limite, diretórios permitidos, auditoria e remoção de segredos dos logs.

## Requisitos

| Item | Versão |
|---|---|
| Windows | 10 ou 11 |
| Python | 3.12 ou superior (marque “Add to PATH”) |
| Node.js | 18 LTS ou superior |
| IA | Embutida e gratuita (baixada pelo install.bat); OpenAI opcional |

## Instalação

1. Extraia a pasta `jarvis-ai` (por exemplo, em `C:\Users\voce\jarvis-ai`).
2. Dê dois cliques em **`install.bat`**. Ele verifica Python e Node, cria `backend\.venv`, instala as dependências e abre a configuração.
3. Na configuração, escolha a IA embutida (gratuita) e os diretórios permitidos. O download do modelo (1 a 2 GB) acontece uma única vez.

## Configuração da IA

A IA roda **no seu computador, gerenciada pelo próprio JARVIS**: ele baixa o motor oficial do **llama.cpp** (licença MIT, ~30 MB), inicia esse motor escondido e o encerra junto com o backend, usando modelos **Qwen2.5** (licença Apache 2.0). O pacote oficial escolhe sozinho a versão compatível com o seu processador, o que evita o erro `0xc000001d` (instrução ilegal). Não há programa para instalar ou abrir, conta, chave ou pagamento, e depois do download funciona **sem internet**.

- O `install.bat` instala a biblioteca e baixa o modelo certo para a sua memória RAM:

| Sua RAM | Modelo | Download |
|---|---|---|
| 12 GB ou mais | `qwen2.5-3b` (conversa melhor, usa ferramentas com mais precisão) | 2,1 GB |
| Menos de 12 GB | `qwen2.5-1.5b` (mais leve e rápido) | 1,1 GB |

- Também dá para baixar e trocar o modelo em **Painel → Configurações → Inteligência artificial**, ou com `scripts\download_model.bat`.
- A primeira resposta depois de ligar o JARVIS demora alguns segundos a mais (o modelo está sendo carregado); as seguintes são mais rápidas.
- Comandos diretos (“Jarvis, abrir Spotify”) funcionam mesmo antes de o modelo ser baixado.
- Opcional e pago: rode `setup_env.bat` e escolha **OpenAI** para usar a API da OpenAI.

## Inicialização

- **`start.bat`** inicia backend (`127.0.0.1:8765`) e frontend (`127.0.0.1:5173`), **verifica se os dois responderam** e abre o navegador.
- **`stop.bat`** encerra apenas os processos que o `start.bat` registrou (confere PID e horário de início, para nunca encerrar outro programa que tenha reaproveitado o PID).
- Logs: `data\logs\` (`jarvis.log`, `backend.err.log`, `frontend.err.log`).

## Configuração de áudio

O microfone e a saída de som usados são os padrões do Windows (Configurações → Sistema → Som). Ajuste voz, velocidade, volume e o tempo do modo conversa em **Painel → Configurações**.

## Testes

```bat
cd backend
.venv\Scripts\python -m pytest
```

Cobrem: validação de caminhos, redação de segredos, confirmações, registro de ferramentas (validação, permissões, timeout, erros), laço de raciocínio com cliente de IA falso, API REST e WebSocket.

### Trocar o nome do assistente

Abra o painel (tecla **A**) → **Configurações** → **Nome do assistente**, digite o nome e clique em **Salvar nome**.
O nome fica salvo em `data/assistant.json` e passa a valer na tela, nas respostas faladas e na palavra de ativação.
Também dá para definir o padrão em `JARVIS_ASSISTANT_NAME` no `.env`. “Jarvis” continua funcionando como chamado alternativo.

## Solução de problemas

| Sintoma | Causa provável / solução |
|---|---|
| `install.bat` diz que o Python não foi encontrado | Instale o Python 3.12+ marcando “Add to PATH” e reabra o terminal. |
| Interface mostra **OFFLINE** | O backend não está rodando. Veja `data\logs\backend.err.log`. |
| “IA offline” | Nenhuma IA configurada. Rode `setup_env.bat` e reinicie. |
| `WinError 0xc000001d` / “instrução ilegal” | A biblioteca antiga não era compatível com o seu processador. Rode `install.bat` de novo: ele instala o motor oficial, que funciona em qualquer CPU. |
| Download do modelo falha (“falha na operação de descriptografia”, conexão interrompida) | O download agora continua de onde parou: rode `scripts\download_model.bat` de novo ou clique em **Tentar de novo**. Se o antivírus inspeciona HTTPS, desative essa verificação durante o download. Plano B: **Baixar pelo navegador** e depois **Importar do Downloads** (Configurações → Inteligência artificial). |
| “falta baixar o modelo de IA” | Painel → Configurações → Inteligência artificial → Baixar (ou `scripts\download_model.bat`). |
| Resposta muito lenta | Escolha o modelo `qwen2.5-1.5b` em Configurações; feche programas pesados. |
| “A chave da OpenAI foi recusada” | Chave inválida ou revogada. |
| “limite de uso ou cota” | Sem créditos ou limite de requisições na conta OpenAI. |
| Porta 8765 ou 5173 em uso | Altere `JARVIS_PORT` no `.env` ou encerre o programa que usa a porta. |
| `start.bat` diz que já está em execução | Rode `stop.bat`. Se o arquivo de PIDs ficou órfão, apague `data\jarvis.pids.json`. |
| Microfone não liga / “permissão negada” | Clique no cadeado da barra de endereço → Microfone → Permitir. Use Chrome ou Edge. |
| JARVIS não fala | Clique uma vez na tela; confira o botão do alto-falante e o volume em Configurações. |
| Só aparece uma voz / avisos de versão | A pasta `backend` está desatualizada. Extraia de novo o zip inteiro (mantendo `backend\.env`), rode `install.bat` e reinicie. |
| Algo não funciona | Abra **Painel → Configurações → Diagnóstico**: ele testa cada parte e diz como resolver. |
| Voz robótica | Veja em Configurações → Voz qual motor está em uso. Se for “voz do navegador”, rode `install.bat` de novo (instala o Piper e baixa a voz local) e reinicie. |
| Não abriu o programa | Diga o nome como aparece no Menu Iniciar ou procure em Painel → Aplicativos. |
| Temperatura indisponível | O psutil não lê sensores no Windows; isso é informado com transparência. |

## Documentação

- [Arquitetura](docs/ARCHITECTURE.md)
- [Como adicionar novas ferramentas](docs/ADDING_TOOLS.md)
- [Roadmap e status das etapas](docs/ROADMAP.md)
