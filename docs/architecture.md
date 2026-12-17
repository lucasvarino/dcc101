# Arquitetura

Nuxt 3 atende a interface. FastAPI publica a API e arquivos. Um processo worker consome a fila persistida em SQLite e compartilha o volume de mídia com a API. O Compose vincula as portas ao loopback, pois o MVP opera localmente sem contas. O navegador acessa DASH diretamente pela API com CORS configurável.

O worker é único. Uma transição condicional no SQLite protege projetos de operações concorrentes. Cada etapa conclui sua própria transação e registra seu tempo. Uma reexecução mantém os resultados das etapas concluídas e retoma a etapa com erro. Revisões individuais preservam as demais narrações e reexecutam apenas planejamento localizado, mixagem e empacotamento. O empacotamento gera diretórios versionados, publicados pelo banco depois de concluídos.

O planejamento trabalha em milissegundos. Ele subtrai da duração do vídeo os intervalos de fala com margens, preserva a ordem dos acontecimentos e escolhe posições que não antecipam o início estimado da ação. A duração obtida do FFprobe determina o ajuste final. A análise de som usa VAD e pode deixar passar sons narrativos que pedem revisão humana.

O MPD tem adaptações de áudio separadas e um EventStream experimental. A faixa mixada é o modo principal. O modo experimental usa eventos despachados pelo dash.js ao receber o MPD e sincroniza o áudio individual ao relógio do vídeo. O protótipo demonstra tecnologias associadas à TV 3.0. A conformidade ABNT NBR 25608 requer validação em receptor compatível.

## Documentação de implementação

- [FastAPI e UploadFile](https://fastapi.tiangolo.com/tutorial/request-files/) e [SQLAlchemy com SQLite](https://docs.sqlalchemy.org/en/20/dialects/sqlite.html)
- [PySceneDetect](https://www.scenedetect.com/api/), [Silero VAD](https://github.com/snakers4/silero-vad) e [Piper](https://github.com/OHF-Voice/piper1-gpl)
- [Gemini vídeo](https://ai.google.dev/gemini-api/docs/video-understanding) e [saída estruturada](https://ai.google.dev/gemini-api/docs/structured-output)
- [FFmpeg DASH](https://ffmpeg.org/ffmpeg-formats.html#dash-2) e [eventos dash.js](https://dashif.org/dash.js/pages/usage/event-handling.html)
- [Nuxt 3](https://nuxt.com/docs/3.x/getting-started/installation), [Tailwind](https://tailwindcss.com/docs/installation/framework-guides/nuxt) e [shadcn-vue](https://www.shadcn-vue.com/docs/installation/nuxt)

## Persistência e sincronização

Os caminhos persistidos são relativos ao diretório de cada projeto. O upload usa um arquivo temporário, que é renomeado depois da validação. WAVs de síntese são reutilizados pelo texto, modelo da voz e velocidade. Respostas Gemini de cenas concluídas ficam em cache por modelo e contexto para retomar análises interrompidas. A regeneração individual pede uma nova análise do segmento correspondente.

A prioridade determina a ordem de reserva das janelas. Dentro de cada janela, o agendamento escolhe a primeira posição possível e respeita as narrações anteriores e posteriores na ordem dos acontecimentos. A síntese tenta uma versão curta se a estimativa ou a duração real exceder o espaço e registra o motivo caso descarte a descrição. Os timestamps do Gemini são relativos ao início do segmento e são convertidos para o relógio do vídeo. Uma revisão fica restrita ao item selecionado e preserva as posições das outras descrições.

A mixagem usa um compressor acionado pela narração e um limitador. O empacotamento segue a duração da fonte e produz H.264 com duas adaptações AAC. O papel DASH `description` e o identificador AudioPurposeCS `1` identificam a faixa mixada. O evento experimental contém JSON com texto, instante e mídia relativa à API. O log indica primeiro a recepção do manifesto e depois o acionamento, quando o modo por eventos está ativo. O player aguarda a renderização da faixa original antes de disparar áudio individual.

A cobertura usa a soma da duração das narrações dividida pela duração do vídeo. A sobreposição usa as interseções da narração com a fala detectada, divididas pela duração narrada. O atraso usa a diferença entre início da narração e início estimado do acontecimento. Os tempos por etapa refletem a última tentativa registrada de cada etapa, e sua soma exclui o tempo na fila. Os totais de descrições refletem a revisão atual. As requisições externas são contadas por chamada tentada.

Para avaliação qualitativa, um avaliador pode comparar cada narração com o trecho de origem e anotar relevância, fidelidade, naturalidade e sincronização percebida. Repetir a avaliação com outra pessoa ajuda a identificar desacordos. O protótipo não atribui notas a esses critérios.
