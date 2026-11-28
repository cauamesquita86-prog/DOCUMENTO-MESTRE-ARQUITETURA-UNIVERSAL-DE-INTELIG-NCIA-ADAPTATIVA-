# Modelos matemáticos

Notação: tarefa de categoria *c* com domínio *d = dom(c)*; conjunto de
candidatos elegíveis *K(c)* = especialistas cujo domínio declarado cobre *c*.

## 1. Função de utilidade

Para uma execução do especialista *k* com qualidade observada *q ∈ [0,1]*,
custo *C* e latência *L*:

$$U = q - \lambda_c\,C - \lambda_l\,L$$

Padrão: λ_c = 0,05 e λ_l = 0,1 (escolhidos *a priori*: 1 unidade de custo
"vale" 5 pontos percentuais de acerto; 1 s de latência, 10 p.p.).
A mesma função é usada pelo roteador e pela métrica `utility` do benchmark,
de modo que o roteador otimiza exatamente o que é medido.

## 2. Roteador adaptativo (estratégia C)

### 2.1 Estatísticas descontadas

Para cada contexto *x ∈ {c, d}* e especialista *k*, mantém-se
sucessos e fracassos descontados *(a_{x,k}, b_{x,k})*. A cada observação *q*
de *k* no contexto *x*:

$$a_{x,j} \leftarrow \gamma\,a_{x,j},\quad b_{x,j} \leftarrow \gamma\,b_{x,j}\quad \forall j$$
$$a_{x,k} \leftarrow a_{x,k} + q,\qquad b_{x,k} \leftarrow b_{x,k} + (1-q)$$

γ ∈ (0, 1] é o fator de desconto. A massa total de evidência converge para
1/(1−γ) (≈ 50 com γ = 0,98): observações antigas perdem peso
geometricamente, o que permite reagir a mudanças. Com γ = 1, recupera-se o
Thompson sampling estacionário. (Esquema equivalente ao *discounted Thompson
sampling*, Raj & Kalyani, 2017.)

Para *q* fracionário (qualidade parcial), a atualização acima é uma
aproximação heurística da atualização Beta-Bernoulli; nas tarefas atuais *q*
é sempre 0 ou 1.

### 2.2 Compartilhamento hierárquico (backoff)

A posterior de qualidade de *k* para a categoria *c* combina o nível da
categoria e, com peso η, o nível do domínio:

$$\alpha_k = 1 + a_{c,k} + \eta\,a_{d,k},\qquad \beta_k = 1 + b_{c,k} + \eta\,b_{d,k}$$

Padrão η = 0,5. Efeito: uma categoria inédita do mesmo domínio (ex.:
`text.vowels`) herda a evidência acumulada em `text.*`, em vez de partir do
prior uniforme Beta(1,1). As evidências do domínio funcionam como
pseudo-observações; a contagem dupla é intencional e limitada por η < 1.

### 2.3 Custo e latência

Estimados por média móvel exponencial com taxa ρ = 0,2, no nível mais
específico disponível (categoria → domínio → valor nominal declarado):

$$\hat C_k \leftarrow (1-\rho)\,\hat C_k + \rho\,C$$

### 2.4 Regra de seleção

$$\theta_k \sim \mathrm{Beta}(\alpha_k, \beta_k),\qquad
k^* = \arg\max_{k \in K(c)} \; \theta_k - \lambda_c \hat C_k - \lambda_l \hat L_k$$

Desempate determinístico pelo nome. No modo `greedy=True`, θ_k é substituído
pela média α_k/(α_k+β_k) (sem exploração; útil para inspeção e testes).

**Propriedades verificadas por testes** (`tests/test_routing.py`):
convergência ao melhor braço em regime estacionário; troca de especialista
após degradação; reação mais lenta sem desconto (γ = 1); preferência pelo
mais barato entre equivalentes; herança de preferência para categoria
inédita; restauração exata do estado.

**Não demonstrado:** limites de arrependimento (regret) para este esquema
combinado com backoff hierárquico. Os resultados de literatura para
Thompson sampling descontado não se aplicam automaticamente.

### 2.5 Detecção de mudança de regime (opcional)

> **Desde a v0.3 (padrão):** δ e λ são multiplicados por `s = max(σ̂, σ_ref)/σ_ref`, com `σ̂ = √(x̄(1−x̄))` (desvio da linha de base do próprio especialista) e `σ_ref = √(0,95·0,05) ≈ 0,218`. Antes de 20 observações usa-se σ = 0,5 (conservador). Observações ausentes (`None`/`NaN`) são ignoradas.
>
> Consequência: especialistas precisos mantêm o comportamento original; especialistas ruidosos precisam de evidência proporcionalmente maior para disparar. Esta é a escolha entre as candidatas avaliadas em sementes de validação: CUSUM normalizado, CUSUM winsorizado e PH escalado. Tabela completa em [benchmarks/results/DETECTOR.md](../benchmarks/results/DETECTOR.md).
>
> O texto abaixo descreve o modo original (`ph_scale_by_variance=False`).


Para cada par (categoria, especialista), um detector Page-Hinkley em forma CUSUM acompanha a qualidade *q*:

$$g^\downarrow \leftarrow \max(0, g^\downarrow + \bar q - q - \delta), \qquad g^\uparrow \leftarrow \max(0, g^\uparrow + q - \bar q - \delta)$$

Há alarme quando *g* > λ, depois de pelo menos 10 observações. Os parâmetros foram fixados *a priori*: δ = 0,05, λ = 4.

No alarme, a evidência do braço na categoria é zerada e a do domínio é multiplicada por 0,5. Essa transferência é parcial: a mudança observada numa categoria não é generalizada integralmente ao domínio.

Propriedades medidas em 200 sequências de 2000 observações:

* taxa de alarmes falsos de **0,16/1000** com p = 0,95 e de **4,9/1000** com p = 0,80;
* atraso médio de detecção de **7** observações numa queda de 0,95→0,30 (máximo de 26).

## 3. Estratégias de referência

* **A — modelo único:** *k\* = g* (generalista) para toda tarefa.
* **B — regras:** *k\* = R(c)* se definido, senão *R(d)*, senão *default*.
* **Oráculo:** *k\* = argmax_k p_k(c, t) − λ_c C_k − λ_l L_k*, onde *p_k(c,t)* é
  a confiabilidade verdadeira e atual. Usa custos e latências nominais
  (esperados), portanto é ótimo em esperança, não em cada realização.

## 4. Métricas

Para *N* tarefas com resultados *o_i*:

* acurácia = (1/N) Σ 1[o_i aprovado]
* custo por tarefa = (1/N) Σ C_i (soma de todas as tentativas)
* latência média e p95 (interpolação linear)
* taxa de erro = fração de tarefas terminadas em exceção
* taxa de recuperação = fração das tarefas que falharam na 1ª tentativa e foram aprovadas depois
* utilidade = acurácia − λ_c·custo_médio − λ_l·latência_média
* overhead de roteamento = tempo de parede médio em `Router.select` (µs; não determinístico)

## 5. Estatística

Cada configuração roda com sementes 0..S−1. Reporta-se a média e a
meia-largura do intervalo de confiança de 95% pela distribuição t de Student
com S−1 graus de liberdade. Para comparar C com B, usa-se a **diferença
pareada por semente** (mesmas tarefas, mesmo ruído), que é a comparação
relevante. A significância usa o teste de permutação pareado exato (2^S inversões de sinal) com correção de Holm dentro de cada família de comparação. Com 10 sementes, o menor p possível é 0,002.
