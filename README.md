# AudioCena

Prova de conceito acadêmica de geração automática de audiodescrição em português brasileiro. A interface Nuxt recebe vídeos MP4 e acompanha o pipeline executado por um worker FastAPI/Python. O resultado é reproduzido por dash.js, com faixa original, faixa mixada com audiodescrição e sinalização experimental por MPEG-DASH Event Streams.

## Executar com Docker Compose

Requisitos: Docker com Compose v2. Para gerar o vídeo de exemplo no host, instale também FFmpeg.

### Demonstração sem credenciais

```sh
cp .env.example .env
```

No arquivo `.env`, defina:

```dotenv
PROVIDER_MODE=demo
BACKEND_REQUIREMENTS=requirements.txt
```

```sh
docker compose up --build -d
sh scripts/demo-video.sh storage/demo.mp4
```

Abra [AudioCena](http://127.0.0.1:3000) e use **Adicionar vídeo** para enviar `storage/demo.mp4`. A API documenta suas rotas em [Swagger UI](http://127.0.0.1:8000/docs).

O modo demonstração usa uma descrição genérica para cada cena, assume ausência de fala e sintetiza um tom de teste. O FFmpeg, a detecção de cenas, os arquivos de mídia, as exportações e o player executam de verdade. A interface identifica o modo e a origem dos resultados.

### Audiodescrição com IA

Crie o `.env` a partir de `.env.example` se ainda não existir. Configure `PROVIDER_MODE=real`, `BACKEND_REQUIREMENTS=requirements-ai.txt` e uma chave própria em `GEMINI_API_KEY`. O modelo padrão é `gemini-3.5-flash-lite`. Use `GEMINI_MODEL` para selecionar outro modelo com entrada de vídeo e saídas estruturadas. Use uma chave com acesso ao modelo no projeto Gemini. [Ficha oficial do Gemini 3.5 Flash-Lite](https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash-lite)

```sh
docker compose build api
docker compose run --rm --no-deps worker python -m piper.download_voices --data-dir /data/voices pt_BR-faber-medium
docker compose up --build -d
```

O `backend/Dockerfile` fixa `torch==2.8.0` e `torchaudio==2.8.0`. O PyTorch 2.16, lançado em 16/12/2026, removeu `torch.jit.load`, usado pelo Silero VAD, e a etapa "Detectar fala" falhava com `module 'torch.jit' has no attribute 'load'`. Se esse erro aparecer em um build antigo, reconstrua com `docker compose build --no-cache api` e use "Reexecutar etapa" no projeto.

O Piper carrega `/data/voices/pt_BR-faber-medium.onnx` e o arquivo `.onnx.json` correspondente. Para selecionar outra voz pt-BR, baixe os dois arquivos para `storage/voices` e configure `PIPER_VOICE` com o caminho no contêiner. O Silero usa o áudio local e os pesos distribuídos com o pacote. O modo real envia os segmentos silenciosos e o contexto textual ao Gemini. A chave fica no ambiente da API e do worker. Para avaliar o modo real depois do modo demonstração, crie um projeto novo.

`docker compose logs -f worker` mostra o processamento. `docker compose down` para os contêineres e conserva os dados em `storage`.

## Desenvolvimento local e testes

A execução direta foi preparada para Python 3.12, Node.js 22 LTS e FFmpeg com libx264. O backend também requer FFprobe no PATH. Execute os comandos a partir da raiz. Em Windows, use Compose ou WSL para o exemplo de shell.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
pip install -r backend/requirements-dev.txt
PYTHONPATH=backend pytest -q backend/tests
npm --prefix frontend ci
npm --prefix frontend run typecheck
npm --prefix frontend run build
```

Para desenvolvimento sem Docker, use três terminais. Se existir um `.env` para Docker, as variáveis passadas nos comandos substituem a configuração relevante.

```sh
PROVIDER_MODE=demo STORAGE_DIR=storage PYTHONPATH=backend \
  .venv/bin/python -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
```

```sh
PROVIDER_MODE=demo STORAGE_DIR=storage PYTHONPATH=backend .venv/bin/python -m app.jobs
```

```sh
npm --prefix frontend run dev -- --host 127.0.0.1
```

Para usar a IA na execução direta, instale antes `pip install torch==2.8.0 torchaudio==2.8.0` (versões compatíveis com o Silero VAD), depois `backend/requirements-ai.txt`, configure a chave localmente e passe `PIPER_VOICE=storage/voices/pt_BR-faber-medium.onnx` ao worker. Mantenha as mesmas configurações da API e do worker durante o processamento. Use um worker por diretório de armazenamento. Caso altere o endereço externo do frontend ou da API, ajuste `CORS_ORIGINS` e `NUXT_PUBLIC_API_BASE`. Em Compose, configure `API_PORT` e `FRONTEND_PORT` se as portas padrão estiverem ocupadas. Atualize `PUBLIC_API_BASE` com o novo endereço da API e `CORS_ORIGINS` com a origem da interface.

## Roteiro de demonstração

1. Abra um projeto concluído. Confirme as duas cenas do exemplo nas marcas de 0 s e 4 s. A timeline permite navegar pelas cenas, fala, janelas disponíveis e narrações.
2. Reproduza o vídeo em **Original** e alterne para **Com audiodescrição**. A posição atual continua na mesma linha temporal.
3. Em **Técnico**, confira os dois eventos recebidos pelo player e o manifesto. Ative **Por eventos (experimental)** e volte ao início ou à segunda cena para ver o registro de acionamentos. Teste pausa, busca e velocidade.
4. Edite uma descrição, aguarde o reempacotamento e baixe os resultados pelo painel técnico. A cena, a análise dos outros planos e as outras narrações permanecem disponíveis.

## Configuração e limites

- `MAX_UPLOAD_MB` e `MAX_DURATION_MS` controlam os limites de 250 MB decimais e cinco minutos por padrão.
- `MAX_SCENE_MS` define a duração máxima de um segmento enviado ao Gemini. O conteúdo inline tem limite interno de 15 MB por segmento.
- `VAD_THRESHOLD`, `SPEECH_MARGIN_BEFORE_MS`, `SPEECH_MARGIN_AFTER_MS`, `MIN_GAP_MS` e `MAX_DELAY_MS` ajustam a detecção e o planejamento.
- `SPEECH_SPEED` controla a velocidade de síntese. Já a velocidade do player afeta a reprodução do vídeo e da narração por eventos.
- O player exige suporte do navegador a Media Source Extensions e às faixas H.264/AAC empacotadas.
- O arquivo SQLite e a mídia ficam no volume local. Resultados versionados acumulam-se até a exclusão do projeto e mantêm os segmentos de sessões de reprodução abertas durante uma revisão.
- A aplicação foi projetada para VOD e loopback, com armazenamento local e sem autenticação. O esquema `urn:project:audio-description:2026` é experimental. Conformidade com a ABNT NBR 25608 exige validação em receptor compatível.
- O Silero estima presença de fala. Sons significativos, precisão do Gemini e percepção da sincronização precisam de avaliação humana.

Consulte [Arquitetura](docs/architecture.md) e [Registro de progresso](docs/progress.md) para decisões, verificações e limitações.