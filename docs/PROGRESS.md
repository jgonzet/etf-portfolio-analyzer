# Progress Log

## Next

No next step defined: it is decided when the project is picked up again. V0 has no open issues left (#46 closed). Candidates noted at closing: the style refinement passes (#18–#20, #23, #25), the narration check on other portfolios (#47), geographic exposure (#37–#40), the symbol-suffix fix (#43) and the Spanish number format (#45).

Synced at: 709233f

Older entries are in [PROGRESS_ARCHIVE.md](PROGRESS_ARCHIVE.md); both files are ordered by date.

## 2026-10-03 — Revisión de simplificación de la app: mantenimiento, limpieza y refactor (#31)

### Purpose

Recorrer la app y los issues abiertos buscando redundancia y sobre-ingeniería, para dejarla más simple sin perder robustez. Esta entrada resume toda la revisión; el detalle de cada cambio de código (con su verificación) quedó en las entradas del 2026-10-03 y anteriores, ahora en `docs/PROGRESS_ARCHIVE.md`.

### Input

El plan `docs/SLIMMING_REVIEW_PLAN.md`: siete etapas de lectura (mapa general, datos de entrada, métricas, narración, salida, periferia, issues), 18 candidatos de recorte (A a R) y listas de "cosas a verificar".

### Output

**Refactor (la app devuelve lo mismo):**
- Un solo helper de caché, con búsqueda, pedido, copia vieja y guardado, en lugar de cuatro copias (A).
- Un solo helper de nivel de sobre-exposición para sectores y holdings, con los umbrales de holdings como constantes con nombre (F).
- Los scripts `smoke_test.py` y `capture_analyze.py` comparten el arranque del servidor (P).

**Limpieza (se quitó lo que nadie usaba):**
- `valuation` queda solo con P/E: fuera P/B, P/S, P/CF, el detalle por ETF y el spread (C).
- Se eliminó la métrica `expense_ratio` y su dataset (D).
- Se sacó el campo `portfolio` del contexto de métricas (E).
- El log de corridas guarda solo el commit y un indicador `dirty`, sin el `diff` (J).
- Se borraron las plantillas de issues (Q) y el `.gitignore` bajó de 232 a 46 líneas (R).
- Antes, la respuesta de `/analyze` dejó de incluir el prompt de cada narración (I), y `PROGRESS.md` empezó a rotar al archivo (M).

**Herramientas y lenguaje:**
- `scripts/preview_narration.py --capture` arma el prompt desde una captura completa, para verlo al tamaño real (parte de L).
- Los mensajes de error del backend pasaron a inglés; los prompts y las respuestas del modelo siguen en español.

**Mantenido a propósito:** los tipos que parecen repetidos pero tienen otro rol (K), el código común al final de cada narrador (G), los dos registros parecidos (H) y el diagrama de arquitectura viejo, como ejemplo del actualizado (N).

**Cambios que se notan desde afuera:** la respuesta ya no trae `expense_ratio` ni `by_etf`/`spread` de valuation; el P/E ponderado del portfolio local pasó de 21.39 a 21.14 (dos ETFs se descartaban en silencio por un ratio en cero); cambiaron los textos de los mensajes de error; el log de corridas ya no guarda `diff` ni `untracked`.

### Logic

1. Se leyó cada capa y se anotó, por candidato, qué se gana, qué se pierde y qué se verifica.
2. Se decidió de a uno con el usuario; nada se aplicó sin su confirmación.
3. Cada cambio de código se comparó contra el código anterior (corrido en un worktree temporal) sobre el portfolio local de ~150 holdings, con la caché congelada y sin LLM, y se corrió el smoke test contra el servidor real. Esa comparación encontró el cambio de P/E.
4. Los hallazgos que no eran recortes se clasificaron: resueltos en la revisión, sumados a issues existentes (#29, #28, #24, #16), issues nuevos, o a la lista de seguimiento.

### Important assumptions

- Salvo lo señalado arriba, los recortes no cambian lo que devuelve la app.
- Los fixtures de datos reales y el historial de git se resuelven en #24; el truncamiento del prompt de concentración, en #32; los datos degradados, en #29 (otra sesión).
- Excepción de esta rotación: al archivar quedó solo esta entrada (la regla deja 5). Fue decisión del usuario para que el resumen no quede rodeado de entradas parciales.

### Location

- Plan y resultado: `docs/SLIMMING_REVIEW_PLAN.md` (sección "Outcome"). Decisiones: `docs/DECISIONS.md` (entradas del 2026-10-03).
- Commits: de `37b2d7d` a `281bc2d` (28 commits, de código y de documentación).

### Tests

- Al final: 149 tests verdes y `uv run mypy` sin errores (eran 140 al empezar). El método de verificación real fue la comparación contra el código anterior y el smoke test contra el servidor real.

### Issues

- Cerrado por esta unidad: #31.
- Creados: #34 (servidor trabado por `build_context` y caché sin candado), #35 (archivos subidos inválidos con un 400 claro) y #36 (lista de seguimiento de hallazgos menores).

## 2026-11-27 — Repo listo para ser público: historial sin datos reales, portafolio de ejemplo y README reescrito (#24)

### Purpose

Dejar el repo en condiciones de que lo evalúe alguien de afuera (quedó público y linkeado desde un CV): sin montos reales en el historial de git, con un portafolio que cualquiera pueda correr después de clonar, y con un README que cuente todo lo que hace la app.

### Input

El checklist de la revisión de publicación del 2026-11-27 y el repo recién pasado a público.

### Output

- Historial de git reescrito sin los cuatro fixtures `tests/fixtures/*_narration.py` (recortes con montos reales), y `main` subido con push forzado. Cambiaron todos los hashes; los citados en los docs (87) y en los issues (22) se reemplazaron por los nuevos.
- `data/sample.csv` nuevo: unos 1000 USD en 16 ETFs (un ETF del S&P 500, QQQ y 14 ETFs de un solo país). Reemplaza al anterior (VOO + QQQ).
- El portafolio local se llama `data/local_portfolio.csv` (su captura, `data/captures/local_portfolio.json`) y los scripts apuntan ahí. Las notas de docs e issues ya no usan el nombre de archivo anterior.
- README reescrito: qué problema resuelve, los cinco análisis, un ejemplo real corrido con `data/sample.csv`, cómo funciona (con diagrama), cómo correrlo, limitaciones con números, desarrollo, documentación y licencia ("All rights reserved").
- `.gitignore` suma `app/static/dev/` (copia de una captura real que usa el modo dev del frontend) y `.env.secrets`.

### Logic

1. Respaldo completo de la carpeta; `git filter-repo --invert-paths` sobre los cuatro fixtures; verificación contra el respaldo; push con `--force-with-lease` sobre el hash que tenía GitHub.
2. Los hashes viejos se tradujeron con la tabla que deja `git filter-repo` (`.git/filter-repo/commit-map`), por script, en los docs y en los textos de los issues.
3. Los montos del portafolio de ejemplo se calcularon con precios de yfinance del 2026-11-27 y se corrió con `scripts/capture_analyze.py`; esa captura es la fuente de los números del ejemplo del README.

### Important assumptions

- La reescritura y lo que implica para los hashes: `docs/DECISIONS.md`, "Real-portfolio fixtures removed from git history, which changed every commit hash".
- Cambió toda la cadena de hashes, no solo desde el primer fixture: el commit inicial lo creó GitHub firmado, y `git filter-repo` descarta las firmas.
- QQQ está en `data/sample.csv` para que haya superposición con el ETF del S&P 500: los ETFs de un solo país casi no comparten empresas.
- Las citas de narraciones del README son traducciones del español y lo dicen (#42).
- En la corrida de ejemplo, las 10 principales holdings de cada ETF cubren el 47% del dinero. Los porcentajes por sector se calculan sobre esa parte cubierta; la superposición y el peso de cada empresa, sobre el total.
- Errores del modelo vistos en esa corrida, citados en el README: la narración de concentración le atribuye a Tecnología el 21,95% que es el peso de Apple dentro del sector, y la de valuación llama a Tesla (0,94%) "el peso principal del portafolio".
- La página web commiteada lee `analysis`, campo que la API ya no devuelve, y muestra un error en lugar de los resultados. El README lo dice (#16); no se tocó. — Resolved 2026-11-30: la página se rehízo y lee `narration` (#16, `f0dc6b0`).
- `docs/INSIGHTS.md` todavía documenta `expense_ratio`, eliminado el 2026-10-03. — Resolved 2026-11-30: quedó como una línea en "Discarded angles" (`e4a621e`).

### Location

- `data/sample.csv`, `scripts/capture_analyze.py`, `scripts/smoke_test.py`, `README.md`, `.gitignore`, `docs/DECISIONS.md`.
- Commits: `cd58912` (scripts) y `532b2e3` (portafolio de ejemplo); los de documentación, de `d25d0fb` a `08a21f9`.

### Tests

- Reescritura verificada contra el respaldo: de los 166 commits, 152 tienen exactamente el mismo contenido y 14 difieren solo en que les faltan los fixtures. Autores, fechas y mensajes coinciden, salvo los hashes citados. Los archivos locales (datos reales y trabajo sin commitear) coinciden por checksum.
- 209 tests verdes y `uv run mypy` sin errores, también con la red cortada y Ollama apagado.
- `scripts/smoke_test.py` de punta a punta con el portafolio local, después de la reescritura: OK.
- Comandos del README probados tal como están escritos: `curl` con `data/sample.csv` (`data_status: ok`, las 5 narraciones disponibles) y un CSV con cantidad negativa (400 con el número de línea).

### Issues

- Cerrado por esta unidad: #24.
- Creados: #41 (portafolio de ejemplo y fixtures sintéticos; el portafolio ya quedó, faltan los fixtures) y #42 (narraciones en inglés).

## 2026-11-28 — `capture_analyze.py` captura por defecto el portafolio de ejemplo, y `pyproject.toml` tiene descripción

### Purpose

Dos ajustes posteriores a #24: que el script de captura funcione en un clon recién bajado, donde no existe el portafolio local, y que el proyecto tenga una descripción real en lugar del texto por defecto de `uv init`.

### Input

`scripts/capture_analyze.py` apuntaba por defecto a `data/local_portfolio.csv`, que está ignorado por git; `pyproject.toml` decía `description = "Add your description here"`.

### Output

- Sin argumentos, `scripts/capture_analyze.py` usa `data/sample.csv` y escribe `data/captures/sample.json`. El portafolio local se sigue pudiendo capturar pasando la ruta.
- `pyproject.toml` describe el proyecto: "Analyzes the real exposure of an ETF portfolio by looking inside each ETF, with LLM-written narrations".

### Logic

Cambio de la constante `DEFAULT_CSV` y de la línea de uso del docstring; cambio del campo `description`.

### Important assumptions

- La entrada del 2026-11-27 dice que los scripts apuntan al portafolio local: desde este cambio, eso vale solo para `scripts/smoke_test.py` (`STRESS_CSV`, la prueba de carga), que sigue usando `data/local_portfolio.csv`. — Resolved 2026-11-30: `scripts/smoke_test.py` usa siempre `data/sample.csv` (pasó de punta a punta con Yahoo y Ollama reales); después se recapturó `data/captures/sample.json` y se regeneraron, desde esa captura, la copia del modo dev y los fixtures locales.

### Location

- `scripts/capture_analyze.py` (`0af2317`), `pyproject.toml` (`40a3049`).

### Tests

- Registrado el 2026-11-30, después del hecho: `DEFAULT_CSV` resuelve a `data/sample.csv`, que existe. No se volvió a correr la captura (pisaría `data/captures/sample.json` y llama al LLM).

## 2026-11-30 — Frontend nuevo: una tarjeta por insight, textos centralizados y modo dev (#16)

### Purpose

Reemplazar la página web, que mostraba solo una tabla de sectores y estaba rota (leía `analysis`, campo que la API ya no devuelve), por un dashboard con los cinco insights: gráfico y narración de cada uno. Era la base que hacía falta para seguir ajustando los insights, y es el primer issue del milestone V0.

### Input

La respuesta de `/analyze`: los datos de cada métrica, `narration`, `metrics_status`, `data_status` e `issues`. Para iterar sin esperar al modelo, una captura guardada de esa respuesta (`data/captures/sample.json`).

### Output

- `GET /` muestra el formulario de siempre y, al terminar el análisis, un aviso con los `issues` si los datos están degradados, y cinco tarjetas: sectores, concentración, clases de activo, overlap y valuación. Qué gráfico tiene cada una: tabla de "The web page" en el README y "Visualization direction" de cada insight en `docs/INSIGHTS.md`.
- `/?dev=1` dibuja la captura copiada en `app/static/dev/capture.json` sin llamar a `/analyze`.
- `scripts/dev_capture.py` copia la captura a ese lugar; `scripts/frontend_check.py` maneja la página real en Chrome sin interfaz y verifica lo que muestra.
- `shared_holdings` de overlap sale ordenado por `total_exposure`, de mayor a menor.
- El front se sirve con `Cache-Control: no-cache`.

### Logic

1. El navegador carga `index.html`, que trae un esqueleto vacío y tres scripts, en orden: `i18n.js` (textos), `cards.js` (tarjetas) y `app.js` (flujo).
2. Al cargar, `app.js` completa los textos fijos del HTML (`data-i18n`) y prepara el formulario. Con `?dev=1`, pide la captura y salta al paso 4.
3. Al apretar Analizar, arma el CSV (archivo o carga manual), hace el POST a `/analyze` y espera, mostrando "Analizando…". Un error del formulario o del backend se muestra sin dibujar resultados.
4. Con el JSON, dibuja el aviso de `issues` y recorre `INSIGHT_CARDS`: por cada insight, si `metrics_status` dice que no está disponible, la tarjeta solo avisa; si no, su función arma el gráfico y debajo va la narración (o su aviso de no disponible). Si una tarjeta falla al dibujarse, muestra el error y las demás siguen.

Las decisiones de estructura están en `docs/DECISIONS.md`: "The frontend is one card per insight, with charts drawn in plain HTML/CSS" y "UI texts live in one frontend dictionary, `app/static/i18n.js`".

### Important assumptions

- Modo dev: la captura se copia a `app/static/dev/` (ignorada por git) en vez de agregar una ruta `GET /dev/capture` al backend, que habría que cuidar al desplegar. Hay que volver a correr `dev_capture.py` después de cada captura nueva.
- `Cache-Control: no-cache` en todo lo que sirve el front, para que el navegador pregunte siempre si hay una versión nueva (si no cambió, recibe un 304). Sin eso, un navegador mezcló un `style.css` viejo con un `cards.js` nuevo y los gráficos se veían rotos. No se usaron números de versión en las URLs porque habría que actualizarlos a mano. Un navegador que ya tenía la versión vieja guardada sin ese aviso no se entera hasta que la descarta; esa vez se resolvió abriendo la app en otro puerto.
- El orden de `shared_holdings` lo pone el backend (`overlap.py`) para que "top 10" signifique las de mayor exposición; antes salía en el orden de las holdings y coincidía por casualidad. La narración de overlap no lee esa lista, así que el prompt no cambia.
- Lo único que calcula el front es para mostrar: escalar barras y columnas, y sumar y ordenar la parte que no es acciones de cada ETF.
- Constantes de presentación en `cards.js`: top 10 empresas compartidas (`OVERLAP_TOP_HOLDINGS`), y un segmento muestra su % solo si ocupa al menos el 12% de la columna (`MIN_LABELED_SEGMENT`).
- Los gráficos de clases de activo y de overlap cambiaron respecto de su dirección original (2026-09) al verlos con datos reales: las notas con fecha están en `docs/INSIGHTS.md`.
- `scripts/frontend_check.py` usa Chrome sin interfaz con un harness que carga la página en un iframe del mismo origen, en lugar de Playwright, que habría sido una dependencia nueva. Usa un log de corridas temporal, como `smoke_test.py`; antes de ese arreglo dejó 4 corridas de prueba en `data/captures/runs.jsonl`, que se borraron.
- Solo existe el idioma `es`; los números siguen en formato inglés (`$1,234`, `14.40%`) y los errores del backend se muestran en inglés. Las tres cosas están anotadas en #42.
- El texto de las narraciones se muestra tal cual. La de valuación trae markdown (`**Pregunta 1:**`) que se ve crudo: es tema del prompt (#25), no del front.
- `docs/INSIGHTS.md` ya no tiene los borradores de prompt (el código es la única copia) ni los campos eliminados el 2026-10-03, como pedía un comentario de #16. Los docstrings de `app/narration/*.py` siguen diciendo que adaptan "el borrador de esa sección": es historia y no se tocaron.

### Location

- `app/static/` (`index.html`, `app.js`, `cards.js`, `i18n.js`, `style.css`), `scripts/dev_capture.py`, `scripts/frontend_check.py`: `f0dc6b0`.
- `app/metrics/overlap.py`, `app/types.py`: `85ddcb1`.
- `app/main.py` (`NoCacheStaticFiles`): `9ca7e85`.
- `README.md`, `docs/INSIGHTS.md`: `e4a621e`.

### Tests

- 209 tests y `uv run mypy app/` sin errores. No se agregaron tests de Python; sugerido y no escrito: uno en `tests/test_metrics_overlap.py` que verifique el orden de `shared_holdings`.
- `scripts/frontend_check.py` contra Yahoo y Ollama reales, OK en su última corrida. Verifica los textos fijos, las tres validaciones del formulario, el 400 de una cantidad en 0 y un análisis completo de `data/sample.csv` más un ticker inválido (5 tarjetas sin errores, 5 narraciones, el ticker inválido en el aviso, "Analizando…" visible durante la espera). No cubre un corte de red ni lo visual.
- Lo visual se revisó con capturas de Chrome sin interfaz en cada cambio y en el navegador del usuario.
- `Cache-Control: no-cache` verificado en la página, el CSS, el JS y la captura; una segunda pedida del CSS sin cambios devuelve 304.

### Issues

- Cerrado por esta unidad: #16.
- Creado: #43 (símbolos de holdings con sufijo de bolsa que Yahoo no resuelve; `post-phase-2`).

## 2026-11-30 — La app en español o en inglés: narraciones, página y errores (#42)

### Purpose

Que la app se pueda usar y mostrar en inglés: las narraciones, que eran solo en español, y toda la página. Es el segundo issue del milestone V0.

### Input

El idioma que elige el usuario en la página (`es` o `en`), que viaja con cada pedido a `/analyze` como campo `language` del formulario.

### Output

- Un selector "ES | EN" arriba a la derecha de la página. Cambia todos los textos, el formato de los números (`33,71%` / `$ 35` en español, `33.71%` / `$35` en inglés) y el idioma en que se piden las narraciones.
- Las cinco narraciones en inglés, con instrucciones propias escritas en inglés.
- Los errores en el idioma elegido: los del archivo subido, el de un portafolio sin ningún ETF utilizable (con la lista de problemas debajo, en vez del JSON crudo que se mostraba antes) y el de una narración que no se pudo generar.
- Los errores de `/analyze` llevan un `code` además del `message` en inglés: en el 400 (archivo inutilizable, con `line` o `columns` cuando corresponde) y en el 502.
- `scripts/preview_narration.py` acepta `--language`.

### Logic

1. La página arranca en el idioma guardado en el navegador; si no hay ninguno, en el del navegador (español si empieza con `es`, si no inglés). El selector cambia el idioma, lo guarda y vuelve a dibujar lo que haya en pantalla.
2. Al analizar, la página manda el CSV y el idioma. El servidor se lo pasa a cada narración.
3. Cada narración elige los datos que van al modelo, una sola vez para los dos idiomas, y se los da a las instrucciones de ese idioma. Cada idioma tiene sus cinco módulos de instrucciones, en `app/narration/prompts/es/` y `app/narration/prompts/en/`.
4. Cuando algo falla, el servidor responde con un código, y la página busca el texto de ese código en su diccionario. Si no lo conoce, muestra el mensaje en inglés del servidor. Lo mismo para las narraciones que no se pudieron generar, a partir de su `error`.

Decisión registrada en `docs/DECISIONS.md`: "The narration language is chosen per analysis in the page, and each language has its own prompts".

### Important assumptions

- Errores traducidos por código en la página, no por el servidor: el servidor no sabe de idiomas para sus propios mensajes, que siguen en inglés para otros clientes de la API y para los logs. Cambió la forma del `detail` del 400, que antes era un texto suelto.
- Idioma inicial según el navegador cuando no hay uno guardado, en vez de español siempre: el navegador integrado de VS Code arranca en inglés por eso.
- Si se cambia de idioma con resultados en pantalla, las narraciones siguen en el idioma en que se pidieron, con un aviso, hasta el próximo análisis. El modo dev no muestra ese aviso porque la captura no dice en qué idioma está.
- Un pedido a `/analyze` sin `language` usa español (`DEFAULT_LANGUAGE`), como antes de este cambio. Un valor que no sea `es` ni `en` da un 422.
- Números en formato `es-AR` para el español y `en-US` para el inglés, con `Intl.NumberFormat`.
- Las instrucciones en español quedaron idénticas: se compararon carácter por carácter las que se generan para el portafolio de ejemplo, antes y después del cambio.
- Las instrucciones en inglés se revisaron a mano, sin compararlas con las de español: se corrieron las cinco con `preview_narration.py --language en` sobre la captura del portafolio de ejemplo, y se controló cada dato contra la captura. Cumplen lo que piden y tienen los mismos defectos que las de español con el mismo modelo: valuación dice que MU (P/E 8,7) encarece el portafolio; clases de activo dice 0,31% de cash en vez de 0,32%; sectores y overlap agregan títulos o un "Here is the answer:" antes del texto. Son temas de los refinamientos de cada instrucción (#18 a #25), no del idioma.
- El selector es "ES | EN" con el activo resaltado. Un primer botón que mostraba el idioma al que se iba a cambiar se confundía con el idioma actual.
- `scripts/frontend_check.py` guarda el español antes de abrir la página, así no depende del idioma del navegador.

### Location

`app/narration/prompts/` (nuevo), los cinco `app/narration/<insight>.py`, `app/narration/registry.py`, `app/narration/__init__.py` (la forma fija de los módulos de narración, actualizada), `app/main.py`, `app/parser/portfolio_parser.py`, `app/types.py`, `app/static/` (`i18n.js`, `app.js`, `cards.js`, `index.html`, `style.css`), `scripts/preview_narration.py`, `scripts/frontend_check.py`: `cae3fa2`.

### Tests

- 209 tests y `uv run mypy app/` sin errores. Los tests existentes se ajustaron a las firmas nuevas y al `detail` con `code`; no se agregaron tests. Sugeridos y no escritos: que las instrucciones en inglés se armen para cada narración, y que el 502 y el `missing_columns` lleven su código.
- `scripts/frontend_check.py` contra Yahoo y Ollama reales, OK: textos y errores del formulario en español, el 400 en español y en inglés, el cambio de idioma guardado, un análisis completo en inglés (tarjetas, números en formato inglés, sin aviso de idioma) y la vuelta al español con esas narraciones (títulos y números en español, narraciones sin tocar, aviso visible).
- `scripts/smoke_test.py` OK (en español, el idioma por defecto).
- Forzado a mano en el navegador, en los dos idiomas: un portafolio con un ticker inexistente (502 con la lista de problemas) y el modelo apagado (aviso traducido de narración no disponible).
- Lo visual se revisó con capturas de Chrome sin interfaz en los dos idiomas, y el usuario lo probó en su navegador.

### Issues

- Cerrado por esta unidad: #42.

## 2026-11-30 — Modo claro / oscuro en la página

### Purpose

Poder usar la página con fondo oscuro, a pedido del usuario. Se hizo antes de la auditoría de V0 (#44) para que la auditoría lo cubra. No tiene issue propio.

### Input

La elección del usuario en el selector de tema, o, si nunca eligió, el tema que tiene configurado su sistema.

### Output

- Un selector ☀ | ☾ arriba a la derecha, al lado de "ES | EN", con el tema activo resaltado.
- Una paleta oscura para toda la página, gráficos incluidos.

### Logic

1. `app/static/theme.js` se carga en el `<head>`, antes de que se dibuje la página: toma el tema guardado en el navegador o, si no hay, el del sistema, y lo marca en la página (`data-theme` en `<html>`). Así no hay un parpadeo del tema equivocado al cargar.
2. `style.css` define los mismos colores con nombre dos veces: la paleta clara de siempre y una oscura, que reemplaza a la clara cuando la página está marcada como oscura. Como las tarjetas y los gráficos ya usaban esos nombres, no hubo que tocarlos.
3. El selector cambia la marca y guarda la elección.

### Important assumptions

- Mismo criterio que el idioma (entrada anterior del 2026-11-30): la elección guardada manda; si no hay, se sigue al sistema. Si el sistema cambia de tema con la página abierta, la página no se entera hasta recargarla.
- El modo oscuro es una segunda paleta de los mismos colores con nombre, no una hoja de estilos aparte.
- En la paleta oscura se aclararon los colores de los gráficos que se perdían sobre fondo oscuro; el más notorio, el gris azulado de la serie 5.
- El borde de los avisos y los campos de la carga a mano pasaron a usar la paleta (antes tenían colores fijos o los del navegador). `color-scheme` hace que el navegador dibuje en oscuro los controles propios, como el botón de elegir archivo.
- En oscuro, el texto blanco del botón principal sobre el azul tiene menos contraste que en claro. Se lee y se dejó así.
- `scripts/frontend_check.py` guarda el tema claro antes de abrir la página, igual que el idioma.

### Location

`app/static/theme.js` (nuevo), `app/static/style.css`, `app/static/index.html`, `app/static/i18n.js` (textos del selector y tooltips con `data-i18n-title`), `scripts/frontend_check.py`: `b1a3f1d`.

### Tests

- Sin cambios en Python. `scripts/frontend_check.py`, contra Yahoo y Ollama reales, OK: además de lo que ya cubría, verifica que la página arranca en claro y que el selector aplica, guarda y marca el oscuro.
- Lo visual se revisó con capturas de Chrome sin interfaz de la página entera en oscuro, con la captura del portafolio de ejemplo, y del encabezado en los dos temas. El usuario lo probó en su navegador.

## 2026-11-30 — Auditoría pre-V0: arreglos, tests que faltaban y chequeos de punta a punta en los dos idiomas (#44)

### Purpose

Recorrer la app entera antes de etiquetar V0, como lo haría quien lee el README: auditar el código buscando errores y puntos ciegos, arreglar lo que apareciera y correr todo de punta a punta en español y en inglés.

### Input

El código en `b1a3f1d` (después del modo claro/oscuro) y la lista de #44: los scripts de chequeo en los dos idiomas, un recorrido a mano de la página, la lectura lado a lado de las narraciones de una misma corrida y el README contra la app.

### Output

- **CI en verde otra vez:** `mypy` fallaba en un test del lector del CSV desde el cambio bilingüe; las entradas anteriores decían "mypy sin errores" porque se corría solo sobre `app/`, mientras el CI revisa también `tests/`.
- **Porcentaje de sectores con su base correcta:** la página, las dos instrucciones al modelo, el README e INSIGHTS dicen que es sobre la parte visible (el top 10 de cada ETF), no sobre la cartera.
- **Lector del CSV:** rechaza con un 400 y su línea las columnas repetidas que solo difieren en mayúsculas o espacios (antes, error interno del servidor), el ticker vacío o hecho de espacios, y la cantidad infinita.
- **Datos de Yahoo inválidos:** un P/E, un reparto por clase de activo o un precio que no es un número válido deja ese ETF fuera de esa métrica, con un aviso `dataset_omitted`, en vez de vaciar en silencio el número de toda la cartera.
- **Caché:** un guardado que falla ya no traba los guardados siguientes ni hace fallar el análisis.
- **Página:** los nombres de sector y de tipo de dato salen en el idioma de la página; un análisis nuevo borra el anterior antes de empezar; los números van en formato inglés en los dos idiomas.
- **Scripts:** `smoke_test.py --language es|en`; `frontend_check.py` corre además un análisis completo en español, verifica el idioma de las narraciones y que una subida rechazada borre los resultados anteriores.
- **README:** corregido donde no coincidía con la app (una referencia a #41 como pendiente, la fecha de la prueba de Docker, lo que se rechaza en el CSV, la base de los sectores).

### Logic

1. La auditoría leyó todo el código y probó a mano los bordes del lector del CSV y del armado de la respuesta con valores raros. Salieron 9 puntos, que se arreglaron de a uno, cada uno con su test y verificando que el test falla contra el código anterior.
2. La validación de los números de Yahoo vive en la capa que habla con `yfinance` (`market_data_provider.py`): un valor inválido levanta `ETFFetchError`, y lo que ya existía (`_fetch_by_etf`, la copia vieja de la caché) lo convierte en un ETF omitido con su aviso.
3. La caché deshace en memoria un guardado cuyo archivo no se pudo escribir y avisa del error; quien la usa (`market_data.py`) lo registra en el log y devuelve el dato que ya bajó.
4. Los chequeos de punta a punta corrieron contra Yahoo y Ollama reales en los dos idiomas: smoke test, chequeo de la página, el comando de Docker del README y un recorrido a mano del usuario.
5. La lectura de las narraciones lado a lado mostró que el modelo contradice los datos que tiene al lado; eso no se arregló acá y quedó como #46, que bloquea la etiqueta de V0.

### Important assumptions

- Sectores: se eligió aclarar la base (la parte visible) en vez de recalcular sobre el total de la cartera, que cambiaría la respuesta de la API y los niveles de cada sector. La pauta nueva en las instrucciones al modelo se comparó a mano con `preview_narration.py` antes y después, una corrida por idioma: el inglés dejó de decir "of the portfolio", pero en la lectura final el modelo en español volvió a escribir "55% del portafolio" sumando dos sectores por su cuenta (#46).
- Números en formato inglés en los dos idiomas, a pedido del usuario: las narraciones citan los números como los escribe Python (`33.71%`), y un formato español solo en la página ponía dos formatos en la misma tarjeta. El formato español en los dos lados quedó en #45.
- Caché: si guardar falla, el análisis sigue con el dato bajado y la caché vuelve al valor anterior (o borra la entrada nueva). La decisión de la caché ya registrada cubre otro caso: cuando falla bajar el dato de Yahoo.
- Datos de Yahoo: el P/E de un ETF con ganancias cero o negativas cuenta como no disponible, igual que el de las empresas sin ganancias. Si el precio actual del ETF es inválido se usa el del cierre anterior, como cuando faltaba. El porcentaje de cada empresa dentro de un ETF no se valida todavía.
- Lector del CSV: tres códigos nuevos de error de subida (`duplicate_columns`, `ticker_blank`, `quantity_not_finite`), con su texto en los dos idiomas. Una cantidad finita pero gigante (`1e308`) se sigue aceptando.
- Un análisis nuevo borra el anterior apenas sale el pedido; un formulario mal completado, que no llega a mandar nada, deja lo que había.
- Los nombres de sector se traducen en el diccionario de la página (`sector.<nombre>`), con los 11 sectores de Yahoo más `Unknown` ("Sin sector") y `Unavailable` ("No disponible"); un nombre que no está se muestra como viene. En inglés quedan los nombres de Yahoo.
- El idioma de las narraciones se verifica con una heurística: qué palabras comunes de cada idioma predominan. En la corrida de verificación cada narración tuvo entre 5 y 21 palabras de su idioma y ninguna del otro.
- El navegador integrado de VS Code mostró la página sin estilos y con los selectores sin responder hasta un Ctrl+Shift+R: tenía guardadas versiones viejas del CSS y del JS (mismo caso que en la entrada del 2026-11-30 del frontend nuevo). Con un Chrome limpio la página se ve bien.
- La imagen de Docker (`etf-portfolio-analyzer`) construida para la prueba quedó en la máquina del usuario.

### Location

- CI: `tests/test_portfolio_parser.py` (`618a487`).
- Base de sectores: `app/static/i18n.js`, `app/narration/prompts/{es,en}/sector_exposure.py` (`740203e`); README e INSIGHTS (`5c1d3d8`).
- Lector del CSV: `app/parser/portfolio_parser.py`, `app/types.py`, `app/static/i18n.js` (`2b3a0a4`), tests (`d625859`).
- Datos de Yahoo: `app/services/market_data_provider.py`, `tests/test_market_data_provider.py` (`8e5dddf`).
- Caché: `app/services/cache.py`, `app/services/market_data.py` y sus tests (`c43439e`).
- Página: `app/static/{i18n,cards,app}.js` (`c8ddd4a`, `b40df1c`, `aea17e1`).
- Scripts: `scripts/smoke_test.py` (`ea6e1d4`), `scripts/frontend_check.py` (`b40df1c`, `6a1e1bf`, `aea17e1`).
- Tests de overlap, del 502 y de las instrucciones en los dos idiomas: `tests/test_metrics_overlap.py`, `tests/test_analyze_endpoint.py`, `tests/test_narration_prompts.py` (nuevo) (`8dc6256`).
- README y `## Next`: commits `docs:` del rango.

### Tests

- 242 tests y `uv run mypy` (todo el proyecto, como el CI) sin errores; los mismos dos pasos, en un clon limpio con dependencias instaladas desde cero, también pasan.
- Tests nuevos: los casos del lector del CSV, la validación de los datos de Yahoo, la caché con escrituras fallidas, el orden de overlap, el `code` de los 502 y las instrucciones en los dos idiomas para cada narración registrada. Cada uno se verificó fallando contra el código anterior.
- `scripts/smoke_test.py` OK en `es` y en `en`; `scripts/frontend_check.py` OK contra Yahoo y Ollama reales; el comando de Docker del README OK (el ejemplo tardó unos 3 minutos con la caché vacía del contenedor); recorrido a mano del usuario en los dos idiomas, sin errores.
- Sin tests unitarios del front: lo cubre solo `frontend_check.py`.

### Issues

- Cerrado por esta unidad: #44.
- Creados: #45 (formato de números en español en la página y las narraciones), #46 (narraciones que contradicen los datos; bloquea la etiqueta de V0). Tres hallazgos menores se agregaron como comentario a #36 en vez de abrir issues propios.

## 2026-12-01 — Las narraciones dejan de contradecir sus datos: el código decide qué dice cada una (#46)

### Purpose

Que ninguna de las cinco narraciones diga algo que los datos de al lado contradicen: sectores faltantes cuando están los 11, una empresa barata descrita como cara, sumas o porcentajes inventados (hallazgos de la auditoría pre-V0, #44). Es lo que bloqueaba la etiqueta de V0.

### Input

Las salidas de las métricas que ya leía cada narración (`sectors`/`missing_sectors`, `valuation`, `concentration.holdings`, `overlap`/`overlap_by_etf`, `asset_class.portfolio`), y la captura de `data/sample.csv` hecha el 2026-12-01 para verificar.

### Output

- Prompts nuevos en los dos idiomas para los cinco insights: cada uno lista solo los puntos que aplican, ya completos, y prohíbe sumar o recalcular números.
- `valuation` en la respuesta de la API trae un campo nuevo, `market_comparison`: el P/E de referencia del mercado, su fuente y si la mediana de la cartera está por debajo, en línea o por encima.
- `scripts/check_narrations.py`: corre las cinco narraciones N veces por idioma sobre una captura guardada y marca las frases sospechosas.

### Logic

Ver la decisión "Narrations: code decides what each one says, the model only phrases it". Por insight:
1. **Sectores** (`plan_narration`): un punto por cada sector ALTO y cada MODERADO; si no hay ninguno, "rango razonable"; un punto de overlap silencioso por cada sector ALTO que llega por más de un ETF; los sectores faltantes solo si los hay; una dirección de diversificación solo si hay algo que corregir.
2. **Valuation**: la métrica ubica la mediana contra el P/E de referencia del mercado (`market_position`). La narración nombra siempre las 3 más baratas y las 3 más caras, cada una con dos etiquetas puestas por el código: dentro de la cartera y frente al mercado global.
3. **Concentration** (`plan_narration`): si hay empresas en ALTO (en cualquier eje) se cuentan y se eligen 2 ejemplos; si no, lo mismo con MODERADO. Cada ejemplo lleva sus frases ya armadas: si la concentración de su sector viene de ella, y si se corrige con una venta (un ETF) o es un patrón estructural (varios).
4. **Overlap**: el porcentaje general sin calificar; los ETFs sobre el promedio solo si los hay, y si no, "ningún ETF se destaca".
5. **Asset class**: los cuatro porcentajes tal cual, sin calificar ni sumar.

El chequeo compara cada "N%" y "$N" de la respuesta contra los números de su propio prompt, a la precisión que usa la respuesta; los sectores faltantes y las etiquetas de P/E se revisan con palabras clave.

### Important assumptions

- P/E de referencia del mercado: 23, P/E trailing del MSCI ACWI a julio de 2026, con una franja neutral de ±3 (menos de 20, por debajo; más de 26, por encima). Es una constante fechada en `app/metrics/valuation.py` que hay que actualizar a mano. La comparación es aproximada: el ACWI pondera por tamaño y la mediana de la cartera no. Se descartaron la mediana histórica (15-17, con la que hoy toda cartera saldría cara) y no dar veredicto.
- La misma franja de ±3 se usa para la etiqueta de cada empresa frente al mercado. Por lado se nombran las 3 de más peso dentro del top 5 de cada extremo.
- Del prompt de valuation se sacaron el P/E promedio ponderado y la instrucción de interpretar su diferencia con la mediana (de ahí salía "MU empuja el promedio hacia arriba"). El dato sigue en la API y en la página.
- Concentration: los ejemplos priorizan ALTO frente a la cartera, después menos ETFs, después más peso en la cartera. Es un ajuste de la "narration direction" de INSIGHTS.md, que ponía menos ETFs primero sin mirar el eje. MODERADO solo se narra si no hay nada en ALTO, como ya decía esa dirección.
- Sectores: la dirección de diversificación apunta a los sectores faltantes más los 3 de menor peso, sin `Unknown`/`Unavailable`. Cada sector marcado va en su propio punto porque, agrupados en una frase, el modelo los sumaba.
- Asset class: la instrucción de avisar si había "poco" en bonos o cash contradecía la dirección cerrada de INSIGHTS.md (informar sin juzgar) y se sacó.
- La evaluación se acordó antes de tocar los prompts: entrada fija (la captura de `data/sample.csv`), 10 corridas por idioma, y los tres errores del issue como criterio. No se compara contra las salidas viejas porque ya se sabía que estaban mal.
- El chequeo automático cambia, en parte, lo que dice la decisión del 2026-10-01 ("Narration prompts evaluated by hand…"), que había descartado las aserciones automáticas por falta de criterio. El usuario eligió no registrarlo como decisión nueva.
- Las narraciones salen correctas pero mecánicas: repiten las etiquetas, usan listas y empiezan con "Here are the points…". Eso queda para las pasadas de estilo (#18, #20, #25).

### Location

- Valuation: `app/metrics/valuation.py`, `app/narration/valuation.py`, `app/narration/prompts/{es,en}/valuation.py`, `app/types.py` (`de728c7`).
- Sectores: `app/narration/sector_exposure.py`, `app/narration/prompts/{es,en}/sector_exposure.py`, `app/types.py` (`c04d2f1`).
- Concentration: `app/narration/concentration.py`, `app/narration/prompts/{es,en}/concentration.py`, `app/types.py`, `tests/test_narration_concentration.py` (`d7e9980`).
- Overlap y asset class: `app/narration/prompts/{es,en}/{overlap,asset_class}.py` (`527b4da`).
- Chequeo: `scripts/check_narrations.py` (`709233f`). Sus resultados quedan en `data/captures/check_<fecha>.jsonl`, fuera de git.

### Tests

- 243 tests y `uv run mypy app/` sin errores. El test de concentration que verificaba "se listan todas las marcadas" se reemplazó por uno de la regla nueva, y se agregó otro para el caso con solo MODERADO.
- `check_narrations.py` con 10 corridas por idioma sobre la captura del 2026-12-01. Primera tanda: 0/20 sectores faltantes, 0/20 etiquetas de P/E invertidas, 2/100 números inventados (los dos sumando Technology y Financial Services). Después de separar un punto por sector y sumar el chequeo de dólares: 0/100 números inventados. La única marca fue un umbral genérico ("más del 30%") que no contradice los datos.
- Lectura a mano de una muestra de narraciones de cada tanda, además de las marcadas: allí apareció la suma de dólares ("$258.13") que el chequeo todavía no cubría.
- Sin tests unitarios nuevos para `plan_narration` de sectores ni para `select_named_companies`/`market_position`.

### Issues

- Cerrado por esta unidad: #46.
- Creados: #47 (correr el chequeo de narraciones en otros portafolios), #48 (nombrar los ETFs más baratos y más caros por P/E en la narración de valuation). #25 queda resuelto en parte: el modelo ya tiene una referencia para decir qué es caro, pero el estilo sigue pendiente.
