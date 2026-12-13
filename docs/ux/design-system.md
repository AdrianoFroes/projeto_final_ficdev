# Design system — Assistente Inteligente SEPLAG-MT

> Issue #19 · Squad Experiência · versão 0.1 (F0) · 12/12/2026
> Protótipo acadêmico. Desde a #121, segue a paleta e a tipografia do **manual de marca do Governo de MT (abril/2026)**
> e mostra a logo SEPLAG + Governo de MT, **sempre** com a faixa "Protótipo acadêmico — não é canal oficial" (§8).
> Decisão da Maria Luiza (13/12/2026), pendente de validação da Gabriele antes do deploy.
> Código: `web/estilo/` (tokens, CSS, preferências) e `web/componentes/`. Tema: `.streamlit/config.toml`.
> Acessibilidade: [`acessibilidade.md`](acessibilidade.md). Telas: `wireframes.md` (PR #89).

## 1. Princípios

1. Contraste medido, não estimado: todo par de cores tem teste em `tests/unit/web/test_web_tokens.py`.
2. Cor nunca é o único sinal: situação, prazo e erro têm **ícone + palavra** (RNF-UX-01).
3. Só CSS e componentes nativos do Streamlit. Nada de JS próprio: idioma, link de salto e foco programático esperam o ADR #85.
4. O tema (`config.toml`) é fixo e claro. Tamanho do texto e alto contraste são **camadas de CSS** por cima (tela S20).

## 2. Paleta e contraste medido

Razão de contraste WCAG 2.2 (luminância relativa, calculada em `web/estilo/tokens.py`, sem biblioteca externa). Mínimos: texto 4,5:1 (1.4.3); bordas, componentes e foco 3:1 (1.4.11, 2.4.13).

### 2.1 Camada normal (tema claro)

| Token | Hex | Uso |
|---|---|---|
| `texto` | `#1B2430` | texto do corpo |
| `texto_suave` | `#4A5563` | `st.caption`, ajudas, apoio |
| `fundo` | `#FFFFFF` | página |
| `fundo_secundario` | `#F1F4F8` | barra lateral, cartões |
| `primaria` | `#232C77` | botão primário, links (azul institucional do manual: C100 M90 Y0 K20, Pantone 2758C) |
| `texto_sobre_primaria` | `#FFFFFF` | texto do botão primário |
| `borda` | `#6B7785` | borda de campos e botões |
| `foco` | `#0B57D0` | anel de foco |
| `sucesso` / `fundo_sucesso` | `#1B6B3A` / `#E8F0EB` | sucesso, SLA "No prazo" |
| `atencao` / `fundo_atencao` | `#8A4B00` / `#F3EDE6` | atenção, SLA "Vence em até 2 dias" |
| `erro` / `fundo_erro` | `#B3261E` / `#F7E9E8` | erro, SLA "Prazo vencido" |
| `info` / `fundo_info` | `#232C77` / `#E9EAF3` | informação |
| `neutro` / `fundo_neutro` | `#4A5563` / `#EEF1F4` | situações encerradas |

| Par (primeiro plano / fundo) | Uso | Razão | Mínimo |
|---|---|---:|---:|
| texto / fundo | corpo | 15,65 | 4,5 |
| texto / fundo_secundario | barra lateral | 14,19 | 4,5 |
| texto_suave / fundo | caption, ajudas | 7,58 | 4,5 |
| texto_suave / fundo_secundario | caption na barra lateral | 6,87 | 4,5 |
| texto_sobre_primaria / primaria | **texto branco no botão primário** | 12,37 | 4,5 |
| link / fundo | links | 12,37 | 4,5 |
| link / fundo_secundario | links na barra lateral | 11,21 | 4,5 |
| sucesso / fundo | texto de sucesso | 6,54 | 4,5 |
| atencao / fundo | texto de atenção | 6,80 | 4,5 |
| erro / fundo | texto de erro | 6,54 | 4,5 |
| info / fundo | texto informativo | 12,37 | 4,5 |
| neutro / fundo | situação neutra | 7,58 | 4,5 |
| sucesso / fundo_sucesso | selo de sucesso | 5,64 | 4,5 |
| atencao / fundo_atencao | selo de atenção | 5,85 | 4,5 |
| erro / fundo_erro | selo de erro | 5,53 | 4,5 |
| info / fundo_info | selo informativo | 10,32 | 4,5 |
| neutro / fundo_neutro | selo neutro | 6,69 | 4,5 |
| texto / fundo_sucesso | corpo do `st.success` | 13,49 | 4,5 |
| texto / fundo_atencao | corpo do `st.warning` | 13,47 | 4,5 |
| texto / fundo_erro | corpo do `st.error` | 13,25 | 4,5 |
| texto / fundo_info | corpo do `st.info` | 13,06 | 4,5 |
| borda / fundo | borda de campos | 4,56 | 3 |
| borda / fundo_secundario | borda na barra lateral | 4,14 | 3 |
| primaria / fundo | botão primário na página | 12,37 | 3 |
| foco / fundo | anel de foco | 6,39 | 3 |
| foco / fundo_secundario | anel de foco na barra lateral | 5,79 | 3 |

### 2.2 Camada de alto contraste (S20)

Todos os tokens de texto chegam a 7:1 ou mais (AAA); o teste `test_alto_contraste_textos_atingem_7_para_1` garante. A exceção são os selos, descrita abaixo.

| Token | Hex | Razão sobre `fundo` (`#FFFFFF`) |
|---|---|---:|
| `texto` | `#000000` | 21,00 |
| `texto_suave` | `#262626` | 15,13 |
| `primaria` / `link` / `info` | `#141A5C` | 15,77 |
| `sucesso` | `#0B4F26` | 9,72 |
| `atencao` | `#5C3200` | 10,99 |
| `erro` | `#8C0000` | 9,93 |
| `borda` | `#000000` | 21,00 (borda de 2 px) |
| `foco` | `#0000CC` | 11,22 |

Nesta camada os fundos dos avisos (`st.success`, `st.warning`, `st.error`, `st.info`) ficam brancos, com borda preta de 2 px: o que separa um aviso do outro é o ícone, a palavra e a borda, não um tom de cor. Os selos (`st.badge`) mantêm a paleta normal, que já passa no AA (menor razão: 5,53:1) **[verificar]** na F3 (#75). O rótulo do botão primário mantém a cor clara sobre `primaria` (13,31:1).

### 2.3 Cores semânticas no Streamlit

`config.toml` define `red/orange/yellow/green/blue/gray` (cor, texto e fundo) com os tokens acima. Assim `st.success`, `st.warning`, `st.error`, `st.info` e `st.badge` usam a mesma paleta medida. Cores do Streamlit não usadas (violeta) ficam no padrão e **não devem ser usadas** nas telas.

## 3. Tipografia

- Fonte: **Calibri**, a tipografia secundária do manual de marca (uso digital), com equivalentes de sistema: `Calibri, Carlito, Segoe UI, Arial, sans-serif` (token `FONTE`, `theme.font`). Nenhuma fonte é baixada de terceiros (privacidade, desempenho e nada a licenciar).
- Tamanhos em **rem**, para crescer com a escolha do usuário: pequeno `0.875rem` (nunca menos; legendas), corpo `1rem`, destaque `1.125rem`, subtítulo `1.25rem`, título `1.75rem`.
- Tamanho do texto (S20): Normal 100%, Grande 125%, Muito grande 150% sobre o `<html>`.
- Linha de leitura: área principal com no máximo `64rem`.
- Links sempre sublinhados (cor não é o único sinal, WCAG 1.4.1).

## 4. Espaçamento, forma e foco

| Token | Valor |
|---|---|
| `xs` · `sm` · `md` · `lg` · `xl` | `0.25rem` · `0.5rem` · `1rem` · `1.5rem` · `2rem` |
| raio | `0.5rem` |
| alvo mínimo de botão e link | `2.5rem` (≥ 24 px, WCAG 2.5.8) |
| foco | `:focus-visible` com **3 px**, deslocamento 2 px, cor `foco`; vale também para campos (`:focus-within` do BaseWeb) |
| `scroll-padding` | topo `4rem`, base `8rem`: o foco não fica atrás do `st.chat_input` (WCAG 2.4.11) |

Também no CSS: `prefers-reduced-motion` (sem animação), `prefers-contrast: more` (liga o alto contraste quando o interruptor está em "automático") e `forced-colors: active` (cores do sistema, foco `Highlight`).

## 5. Como usar

```python
# web/Inicio.py e cada página (#20)
from componentes.visual import aplicar_estilo, aviso_prototipo
from estilo.preferencias import PreferenciasAcessibilidade

prefs = PreferenciasAcessibilidade.de_query_params(st.query_params)
aplicar_estilo(prefs)  # 1ª coisa da página
...  # conteúdo
aviso_prototipo()  # ÚLTIMO bloco da área principal
```

`streamlit run web/Inicio.py` põe a pasta `web/` no `sys.path`; por isso os imports são `componentes.*` e `estilo.*`. Os testes imitam isso com `tests/unit/web/conftest.py`, que põe `web/` no `sys.path` (sem mexer no `pyproject.toml`, que é do Squad Núcleo).

## 6. Componentes base

Cada componente tem uma função **pura** (testável sem navegador) e, quando precisa desenhar, uma função de renderização em `web/componentes/visual.py`.

| Pura (texto/dados) | Renderização | O que faz |
|---|---|---|
| `estilo.css.montar_css(prefs)` | `aplicar_estilo(prefs)` | Gera e aplica o CSS (tema, tamanho do texto, alto contraste) por `st.html("<style>…")`. Sem JS. |
| `situacao.rotulo_situacao(situacao, publico, prazo_complementacao=None)` | `mostrar_situacao(...)` | Selo com **ícone + palavra** e frase de apoio. `publico="solicitante"` mostra "Em análise" para os estados internos (`em_processamento`, `aguardando_revisao`, `em_correcao`, `reprovada`, `erro_processamento`, `aprovada`); `"equipe"` mostra o nome legível. Situação desconhecida levanta `ValueError`. |
| `situacao.rotulo_sla(faixa)` | `mostrar_sla(faixa, prazo=None)` | "No prazo", "Vence em até 2 dias", "Prazo vencido", cada uma com ícone distinto. |
| `visual.TEXTO_AVISO_PROTOTIPO` | `aviso_prototipo()` | "Protótipo acadêmico — não é canal oficial da SEPLAG-MT." como último bloco da área principal, não fixo. |
| `formulario.resumo_erros(erros)` | `mostrar_resumo_erros(erros)` | "Confira 2 campos: CPF, Senha." em `st.error`, **antes** do formulário. |
| `formulario.rotulo_campo(texto, erro=None, opcional=False, ajuda=None)` | (usar como `label=` do campo) | Sem erro: "CPF (só números)". Com erro, o erro vem antes da ajuda (wireframes §1.4): "CPF — erro: este CPF não é válido (só números)". Erro e ajuda dentro do rótulo, que é o que o leitor de tela lê. |
| `graficos.resumo_texto(serie, titulo="", unidade="")` | (use com `st.caption`/`st.markdown`) | Resumo de gráfico por regras fixas, sem LLM: pontos, maior, menor e variação. Fica visível ao lado de cada gráfico, mais a tabela equivalente. |
| `preferencias.PreferenciasAcessibilidade` | — | Tamanho, contraste (`None` = seguir o sistema), voz automática, resposta completa. `para_query_params`/`de_query_params` guardam em `?fonte=grande&contraste=1`. |

Exemplo de formulário:

```python
erros = {"CPF": "este CPF não é válido"}
mostrar_resumo_erros(list(erros))
cpf = st.text_input(rotulo_campo("CPF", erro=erros.get("CPF"), ajuda="só números ou com pontos e traço"))
```

## 7. Limites conhecidos

- O Streamlit pinta a tela com cores do tema (emotion), não com variáveis CSS. O alto contraste por CSS cobre os elementos principais (fundo, texto, bordas, botão primário, alertas, barra lateral) por seletores `data-testid`, que **podem mudar entre versões do Streamlit**. A versão em uso é a 1.68.0; reconferir ao atualizar.
- O `st.html` com `<style>` cria um bloco vazio no topo da página (pequeno espaço). Aceito.
- Fica **[verificar]** no navegador (feito na #20, com a primeira página real): efeito do `html{font-size}` em todos os componentes, alto contraste nos elementos não listados e `forced-colors`.

## 8. Marca (manual do Governo de MT, issue #121)

Fonte: *Manual de Marca do Governo de Mato Grosso*, versão de abril/2026, enviado pela Maria Luiza em 13/12/2026 (arquivo PDF; não está versionado no repositório). A logo SEPLAG + Governo de MT veio na mesma data. Vale de propósito a repetição do aviso (barra lateral, topo e fim da página): quem chega por qualquer ponto da página encontra o aviso.

- **Logo:** `web/estilo/marca/seplag-governo-mt.png` (SEPLAG + Governo de Mato Grosso), no topo da barra lateral de todas as telas (`componentes/marca.py`).
  - Texto alternativo: "SEPLAG — Secretaria de Estado de Planejamento e Gestão — Governo de Mato Grosso".
  - Regras do manual respeitadas: largura de 220 px (o mínimo do manual é 57 px), altura automática (nunca distorcida), sem recolorir, sobre fundo branco com área de proteção (também no alto contraste).
  - Embutida em base64: nenhum pedido a servidor externo.
- **Faixa de protótipo, obrigatória junto da logo:** "Atenção: Protótipo acadêmico — não é canal oficial da SEPLAG-MT."
  - Aparece logo abaixo da logo e no topo da área principal, além do aviso no fim da página (AC-08).
  - Texto + borda de atenção (nunca só cor); `role="note"`.
  - Motivo: as telas pedem CPF e senha; o protótipo não pode ser confundido com um serviço oficial.
- **Cores:** o azul institucional do manual (`#232C77`, o mesmo azul da logo) é a `primaria`. As cores de estado (sucesso, atenção, erro) continuam as do design system, porque o manual não define cores de interface.
- **Pendente:** validação da Gabriele antes de qualquer deploy público (Streamlit Community Cloud).
