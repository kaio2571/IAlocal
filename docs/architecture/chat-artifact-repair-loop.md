# IAlocal — ciclo adaptativo de geração e reparo de artefatos

## Objetivo

A geração de arquivos não deve terminar no primeiro defeito encontrado, mas também não pode publicar conteúdo que falhou na validação. O modelo individual pode realizar até duas tentativas de reparo orientadas pelos diagnósticos mais recentes, independentemente da categoria do defeito reparável. O limite é fixo; falhas de infraestrutura não acionam reparo. O artefato só é liberado depois de passar novamente pela validação independente.

## Fluxo

1. **Planejamento e geração:** o modelo recebe o pedido original e o JSON Schema do artefato.
2. **Validação estática:** o Agent verifica estrutura, sintaxe, nomes, referências entre arquivos e contratos de saída.
3. **Validação dinâmica:** quando exigida pelo tipo de artefato, o Chromium isolado executa a aplicação e verifica interações observáveis.
4. **Reparo limitado:** somente falhas explicitamente classificadas como reparáveis podem disparar uma nova geração. A mensagem contém códigos e diagnósticos dos validadores, com até 640 caracteres por achado; não retransmite o código-fonte rejeitado nem aceita instruções embutidas nos achados. O modelo individual pode executar até duas correções: cada nova tentativa recebe os achados atuais, inclusive quando a correção anterior resolve um erro e revela outro, como um placeholder remanescente.
5. **Revalidação:** o resultado corrigido passa novamente pelo mesmo release gate independente.
6. **Entrega:** somente um resultado aprovado é enviado como completo e persistido na Biblioteca.

## Limites e segurança

- Máximo de duas tentativas automáticas de reparo no modelo individual para qualquer falha classificada como reparável (três gerações no total, incluindo a inicial). A equipe de cinco especialistas mantém sua política própria de uma tentativa de reparo.
- Não há relaxamento de critérios para obter aprovação.
- Falhas de infraestrutura, como Chromium indisponível, não são tratadas como defeitos de código e não disparam reparo.
- A versão anterior e os checkpoints persistidos não são substituídos por uma geração reprovada.
- A saída continua limitada pelos orçamentos de contexto, tokens e tempo já definidos pelo Agent.
- A falha final preserva a causa inicial, os diagnósticos de cada reparo e os achados da validação final.
- O reparo não constitui prova de funcionamento: apenas a reexecução independente pode aprovar as verificações previstas.

## Observabilidade

A interface recebe a etapa repairing, registra se houve reparo e apresenta os achados de validação quando a tentativa não é suficiente. Taxa de geração estimada durante o streaming permanece identificada como estimativa; métricas reais só são confirmadas com os contadores e duração finais fornecidos pelo runtime.

## Validação

Os testes unitários cobrem classificação de falhas, normalização de evidências, reparo individual, limite global de duas tentativas de reparo e preservação do histórico de diagnósticos, diferenciação entre SyntaxError e outros erros do navegador, não repetição em falhas de infraestrutura e preservação dos diagnósticos após esgotamento.

O Chromium real continua sendo o critério de validação funcional. CI e testes simulados não substituem homologação física no Zyphon com o modelo instalado e a versão atual do Agent.

## Licença

Este documento e as alterações associadas integram o IAlocal, distribuído sob GPL-3.0. Consulte o arquivo LICENSE do repositório para os termos completos.
