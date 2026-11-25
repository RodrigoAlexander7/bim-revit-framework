# Guion de Video — Fase 1 (Inscripción y Selección)

Diseñado contra la rúbrica oficial de la **Sección 9.2** de [bases-hackathon-bim-ia-unsa-2026.pdf](../bases/bases-hackathon-bim-ia-unsa-2026.pdf) para maximizar puntaje (especialmente en **Integración BIM + IA — 25 pts y 1.er criterio de desempate**).

- **Duración objetivo:** **2 min 45 s – 2 min 55 s** *(límite estricto: 3:00 min)*.
- **Formato:** MP4 o enlace público verificable sin iniciar sesión.

---

## Distribución por Integrante (Meta: 2:50)

| Tiempo | Duración | Bloque (Criterio en Rúbrica) | Integrante | Apoyo Visual en Pantalla |
| :--- | :---: | :--- | :--- | :--- |
| **0:00 – 0:18** | 18 s | **Gancho + Presentación del equipo** *(Obligatorio + Claridad 5 pts)* | **Rodrigo** *(presenta a los 5)* | Portada **KipuBIM 5D**, "Reto 3", fotos/cámaras y carreras de los 5 integrantes. |
| **0:18 – 0:48** | 30 s | **El Problema** *(20 pts · Desempate #2)* | **Erick** *(Arq.)* | Comparativa visual: plano AutoCAD 2D vs. Excel con metrados desfasados y adendas en edificaciones de Arequipa. |
| **0:48 – 1:23** | 35 s | **La Solución + Diferenciación** *(Pertinencia 20 + Innovación 20 = 40 pts)* | **Christian** *(Civil)* | Flujo de 4 etapas de KipuBIM 5D (conector 1-clic + web) y las 3 alertas (Duplicidades, Desfases 2D/3D, Partidas Fantasma). |
| **1:23 – 1:45** | 22 s | **Uso previsto de BIM** *(25 pts · Desempate #1 — parte 1)* | **María** *(Arq.)* | Captura real de Revit (`ElementId`, áreas, volúmenes) + botón 1-clic de sincronización y cruce con capas `DXF`. |
| **1:45 – 2:15** | 30 s | **Uso previsto de IA + Arquitectura** *(25 pts · Desempate #1 — parte 2)* | **Rodrigo** *(Soft.)* | Diagrama híbrido: `Plugin 1-clic / Carga Web → Contrato JSON` + `IA (RAG + % Confianza + Revisión Humana + Diff)` separado de `Motor Determinista Python`. |
| **2:15 – 2:50** | 35 s | **Impacto, Contraste y Viabilidad Full Day** *(Viabilidad 10 pts + Obligatorio)* | **Gabriela** *(Ind.)* | Mockup de dashboard (escenarios, ahorro vs. adendas, contraste Excel/S10) + alcance acotado del sábado 28. |

---

## Guion Base (KipuBIM 5D — Arquitectura Híbrida)

### 0:00 – 0:18 | Gancho + Equipo — Rodrigo
> "¿Sabían que la mayoría de sobrecostos en obra nacen antes de colocar un solo ladrillo, por planos 2D desconectados de los metrados? Somos **[Nombre del Equipo]**, postulantes al **Reto 3**, y presentamos **KipuBIM 5D**. Nuestro equipo multidisciplinario está integrado por **Erick** y **María** en Arquitectura, **Christian** en Ingeniería Civil, **Gabriela** en Ingeniería Industrial y **Rodrigo** en Ingeniería de Software."

### 0:18 – 0:48 | El Problema — Erick (Arquitectura)
> "En Arequipa y en todo el Perú, la mayoría de edificaciones multifamiliares y comerciales medianas aún se diseña en AutoCAD 2D por costumbre y menor costo inicial. Esto genera información fragmentada, diferencias entre planos y metrados en Excel, y días de trabajo manual propensos a error que terminan en adendas en obra. Migrar manualmente de CAD a BIM solo para presupuestar resulta lento y costoso; y aun con modelos BIM, los metrados automáticos fallan al omitir partidas que no se modelan en 3D."

### 0:48 – 1:23 | La Solución — Christian (Civil)
> "**KipuBIM 5D** es una plataforma de auditoría presupuestal y control de cambios que funciona en 4 etapas sin fricción:
> Primero, recibe los datos con un **conector ligero de 1 clic desde Revit o AutoCAD**, o cargando directamente planos `DXF`, modelos `IFC` y el Excel preliminar en la web.
> Segundo, audita 3 alertas críticas: **duplicidades**, **desfases 2D/3D** y **Partidas Fantasma** —partidas dependientes que no se modelan en 3D, como encofrados, curado o tarrajeos, además de elementos omitidos en el Excel—.
> Tercero, aplica un motor determinista con APUs reales de Arequipa y compara versiones `v1` y `v2` (*Budget Diff*).
> Cuarto, entrega escenarios y contraste directo contra Excel/S10."

### 1:23 – 1:45 | Uso previsto de BIM — María (Arquitectura)
> "En KipuBIM 5D, BIM es la fuente estructurada de datos 5D. Mediante nuestro conector ligero de Revit o archivos `IFC`, extraemos el `ElementId`, volúmenes, áreas de caras, niveles y relaciones constructivas, y los cruzamos con capas estándar de `DXF`. Así, cada partida queda trazada a su elemento exacto y al hacer clic en una alerta se resalta en 3D para corregirla de inmediato."

### 1:45 – 2:15 | Uso previsto de IA — Rodrigo (Software)
> "Todo se comunica mediante un **contrato JSON único**, logrando cero fricción para el proyectista y acceso web para gerencia. Para garantizar **cero alucinaciones matemáticas**, la IA nunca suma ni multiplica: usamos recuperación normativa sobre el Reglamento Nacional de Metrados para clasificar capas CAD o familias mal nombradas, inferir partidas fantasma y redactar el informe del `Budget Diff`. Cada sugerencia muestra su **porcentaje de confianza**, cita la norma y activa una **bandera de revisión profesional** cuando es baja. El cálculo lo ejecuta un motor determinista en Python, siempre como apoyo verificable al ingeniero."

### 2:15 – 2:50 | Resultados y Viabilidad Full Day — Gabriela (Industrial)
> "Con KipuBIM 5D reducimos la auditoría de metrados de días a minutos, simulamos escenarios de variación de insumos y alternativas evaluando costo, merma y plazo, y cuantificamos el ahorro frente a adendas en obra.
> Para el Full Day del sábado 28 nuestro alcance es 100 % viable: trabajaremos sobre **1 edificación de prueba en versiones `v1` y `v2`**, con **30 a 40 partidas reales de Arequipa**, conector ligero en Revit más carga web `DXF`/Excel como respaldo, y **tabla final de contraste contra un presupuesto manual en Excel/S10**. ¡Gracias!"

---

## Checklist Anti-Descalificación (Secciones 7.2, 7.3 y 9.1)

- [ ] Duración **≤ 3:00 exactos** (meta: 2:45 – 2:55).
- [ ] Enlace público verificado en **ventana de incógnito** sin sesión iniciada.
- [ ] **5 integrantes** acreditados como estudiantes de pregrado vigentes.
- [ ] Mínimo **2 estudiantes de pregrado de la UNSA**.
- [ ] Un solo reto seleccionado: **Reto 3**.
- [ ] Los 5 requisitos del video cubiertos: equipo, problema, solución, uso de BIM + IA, y resultado esperado.
