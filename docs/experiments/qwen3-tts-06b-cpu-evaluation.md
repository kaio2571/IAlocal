# Qwen3-TTS 0.6B Base — avaliação experimental CPU

## Objetivo

Comparar o Qwen3-TTS 12Hz 0.6B Base com o Kokoro-82M já homologado, usando a voz Kokoro `pf_dora` como referência e a mesma frase de teste em português brasileiro.

Esta avaliação **não** habilita download automático, não altera `SUPPORTED_ADAPTERS`, não instala o Qwen no Zyphon e não altera o runtime ativo.

## Modelo e licença

- Repositório: `Qwen/Qwen3-TTS-12Hz-0.6B-Base`
- Implementação: `QwenLM/Qwen3-TTS`
- Variante: Base 0.6B, clonagem de voz
- Licença do projeto/modelo: Apache-2.0 (confirmar também os metadados do snapshot no momento da aquisição)
- Código upstream fixado no teste: `022e286b98fbec7e1e916cb940cdf532cd9f488e`
- Revisão do checkpoint: resolvida para um commit imutável no início de cada execução e registrada no relatório

## Desenho do experimento

1. O smoke de produção do IAlocal baixa, verifica, prepara e executa o Kokoro `pf_dora`.
2. O Kokoro gera a frase de comparação e uma referência em WAV mono PCM16, 24 kHz.
3. O teste instala um ambiente PyTorch CPU-only separado do runtime do Agent.
4. O Qwen3-TTS 0.6B Base é baixado para cache temporário, carregado com `device_map=cpu`, FP32 e atenção eager.
5. O Qwen clona a referência `pf_dora`, usando o texto de referência, e gera a mesma frase de comparação.
6. O teste registra revisão, tamanho de pesos, tempo de download/carga/síntese, duração do áudio, real-time factor, pico RSS, memória livre inicial e hashes SHA-256 dos WAVs.
7. As duas amostras e os relatórios são publicados como artefato do GitHub Actions por 14 dias.

## Critérios para avaliação

- **Compatibilidade:** importação, carregamento e síntese CPU sem CUDA/ROCm.
- **Memória:** carga concluída sem ultrapassar a memória disponível do runner; o Zyphon precisa de uma medição separada.
- **Velocidade:** medir RTF (tempo de síntese dividido pela duração gerada). RTF menor que 1 indica mais rápido que tempo real.
- **Qualidade:** ouvir Kokoro e Qwen lado a lado, comparando pronúncia PT-BR, timbre, prosódia, pausas, inteligibilidade e artefatos. Os números de RTF não medem qualidade perceptiva.
- **Integridade:** registrar a revisão imutável do Hub e os hashes SHA-256 dos arquivos de áudio produzidos.

## Limitações

- O CI roda em CPU x86-64 de runner hospedado; não reproduz o i5-12400F nem mede a RX 5700 XT.
- Esta etapa não valida aceleração AMD/Vulkan/ROCm.
- A referência é uma voz sintetizada pelo Kokoro, não uma gravação de pessoa real.
- A comparação automática mede desempenho e integridade; a escolha de qualidade exige audição humana.
- O teste usa FP32 por compatibilidade conservadora. Quantização/FP16/otimização CPU só devem ser estudadas depois de obter uma baseline funcional.

## Decisão

Qwen3-TTS só poderá ser proposto como adaptador instalável após:
- teste CPU concluído no CI;
- comparação auditiva favorável;
- benchmark no Zyphon, com RAM, latência, RTF e estabilidade medidos;
- revisão de dependências/licenças;
- testes do ciclo download → preparação → síntese → desinstalação;
- ativação protegida por opt-in e sem substituir o Kokoro automaticamente.
