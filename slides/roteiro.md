# Roteiro de Apresentação — MAE0552 (Teoria da Informação)

**Tema:** *Letras de música estão ficando mais repetitivas? (versão brasileira)*  
**Duração máxima:** 20 minutos (**18 min de fala** + 2 min de transições/perguntas)  
**Slides:** 20 slides (`slides/slides.pdf`)

## Divisão da Equipe

| Pessoa | Apresentador(a) | Bloco | Slides | Tempo-alvo | Acumulado |
| :---: | :--- | :--- | :---: | :---: | :---: |
| **1** | **Fernando Gouveia Lima** | Introdução, Motivação e as 4 Perguntas | 1–3 | 2m30 | 02:30 |
| **2** | **Francisco Nassif Membrive** | O Dataset Vagalume: Origem e Limpeza | 4–6 | 2m30 | 05:00 |
| **3** | **Gabriel Haruo Hanai Takeuchi** | Fundamentos Didáticos de Teoria da Informação | 7–9 | 3m00 | 08:00 |
| **4** | **Gabriela Victor** | Pergunta 1: Gêneros Brasileiros (LZ + Controle) | 10–12 | 2m30 | 10:30 |
| **5** | **Octavio Gomes Carneiro** | Pergunta 2: Clássicos Anos 70 vs. Atual | 13–14 | 2m30 | 13:00 |
| **6** | **Pedro Custodio Bonifacio** | Pergunta 3: Bits/Palavra, Huffman e KL | 15–17 | 2m30 | 15:30 |
| **7** | **Ulisses Paixao Cordeiro** | Pergunta 4 (NCD) e Conclusões | 18–20 | 2m30 | 18:00 |

---

## Roteiro Slide a Slide

### Pessoa 1 — Fernando Gouveia Lima (2m30 | Slides 1–3)

- **Slide 1 (Capa — ~30s):**
  > "Boa noite a todos! Somos o grupo de MAE0552 e hoje vamos investigar uma pergunta curiosa usando as ferramentas de Teoria da Informação: será que as letras das músicas brasileiras estão ficando mais repetitivas? Dividimos a apresentação entre os 7 integrantes em três partes: dados, teoria em linguagem acessível e 4 perguntas empíricas."
- **Slide 2 (Motivação — ~1m00):**
  > "Nossa inspiração veio do estudo de Colin Morris (2017), que analisou 15 mil músicas da Billboard americana entre 1958 e 2017 usando o algoritmo de compressão Lempel-Ziv e descobriu que as letras de 2014 comprimem 22% mais eficientemente do que as de 1960, ou seja, o arquivo comprimido fica 22% menor. A intuição é simples: pense num arquivo `.zip`. Se uma letra repete o mesmo refrão várias vezes, o compressor não escreve tudo de novo — ele cria um atalho dizendo 'repita o trecho anterior'. Quanto mais o arquivo encolhe, mais previsível e repetitiva é a letra."
- **Slide 3 (As 4 Perguntas — ~1m00):**
  > "Trouxemos essa ideia para o português com 4 perguntas concretas, cada uma ligada a um conceito do curso: (1) qual gênero brasileiro comprime mais via Lempel-Ziv; (2) se a geração Pop/Funk/Sertanejo atual é mais repetitiva que os clássicos dos anos 70; (3) quantos bits por palavra e por caractere cada gênero precisa com Entropia, Huffman e Divergência KL; e (4) se o compressor consegue agrupar artistas por gênero sem ler os rótulos via NCD. Passo a palavra ao Francisco, que vai apresentar a base de dados."

---

### Pessoa 2 — Francisco Nassif Membrive (2m30 | Slides 4–6)

- **Slide 4 (Origem e Estrutura — ~50s):**
  > "Obrigado, Fernando! Os dados vieram de um dataset público do Kaggle raspado do portal brasileiro Vagalume. Temos duas tabelas: `artists-data.csv`, com 4.168 artistas e seus gêneros, e `lyrics-data.csv`, com 379.931 letras originais completas — preservando acentos, pontuação e quebras de linha. Cruzamos as duas pela chave `ALink == Link`. Um cuidado importante e transparente: no Vagalume, o gênero é atribuído ao artista, não à faixa individual, então adotamos o gênero principal listado primeiro."
- **Slide 5 (Por que limpar? — ~50s):**
  > "Antes de calcular qualquer fórmula, precisamos evitar 3 armadilhas reais dos dados. Primeira: mais da metade das faixas brutas está em inglês (191.814 músicas), o que distorceria a entropia do português — por isso filtramos `language == 'pt'`. Segunda: removemos marcações técnicas como `[Refrão]` ou `[Instrumental]` sem apagar nenhuma repetição cantada nem os acentos. Terceira: o `zlib` tem um custo fixo de cabeçalho e checksum (um texto vazio já vira 8 bytes), o que faz músicas curtíssimas parecerem incompressíveis; por isso exigimos pelo menos 30 palavras e 150 caracteres."
- **Slide 6 (Funil dos Dados — ~50s):**
  > "Aqui está o funil exato do nosso pipeline de limpeza: saímos de 379.931 faixas brutas, tiramos 77 nulos e 23 duplicatas válidas de link (100 faixas no total), filtramos 157.392 músicas em português, fizemos o *inner join* com os artistas e aplicamos o corte mínimo de comprimento, chegando a **156.210 letras limpas de 2.348 artistas**, espalhadas por 71 gêneros principais — com destaque para Gospel/Religioso (31 mil), Sertanejo (24 mil), Romântico (14 mil) e MPB (12,7 mil). Agora o Gabriel vai traduzir a teoria."

---

### Pessoa 3 — Gabriel Haruo Hanai Takeuchi (3m00 | Slides 7–9)

- **Slide 7 (Surpresa e Entropia de Shannon — ~1m00):**
  > "Obrigado, Francisco! Vamos traduzir os conceitos da matéria para quem nunca viu Teoria da Informação. A **surpresa** $s(x) = -\log_2 p(x)$ mede o quão inesperado é um evento acontecer — ou seja, quanta informação nova uma palavra traz (quanto mais rara, maior a surpresa). Já a **Entropia de Shannon** $H(X)$ é a surpresa média por palavra — em português claro, é o número mínimo de perguntas sim/não necessárias para adivinhar a próxima palavra, dividindo as chances ao meio a cada passo. Vejam o mini-exemplo na tela: na letra 'amor amor amor amor', não há surpresa nenhuma, então não precisa de nenhuma pergunta e $H = 0$ bits/palavra. Já em 'sol mar lua céu', cada palavra tem probabilidade $1/4$: na Pergunta 1 ('Está em `{sol, mar}`?') dividimos 50%/50%, e na Pergunta 2 ('É `sol`?' ou 'É `lua`?') matamos a palavra — sempre 2 perguntas, ou $H = \log_2 4 = 2$ bits/palavra."
- **Slide 8 (Huffman vs. Lempel-Ziv — ~1m00):**
  > "Na prática da compressão, começamos pelo código de **Huffman**: ele conta quantas vezes cada palavra aparece e dá **códigos curtos às mais frequentes** — como trocar `cai` por `0`, `pra` por `10` e `cá` por `11` — sem que nenhum código seja o começo de outro, para ler tudo colado. Isso explica o contraste no topo do slide: do lado esquerdo, o **Teorema da Codificação de Fonte** garante que o Huffman atinge o melhor comprimento médio palavra por palavra ($L^*$), ficando a menos de 1 bit de $H(X)$ — mas tratando cada palavra isolada (*i.i.d.*), sem memória da ordem. Do lado direito, quando consideramos sequências inteiras de $n$ palavras com contexto, o limite real por palavra cai para a **taxa de entropia** $\mathcal{H}(\mathcal{X})$. É aí que entra o **Lempel-Ziv (`zlib`)**, que lê da esquerda para a direita com memória: no exemplo 'cai cai cai pra cá | cai cai cai pra cá', o Huffman transmite a segunda metade inteira de novo (`0 0 0 10 11`); já o Lempel-Ziv substitui o bloco repetido por um ponteiro 'volte 21 caracteres e copie 18', aproximando-se desse limite menor $\mathcal{H}(\mathcal{X})$ quando o texto é longo."
- **Slide 9 (Divergência KL e NCD — ~1m00):**
  > "Por fim, duas métricas de comparação. A **Divergência KL** $D(P\|Q)$ compara duas distribuições: $P$ é a distribuição real das palavras do **estilo** que estamos comprimindo (por exemplo, MPB), e $Q$ é o **dicionário** — o código montado pensando em outro gênero (como Funk). Como $H(P,Q)$ (entropia cruzada) $= H(P)$ (entropia de Shannon) $+ D(P\|Q)$ (divergência de Kullback-Leibler), a KL é literalmente um **pedágio**: quantos bits extras por palavra desperdiçamos além do ideal $H(P)$ por usar o dicionário errado. Vejam no mini-exemplo por que ela é assimétrica: comprimir MPB com o dicionário do Funk custa $3{,}35$ bits extras (porque `'mar'` é comum na MPB, $49\%$, mas rara no Funk, $1\%$); já no sentido contrário, comprimir Funk com o dicionário da MPB custa $4{,}66$ bits extras, pois `'dj'` aparece $79\%$ das vezes no Funk e ganha um código gigante no modelo da MPB. Já a **NCD** compara dois textos inteiros comprimindo juntos contra separados: se os textos são idênticos, $C(xx) \approx C(x)$ e a distância vai a zero (textos diferentes do mesmo estilo ficam no meio do caminho); se não compartilham padrões, $C(xy) \approx C(x)+C(y)$ e a distância vai perto de 1. Passo para a Gabriela mostrar os resultados da Pergunta 1."

---

### Pessoa 4 — Gabriela Victor (2m30 | Slides 10–12)

- **Slide 10 (Pergunta 1: Gêneros — ~55s):**
  > "Obrigada, Gabriel! Aplicando a taxa de compressibilidade $R_c = 1 - C_{\text{zlib}}(x)/|x|$ às 156 mil músicas em português, vemos um gradiente muito claro entre os 13 principais gêneros. O **Funk Carioca** lidera com mediana de **57,3%** de compressão, seguido por Pop (54,5%) e Rap (52,6%). No outro extremo ficam MPB (45,8%), Samba (43,9%) e Pagode (43,8%) — uma diferença de 13,5 pontos percentuais entre o topo e a base."
- **Slide 11 (Controle por Tamanho — ~50s):**
  > "Mas será que isso não é apenas efeito do tamanho das letras, já que textos maiores dão mais histórico para o dicionário do `zlib`? Testamos isso controlando pelo número de palavras. No gráfico da esquerda, as curvas por faixa de comprimento mostram a separação se mantendo; no da direita, olhando só para músicas entre 100 e 250 palavras (76.553 faixas), Pop (56,1%) e Funk Carioca (55,7%) continuam bem acima de MPB (49,5%), Gospel (49,3%) e Sertanejo (47,9%). O gráfico mostra 6 gêneros, mas o teste de Kruskal-Wallis usa os 13: $H = 1.904{,}5$ e $p < 10^{-100}$. Já o **Rap** cai do 3º para o 10º lugar (48,3%): no caso dele, o tamanho das letras explicava boa parte da compressão."
- **Slide 12 (Exemplos Contrastantes na MPB — ~45s):**
  > "Para enxergar o que esses números significam na prática, escolhemos dois exemplos contrastantes reais dentro da própria MPB (entre 100 e 450 palavras, filtrando spam de título). De um lado, 'Parabéns' (Caetano Veloso) repete o mesmo refrão até comprimir **90,7%** — 1.392 bytes viram 129 bytes! Do outro, 'Ela' (Lô Borges) tem narrativa contínua sem refrão repetitivo: 487 bytes caem só para 328 bytes (**32,6%**). Passo a palavra ao Octavio."

---

### Pessoa 5 — Octavio Gomes Carneiro (2m30 | Slides 13–14)

- **Slide 13 (Pergunta 2: Gerações — ~1m15):**
  > "Obrigado, Gabriela! Na Pergunta 2 comparamos 10 clássicos dos anos 70 (3.422 músicas) com 8 nomes atuais (1.207 músicas), já que o Vagalume não traz o ano de cada faixa. No geral, a mediana sobe de **46,9%** para **56,2%**, mais **9,4 pontos**. Mas quando separamos a coorte atual, aparece o detalhe importante: os artistas de **Pop e Funk** ficam em **67,9%**, muito acima dos 46,5% dos clássicos, com $p = 0{,}002$. Já o **Sertanejo atual** fica em **49,4%**, sem diferença dos anos 70, com $p = 0{,}54$. Ou seja, o que vemos é um efeito de **gênero**, do Pop e do Funk, e não uma mudança de época."
- **Slide 14 (Zoom por Artista — ~1m15):**
  > "Quando abrimos os 18 artistas individualmente, descobrimos nuances muito interessantes que a média geral esconde. Quem puxa a geração atual para cima são os artistas de Pop e Funk: Ludmilla (71,5%), Pabllo Vittar (69,3%), Anitta (66,6%) e Luísa Sonza (66,1%). Já duas estrelas do Sertanejo atual — Marília Mendonça (45,8%) e Henrique e Juliano (45,5%) — ficam no mesmo patamar dos anos 70; nossa hipótese, que não testamos, é que as letras delas sejam mais narrativas. E nos anos 70, Jorge Ben Jor (51,6%) e Raul Seixas (51,4%) são os mais repetitivos por conta de seus refrões rítmicos, contra 43,2% de Belchior. Agora o Pedro entra nos bits por palavra e na KL."

---

### Pessoa 6 — Pedro Custodio Bonifacio (2m30 | Slides 15–17)

- **Slide 15 (Pergunta 3: Bits por Palavra e Caracteres — ~55s):**
  > "Obrigado, Octavio! Na Pergunta 3 padronizamos exatamente 200 mil palavras por gênero em 8 gêneros. Para sermos rigorosos com o alfabeto usado, separamos em dois painéis: à esquerda, no alfabeto de palavras, a entropia *i.i.d.* $H(P_g)$ vai de 9,28 (Romântico) a 10,21 bits/palavra (Rap), e o código de Huffman $L^*_g$ fica a apenas 0,03 bit acima de $H$ — verificando exatamente $H \le L^* < H+1$. À direita, no mesmo alfabeto de caracteres do `zlib`, a memória de apenas 1 caractere $H(C_t\mid C_{t-1})$ já corta cerca de 0,9 bit/caractere (de ~4,1 para 3,1–3,3 bits), e o `zlib` com memória longa desce até 2,11 bits/caractere no Funk!"
- **Slide 16 (Matriz KL — ~45s):**
  > "No mapa de calor da Divergência KL calculamos o custo extra em bits/palavra de codificar o gênero da linha $i$ usando o dicionário do gênero da coluna $j$ (sobre o vocabulário união de 44.603 palavras com suavização $\alpha = 10^{-4}$). A diagonal é zero, e o maior choque ocorre ao tentar codificar **Funk Carioca** com o dicionário do **Gospel/Religioso**: **3,31 bits extras por palavra** (contra 2,32 no sentido inverso)! Mas atenção: duas metades do **mesmo** gênero já dão de **0,57 a 0,98 bit**, por causa das palavras raras que aparecem numa amostra e não na outra. Então valores nessa faixa, como Romântico com o dicionário do Sertanejo (0,70), ficam no nível do próprio ruído: mostram alta proximidade, mas não permitem ler 0,70 literalmente como distância pura nem ranquear diferenças pequenas abaixo desse piso."
- **Slide 17 (Assimetria da KL — ~50s):**
  > "O ponto mais bonito da teoria, ligado ao Comentário 2.1 das notas de aula, é que a matriz não é simétrica. O exemplo mais robusto é **Funk vs. MPB**: codificar Funk com o dicionário da MPB custa **2,20 bits extras/palavra**, e o inverso custa **1,96**, por causa de palavras distintivas de cada universo (`mc`, `nois`, `bonde` vs. `amor`, `mar`, `sertão`, `viola`). Essa direção se mantém com qualquer suavização. Mas é preciso cuidado: o valor exato depende da suavização $\alpha$. Rap vs. Gospel dá **2,77 vs. 1,67** com o $\alpha$ que usamos, e com $\alpha = 1$ a assimetria **desaparece** (0,65 vs. 0,66). A lição é comparar direções e ordens de grandeza, não o número exato em bits. Passo para o Ulisses finalizar."

---

### Pessoa 7 — Ulisses Paixao Cordeiro (2m30 | Slides 18–20)

- **Slide 18 (Pergunta 4: Dendrograma NCD — ~45s):**
  > "Obrigado, Pedro! Na última pergunta fizemos um teste extremo: será que o `zlib`, sem saber português e sem ver nenhum rótulo de gênero, consegue agrupar 20 artistas de 5 gêneros diferentes? Concatenamos exatamente 15 KB de letras por artista — para caber na janela de 32 KB do `zlib` ao juntar pares — calculamos todas as distâncias $\text{NCD}(x,y)$ e geramos este dendrograma."
- **Slide 19 (Leitura do Dendrograma — ~55s):**
  > "Cortando a árvore em 5 clusters, o algoritmo alcançou **65,0% de pureza** (bem acima de ~43% por permutação aleatória) e **ARI = 0,377** (onde o acaso vale 0). O resultado é revelador: todos os 4 artistas de **Gospel/Religioso** formam um ramo **100% puro**, e 3 dos 4 artistas de **Funk Carioca** (Ludmilla, Mc Daleste e Mc Livinho) também se isolam em um bloco próprio. Já MPB, Sertanejo tradicional e parte do Rap caem no mesmo ramo central — nossa hipótese, não testada, é que compartilham o vocabulário cotidiano do português —, enquanto Mr. Catra e Haikaiss ficam isolados em clusters unitários. Um cuidado: esses números dependem de quais músicas entram nos blocos de 15 KB. Repetindo o sorteio 5 vezes, o ARI variou de 0,044 a 0,377. O que se mantém é que o **vizinho mais próximo** de cada artista é do mesmo gênero em **65 a 85%** dos casos, contra cerca de 15,8% por acaso."
- **Slide 20 (Síntese e Conclusão — ~50s):**
  > "Para concluir: vimos em 156.210 músicas brasileiras que Funk e Pop lideram a compressibilidade, e continuam no topo mesmo controlando pelo tamanho; a diferença entre gerações vem do Pop e do Funk, porque o Sertanejo atual é tão repetitivo quanto os clássicos dos anos 70, ou seja, é mais gênero do que época; a entropia e a KL quantificam exatamente o custo e a assimetria de trocar vocabulários; e o NCD recupera estilos sem supervisão (o vizinho mais próximo de cada artista é do mesmo gênero em 65 a 85% dos casos). Deixamos registradas três limitações honestas — gênero por artista, coortes escolhidas a dedo que misturam época e gênero, e amostras finitas, que deixam a KL sensível à suavização — e uma lição que une todo o curso de MAE0552: Entropia, Compressão e Divergência KL são três faces da mesma moeda, medindo estrutura e previsibilidade em bits. Muito obrigado!"
