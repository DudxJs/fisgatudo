# Changelog

## [2.1.1] - 2027-01-01
### Correções
- Regravar a ordem não troca mais a posição das pastas
- Detecta e corrige pastas numeradas gravadas fora de ordem
- Windows: a tela é limpa por completo, sem restos da anterior
- Mesmos símbolos e animações em todas as plataformas
- Enter apertado durante o carregamento não pula mais a próxima tela
- Não recomenda correção quando a ordem já está certa; juntar subpastas nunca é recomendado

## [2.1.0] - 2026-12-29
### Novidades
- Serviço Diagnóstico de Ordenação Multimídia (opção `o`)
- Renumeração, tags, playlist M3U8, junção de pastas e ordem de diretório FAT/exFAT
- Simulação, verificação, relatório e desfazer
- Testes automatizados
- Correção recomendada indicada; prévia curta no Termux
- Suporte a músicas na raiz do pendrive (FAT/exFAT)

## [2.0.1] - 2026-12-28
### Correções
- Mensagem correta para o bloqueio anti-robô do YouTube
- Playlists baixam um item por vez, com pausas, e param ao detectar o bloqueio
- Nome da música ou vídeo atual visível durante o download

### Novidades
- Suporte opcional a `cookies.txt`

## [2.0.0] - 2026-12-28
### Mudanças
- Menu numerado substituído por "cole o link"
- Telas que se limpam a cada etapa

### Novidades
- Nomes de arquivo sem códigos
- Playlists com 3 downloads simultâneos
- Vídeos sempre em MP4 (com FFmpeg)
- Título, criador, duração e site antes de baixar
- Opções de acordo com o que o link oferece
- Playlists detectadas automaticamente
- Nova tentativa e lista dos itens que falharam

## [1.0.0] - 2026-12-27
- Primeira versão

[2.1.1]: https://github.com/DudxJs/fisgatudo/compare/v2.1.0...v2.1.1
[2.1.0]: https://github.com/DudxJs/fisgatudo/compare/v2.0.1...v2.1.0
[2.0.1]: https://github.com/DudxJs/fisgatudo/compare/v2.0.0...v2.0.1
[2.0.0]: https://github.com/DudxJs/fisgatudo/compare/v1.0.0...v2.0.0
[1.0.0]: https://github.com/DudxJs/fisgatudo/releases/tag/v1.0.0
