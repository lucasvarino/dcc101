# Progresso

## Plano incremental

1. Fundação com Compose, persistência, projetos, upload e fila.
2. FFmpeg, PySceneDetect, VAD e janelas temporais.
3. Gemini, Piper, planejamento e verificação com duração real.
4. Mixagem, DASH, descritores, exportações e EventStream.
5. Interface de projetos, processamento, timeline, edição e player.
6. Recepção de eventos, modo experimental, métricas e testes.

## Entregas concluídas

| Fase | Entrega |
| --- | --- |
| Fundação | Monorepo, Docker Compose, API, SQLite, fila local e upload validado. |
| Multimídia | Metadados e conversão via FFmpeg, cenas PySceneDetect, quadros, VAD e janelas livres. |
| IA | Provedores intercambiáveis, Gemini com JSON validado, Piper pt-BR, agendamento e duração medida. |
| Streaming | Faixas original, de narração e mixada, exportações, MPD, segmentos e eventos. |
| Interface | Projetos, etapas com retomada, timeline, player, edição individual e painel técnico. |
| Avaliação | Métricas automáticas, testes, roteiro de demonstração e documentação de limites. |

## Verificações em 26 de novembro de 2026

- Seis testes passaram no backend. Cobrem limites de upload, planejamento, margens, duração, fala, geração de segmentos e eventos, distribuição de arquivos, falhas e revisões.
- O frontend passou na checagem TypeScript e no build de produção com Node 22 no Docker.
- O teste no navegador enviou o vídeo de exemplo pela interface, reproduziu MPEG-DASH, recebeu dois eventos, alternou de faixa na posição de 4 s e salvou uma revisão. No modo por eventos, verificou reprodução a 1,5×, pausa e busca.
- O Piper sintetizou uma frase pt-BR e o Silero detectou a fala produzida. Os dois modelos também carregaram na imagem Docker com dependências de IA.
- O adaptador Gemini enviou vídeo inline e esquema JSON em um teste com transporte HTTP simulado.
- A conformidade com a ABNT NBR 25608 requer avaliação em receptor compatível.
- O Compose iniciou API, worker e frontend em portas alternativas. O vídeo de demonstração completou as 14 etapas e gerou uma adaptação de vídeo, duas de áudio e dois eventos. O navegador recebeu os dois eventos no build de produção e acionou a narração experimental.
- A página de detalhes apresentou uma coluna e largura sem rolagem horizontal no teste de tela estreita.

## Teste com a API Gemini

O pipeline real concluiu as 14 etapas para o vídeo sintético de oito segundos com `gemini-3.5-flash-lite`. Foram três requisições à API, duas descrições posicionadas, 7,757 s de narração em português sintetizada pelo Piper e dois eventos no MPD. O tempo somado das etapas foi de 21,759 s. O clipe original tinha áudio silencioso, por isso a sobreposição com fala foi zero neste teste.

A primeira descrição registrou o deslocamento do quadrado laranja sobre fundo azul. A segunda identificou o retângulo verde-claro, mas omitiu seu movimento e atribuiu um tom azul ao fundo verde-escuro. O processamento foi concluído com êxito e o resultado ilustra uma limitação de fidelidade visual.
