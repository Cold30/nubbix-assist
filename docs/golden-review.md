# Golden dataset — guía para revisión humana

**Estado: revisión humana de las 30 preguntas confirmada por el desarrollador.**
Revisor humano: **Desarrollador del proyecto**. Fecha: **2026-11-28**,
zona horaria de Argentina (`America/Argentina/Buenos_Aires`, UTC−03:00).
La hora exacta no fue informada. No se solicitaron correcciones.

Declaración expresa recibida del desarrollador:

> Confirmo que realicé la revisión humana de las 30 preguntas del golden dataset y sus evidencias, incluyendo la comprobación de los tres negativos en el corpus completo. Observaciones: Sin observaciones adicionales.

El registro acredita esa declaración del desarrollador; no representa una segunda
revisión independiente de Codex. Las comprobaciones automáticas de hashes, offsets
y citas y el trabajo asistido por IA se distinguen de la revisión humana declarada.
El dataset canónico y sus etiquetas no se modificaron.

Versión: `golden-retrieval-v1`. Dataset canónico SHA-256:
`77b106a325ecaa50316a8e042b5fbcda2ad5672852de2c5a92c5ffc1fd63c0be`.

30 preguntas: 27 respondibles y tres negativas; 35 unidades de evidencia originales.
Offsets de caracteres Unicode base cero, intervalos `[inicio, fin)`, sobre texto LF.
Cada cita fue cotejada automáticamente con su documento y hash; esa comprobación
no equivale a revisión humana de suficiencia, ambigüedad o corrección de la referencia.

## Cómo revisar

Leer la pregunta, la respuesta de referencia y las citas en el original. Comprobar
condiciones, excepciones, plazos y suficiencia; en casos multidocumento, todas las
partes. Para negativas, leer los tres originales y confirmar la ausencia de respuesta.
Registrar observaciones sin editar el golden congelado. Las correcciones requieren
otra versión y no pueden trasladarse retroactivamente al benchmark.

Los campos siguientes registran la confirmación global del desarrollador para las 30
preguntas, incluidos los tres negativos contrastados con el corpus completo. [Etiquetas derivadas por estrategia](academic/sprint62/expected-chunks-v1.json).

## Índice

- [HR01](#hr01) — Con siete meses en Nubbix, ¿cuántos días de vacaciones tengo y con qué anticipación los pido?
- [HR02](#hr02) — ¿Qué licencia remunerada corresponde al progenitor no gestante por adopción?
- [HR03](#hr03) — Me caso: ¿cuánto dura mi permiso pago?
- [HR04](#hr04) — ¿Cuál es el tope anual y por examen de la licencia universitaria?
- [HR05](#hr05) — Para trabajar 20 días seguidos desde otro país, ¿quiénes deben aprobar?
- [HR06](#hr06) — Si falto por enfermedad, ¿a quién aviso, por dónde y antes de qué hora?
- [HR07](#hr07) — Después de cuatro días de ausencia médica, ¿qué justificativo entrego y hasta cuándo?
- [HR08](#hr08) — ¿Un feriado puente se toma automáticamente como día no laborable?
- [IT01](#it01) — ¿Por qué vía solicito acceso a AWS o Jira?
- [IT02](#it02) — ¿Cuál es el plazo estándar de lectura y quién autoriza permisos de Producción?
- [IT03](#it03) — Robaron mi notebook corporativa fuera de casa: ¿cómo aviso y cuándo presento la denuncia?
- [IT04](#it04) — ¿Qué aplicaciones puedo usar para el segundo factor en cuentas corporativas?
- [IT05](#it05) — ¿Cuándo vence la clave de Google Workspace y cuál es su longitud mínima?
- [IT06](#it06) — ¿Con qué frecuencia se respaldan las bases productivas y cuánto se conservan las copias?
- [IT07](#it07) — ¿Debo usar VPN corporativa si me conecto desde el Wi-Fi de un aeropuerto?
- [IT08](#it08) — Al salir de Nubbix, ¿cuándo desactivan mis accesos y hasta cuándo puedo devolver la laptop?
- [FI01](#fi01) — ¿Qué tipo de comprobantes necesito para rendir gastos de viaje y a nombre de quién?
- [FI02](#fi02) — ¿Cuál es el máximo diario de almuerzo o cena corporativa durante un viaje?
- [FI03](#fi03) — ¿Dónde y antes de qué día cargo rendiciones? ¿Qué pasa si ingreso el reintegro después del 25?
- [FI04](#fi04) — Una licencia SaaS cuesta USD 150: ¿qué aprobación alcanza?
- [FI05](#fi05) — Para una compra de USD 2500, ¿qué presupuestos y aprobación se exigen?
- [FI06](#fi06) — ¿Cuándo depositan el salario y cuándo puedo descargar el recibo?
- [FI07](#fi07) — ¿Un curso sin relación con mi función profesional se reintegra?
- [FI08](#fi08) — ¿Qué datos fiscales debe incluir la factura del proveedor y cuánto se guarda?
- [MX01](#mx01) — ¿Qué cubre el crédito de capacitación de HR y cómo y en qué plazo rindo un curso ante Finance?
- [MX02](#mx02) — Si se rompe mi equipo durante un viaje, ¿cómo consigo uno temporal y qué comprobantes exige el reintegro asociado?
- [MX03](#mx03) — ¿Qué estipendio mensual de home office tengo y afecta trabajar remoto al bono por desempeño?
- [OO01](#oo01) — ¿Cuántas semanas de licencia recibe la persona gestante?
- [OO02](#oo02) — ¿Cuál es el nombre de la persona que ocupa el cargo de CISO?
- [OO03](#oo03) — ¿Qué tasa de interés cobra Nubbix por préstamos personales a empleados?

## HR01

**Pregunta:** Con siete meses en Nubbix, ¿cuántos días de vacaciones tengo y con qué anticipación los pido?

**Categoría:** `condition` · **Comportamiento esperado:** `answer`.

**Respuesta esperada — referencia congelada:**

14 días corridos anuales; solicitud en el portal de People con al menos 15 días de anticipación.

**Evidencia original:**

### HR01-e1

Documento: [hr_policies.md](../data/corpus/hr_policies.md) · líneas 4–4.
Offsets: `[68, 267)` · SHA-256 del documento: `1233f34807badbc12fe2666fc3dbb44331fdb56e662fd8bfec9619a1315c78ee`.

> Todos los empleados con más de 6 meses en Nubbix tienen derecho a 14 días corridos de vacaciones anuales. Las solicitudes deben ingresarse en el portal de People con al menos 15 días de anticipación.

- [x] Revisión humana realizada: referencia, condiciones y suficiencia de evidencias (confirmación del desarrollador).
- Revisor humano: Desarrollador del proyecto · Fecha: 2026-11-28 (Argentina, UTC−03:00).
- Observaciones: Sin observaciones adicionales. No se solicitaron correcciones.

## HR02

**Pregunta:** ¿Qué licencia remunerada corresponde al progenitor no gestante por adopción?

**Categoría:** `factual` · **Comportamiento esperado:** `answer`.

**Respuesta esperada — referencia congelada:**

15 días corridos.

**Evidencia original:**

### HR02-e1

Documento: [hr_policies.md](../data/corpus/hr_policies.md) · líneas 6–6.
Offsets: `[310, 383)` · SHA-256 del documento: `1233f34807badbc12fe2666fc3dbb44331fdb56e662fd8bfec9619a1315c78ee`.

> - Nacimiento o adopción: 15 días corridos para el progenitor no gestante.

- [x] Revisión humana realizada: referencia, condiciones y suficiencia de evidencias (confirmación del desarrollador).
- Revisor humano: Desarrollador del proyecto · Fecha: 2026-11-28 (Argentina, UTC−03:00).
- Observaciones: Sin observaciones adicionales. No se solicitaron correcciones.

## HR03

**Pregunta:** Me caso: ¿cuánto dura mi permiso pago?

**Categoría:** `paraphrase` · **Comportamiento esperado:** `answer`.

**Respuesta esperada — referencia congelada:**

10 días corridos.

**Evidencia original:**

### HR03-e1

Documento: [hr_policies.md](../data/corpus/hr_policies.md) · líneas 7–7.
Offsets: `[384, 415)` · SHA-256 del documento: `1233f34807badbc12fe2666fc3dbb44331fdb56e662fd8bfec9619a1315c78ee`.

> - Matrimonio: 10 días corridos.

- [x] Revisión humana realizada: referencia, condiciones y suficiencia de evidencias (confirmación del desarrollador).
- Revisor humano: Desarrollador del proyecto · Fecha: 2026-11-28 (Argentina, UTC−03:00).
- Observaciones: Sin observaciones adicionales. No se solicitaron correcciones.

## HR04

**Pregunta:** ¿Cuál es el tope anual y por examen de la licencia universitaria?

**Categoría:** `condition` · **Comportamiento esperado:** `answer`.

**Respuesta esperada — referencia congelada:**

Hasta 10 días al año, máximo 2 días por examen.

**Evidencia original:**

### HR04-e1

Documento: [hr_policies.md](../data/corpus/hr_policies.md) · líneas 9–9.
Offsets: `[494, 591)` · SHA-256 del documento: `1233f34807badbc12fe2666fc3dbb44331fdb56e662fd8bfec9619a1315c78ee`.

> - Días por estudio: Hasta 10 días al año para exámenes universitarios (máximo 2 días por examen).

- [x] Revisión humana realizada: referencia, condiciones y suficiencia de evidencias (confirmación del desarrollador).
- Revisor humano: Desarrollador del proyecto · Fecha: 2026-11-28 (Argentina, UTC−03:00).
- Observaciones: Sin observaciones adicionales. No se solicitaron correcciones.

## HR05

**Pregunta:** Para trabajar 20 días seguidos desde otro país, ¿quiénes deben aprobar?

**Categoría:** `condition` · **Comportamiento esperado:** `answer`.

**Respuesta esperada — referencia congelada:**

El Manager y la Gerencia de People deben dar aprobación expresa.

**Evidencia original:**

### HR05-e1

Documento: [hr_policies.md](../data/corpus/hr_policies.md) · líneas 14–14.
Offsets: `[903, 1068)` · SHA-256 del documento: `1233f34807badbc12fe2666fc3dbb44331fdb56e662fd8bfec9619a1315c78ee`.

> Para trabajar en forma remota desde fuera del país de residencia por más de 14 días consecutivos, se requiere aprobación expresa del Manager y la Gerencia de People.

- [x] Revisión humana realizada: referencia, condiciones y suficiencia de evidencias (confirmación del desarrollador).
- Revisor humano: Desarrollador del proyecto · Fecha: 2026-11-28 (Argentina, UTC−03:00).
- Observaciones: Sin observaciones adicionales. No se solicitaron correcciones.

## HR06

**Pregunta:** Si falto por enfermedad, ¿a quién aviso, por dónde y antes de qué hora?

**Categoría:** `technical` · **Comportamiento esperado:** `answer`.

**Respuesta esperada — referencia congelada:**

Al Manager y a People por Slack #people-avisos, antes de las 10 AM del día de ausencia.

**Evidencia original:**

### HR06-e1

Documento: [hr_policies.md](../data/corpus/hr_policies.md) · líneas 17–17.
Offsets: `[1111, 1279)` · SHA-256 del documento: `1233f34807badbc12fe2666fc3dbb44331fdb56e662fd8bfec9619a1315c78ee`.

> Ante una enfermedad o accidente, el empleado debe avisar a su Manager y a People antes de las 10 AM del día de la ausencia, utilizando el canal de Slack #people-avisos.

- [x] Revisión humana realizada: referencia, condiciones y suficiencia de evidencias (confirmación del desarrollador).
- Revisor humano: Desarrollador del proyecto · Fecha: 2026-11-28 (Argentina, UTC−03:00).
- Observaciones: Sin observaciones adicionales. No se solicitaron correcciones.

## HR07

**Pregunta:** Después de cuatro días de ausencia médica, ¿qué justificativo entrego y hasta cuándo?

**Categoría:** `condition` · **Comportamiento esperado:** `answer`.

**Respuesta esperada — referencia congelada:**

Certificado médico digitalizado dentro de las 48 horas de la reincorporación.

**Evidencia original:**

### HR07-e1

Documento: [hr_policies.md](../data/corpus/hr_policies.md) · líneas 19–19.
Offsets: `[1389, 1517)` · SHA-256 del documento: `1233f34807badbc12fe2666fc3dbb44331fdb56e662fd8bfec9619a1315c78ee`.

> Las ausencias de 4 días o más requieren certificado médico digitalizado, adjuntado dentro de las 48 horas de la reincorporación.

- [x] Revisión humana realizada: referencia, condiciones y suficiencia de evidencias (confirmación del desarrollador).
- Revisor humano: Desarrollador del proyecto · Fecha: 2026-11-28 (Argentina, UTC−03:00).
- Observaciones: Sin observaciones adicionales. No se solicitaron correcciones.

## HR08

**Pregunta:** ¿Un feriado puente se toma automáticamente como día no laborable?

**Categoría:** `condition` · **Comportamiento esperado:** `answer`.

**Respuesta esperada — referencia congelada:**

Solo si el equipo lo aprueba con al menos 5 días de anticipación.

**Evidencia original:**

### HR08-e1

Documento: [hr_policies.md](../data/corpus/hr_policies.md) · líneas 30–30.
Offsets: `[2309, 2457)` · SHA-256 del documento: `1233f34807badbc12fe2666fc3dbb44331fdb56e662fd8bfec9619a1315c78ee`.

> Los feriados puente definidos por el Gobierno se toman como día no laborable únicamente si el equipo lo aprueba con al menos 5 días de anticipación.

- [x] Revisión humana realizada: referencia, condiciones y suficiencia de evidencias (confirmación del desarrollador).
- Revisor humano: Desarrollador del proyecto · Fecha: 2026-11-28 (Argentina, UTC−03:00).
- Observaciones: Sin observaciones adicionales. No se solicitaron correcciones.

## IT01

**Pregunta:** ¿Por qué vía solicito acceso a AWS o Jira?

**Categoría:** `technical` · **Comportamiento esperado:** `answer`.

**Respuesta esperada — referencia congelada:**

Mediante ticket en la mesa de ayuda de IT.

**Evidencia original:**

### IT01-e1

Documento: [it_manual.md](../data/corpus/it_manual.md) · líneas 4–4.
Offsets: `[72, 185)` · SHA-256 del documento: `65f92df2e93fdb1777c4c1f8fa74b90e5af777e558cb861d5248ad2204bf2777`.

> Los accesos a sistemas (GitHub, AWS, VPN, GCP, Jira) deben solicitarse mediante ticket en la mesa de ayuda de IT.

- [x] Revisión humana realizada: referencia, condiciones y suficiencia de evidencias (confirmación del desarrollador).
- Revisor humano: Desarrollador del proyecto · Fecha: 2026-11-28 (Argentina, UTC−03:00).
- Observaciones: Sin observaciones adicionales. No se solicitaron correcciones.

## IT02

**Pregunta:** ¿Cuál es el plazo estándar de lectura y quién autoriza permisos de Producción?

**Categoría:** `condition` · **Comportamiento esperado:** `answer`.

**Respuesta esperada — referencia congelada:**

4 horas hábiles para lectura; Producción requiere aprobación del Tech Lead y el CISO.

**Evidencia original:**

### IT02-e1

Documento: [it_manual.md](../data/corpus/it_manual.md) · líneas 5–5.
Offsets: `[186, 390)` · SHA-256 del documento: `65f92df2e93fdb1777c4c1f8fa74b90e5af777e558cb861d5248ad2204bf2777`.

> El tiempo estándar de resolución para permisos de lectura es de 4 horas hábiles. Accesos con permisos de Administrador o Producción requieren doble aprobación: el Tech Lead del equipo y el CISO de Nubbix.

- [x] Revisión humana realizada: referencia, condiciones y suficiencia de evidencias (confirmación del desarrollador).
- Revisor humano: Desarrollador del proyecto · Fecha: 2026-11-28 (Argentina, UTC−03:00).
- Observaciones: Sin observaciones adicionales. No se solicitaron correcciones.

## IT03

**Pregunta:** Robaron mi notebook corporativa fuera de casa: ¿cómo aviso y cuándo presento la denuncia?

**Categoría:** `multiple_evidence` · **Comportamiento esperado:** `answer`.

**Respuesta esperada — referencia congelada:**

Avisar inmediatamente a #it-ops y a it@nubbix.com; presentar denuncia policial dentro de 48 horas.

**Evidencia original:**

### IT03-e1

Documento: [it_manual.md](../data/corpus/it_manual.md) · líneas 11–11.
Offsets: `[668, 756)` · SHA-256 del documento: `65f92df2e93fdb1777c4c1f8fa74b90e5af777e558cb861d5248ad2204bf2777`.

> 1. Notificar inmediatamente al canal de Slack #it-ops y enviar un email a it@nubbix.com.

### IT03-e2

Documento: [it_manual.md](../data/corpus/it_manual.md) · líneas 12–12.
Offsets: `[757, 866)` · SHA-256 del documento: `65f92df2e93fdb1777c4c1f8fa74b90e5af777e558cb861d5248ad2204bf2777`.

> 2. Presentar la denuncia policial correspondiente dentro de las 48 horas en caso de robo fuera del domicilio.

- [x] Revisión humana realizada: referencia, condiciones y suficiencia de evidencias (confirmación del desarrollador).
- Revisor humano: Desarrollador del proyecto · Fecha: 2026-11-28 (Argentina, UTC−03:00).
- Observaciones: Sin observaciones adicionales. No se solicitaron correcciones.

## IT04

**Pregunta:** ¿Qué aplicaciones puedo usar para el segundo factor en cuentas corporativas?

**Categoría:** `technical` · **Comportamiento esperado:** `answer`.

**Respuesta esperada — referencia congelada:**

Google Authenticator o 1Password.

**Evidencia original:**

### IT04-e1

Documento: [it_manual.md](../data/corpus/it_manual.md) · líneas 15–15.
Offsets: `[902, 1058)` · SHA-256 del documento: `65f92df2e93fdb1777c4c1f8fa74b90e5af777e558cb861d5248ad2204bf2777`.

> Todos los colaboradores deben activar Autenticación de Dos Factores (MFA) vía aplicación Google Authenticator o 1Password en todas las cuentas corporativas.

- [x] Revisión humana realizada: referencia, condiciones y suficiencia de evidencias (confirmación del desarrollador).
- Revisor humano: Desarrollador del proyecto · Fecha: 2026-11-28 (Argentina, UTC−03:00).
- Observaciones: Sin observaciones adicionales. No se solicitaron correcciones.

## IT05

**Pregunta:** ¿Cuándo vence la clave de Google Workspace y cuál es su longitud mínima?

**Categoría:** `technical` · **Comportamiento esperado:** `answer`.

**Respuesta esperada — referencia congelada:**

Expira cada 90 días y debe tener al menos 16 caracteres.

**Evidencia original:**

### IT05-e1

Documento: [it_manual.md](../data/corpus/it_manual.md) · líneas 16–16.
Offsets: `[1059, 1158)` · SHA-256 del documento: `65f92df2e93fdb1777c4c1f8fa74b90e5af777e558cb861d5248ad2204bf2777`.

> Las contraseñas de Google Workspace expiran cada 90 días y deben poseer un mínimo de 16 caracteres.

- [x] Revisión humana realizada: referencia, condiciones y suficiencia de evidencias (confirmación del desarrollador).
- Revisor humano: Desarrollador del proyecto · Fecha: 2026-11-28 (Argentina, UTC−03:00).
- Observaciones: Sin observaciones adicionales. No se solicitaron correcciones.

## IT06

**Pregunta:** ¿Con qué frecuencia se respaldan las bases productivas y cuánto se conservan las copias?

**Categoría:** `paraphrase` · **Comportamiento esperado:** `answer`.

**Respuesta esperada — referencia congelada:**

Cada 6 horas, con retención de 90 días.

**Evidencia original:**

### IT06-e1

Documento: [it_manual.md](../data/corpus/it_manual.md) · líneas 21–21.
Offsets: `[1478, 1595)` · SHA-256 del documento: `65f92df2e93fdb1777c4c1f8fa74b90e5af777e558cb861d5248ad2204bf2777`.

> Los backups de las bases de datos productivas se ejecutan de forma automática cada 6 horas y se retienen por 90 días.

- [x] Revisión humana realizada: referencia, condiciones y suficiencia de evidencias (confirmación del desarrollador).
- Revisor humano: Desarrollador del proyecto · Fecha: 2026-11-28 (Argentina, UTC−03:00).
- Observaciones: Sin observaciones adicionales. No se solicitaron correcciones.

## IT07

**Pregunta:** ¿Debo usar VPN corporativa si me conecto desde el Wi-Fi de un aeropuerto?

**Categoría:** `technical` · **Comportamiento esperado:** `answer`.

**Respuesta esperada — referencia congelada:**

Sí, es obligatorio desde redes Wi-Fi públicas.

**Evidencia original:**

### IT07-e1

Documento: [it_manual.md](../data/corpus/it_manual.md) · líneas 22–22.
Offsets: `[1596, 1716)` · SHA-256 del documento: `65f92df2e93fdb1777c4c1f8fa74b90e5af777e558cb861d5248ad2204bf2777`.

> El uso de la VPN corporativa es obligatorio al conectarse desde redes Wi-Fi públicas, como aeropuertos, cafés u hoteles.

- [x] Revisión humana realizada: referencia, condiciones y suficiencia de evidencias (confirmación del desarrollador).
- Revisor humano: Desarrollador del proyecto · Fecha: 2026-11-28 (Argentina, UTC−03:00).
- Observaciones: Sin observaciones adicionales. No se solicitaron correcciones.

## IT08

**Pregunta:** Al salir de Nubbix, ¿cuándo desactivan mis accesos y hasta cuándo puedo devolver la laptop?

**Categoría:** `multiple_evidence` · **Comportamiento esperado:** `answer`.

**Respuesta esperada — referencia congelada:**

IT desactiva accesos dentro de 24 horas de la notificación de People; el equipo se devuelve antes del último día hábil.

**Evidencia original:**

### IT08-e1

Documento: [it_manual.md](../data/corpus/it_manual.md) · líneas 30–30.
Offsets: `[2303, 2462)` · SHA-256 del documento: `65f92df2e93fdb1777c4c1f8fa74b90e5af777e558cb861d5248ad2204bf2777`.

> Cuando un colaborador deja Nubbix, IT desactiva todos sus accesos (GitHub, AWS, VPN, Google Workspace) dentro de las 24 horas de notificada la baja por People.

### IT08-e2

Documento: [it_manual.md](../data/corpus/it_manual.md) · líneas 31–31.
Offsets: `[2463, 2608)` · SHA-256 del documento: `65f92df2e93fdb1777c4c1f8fa74b90e5af777e558cb861d5248ad2204bf2777`.

> El equipo asignado (MacBook o Dell XPS) debe devolverse a la oficina central o a un punto de retiro coordinado con IT antes del último día hábil.

- [x] Revisión humana realizada: referencia, condiciones y suficiencia de evidencias (confirmación del desarrollador).
- Revisor humano: Desarrollador del proyecto · Fecha: 2026-11-28 (Argentina, UTC−03:00).
- Observaciones: Sin observaciones adicionales. No se solicitaron correcciones.

## FI01

**Pregunta:** ¿Qué tipo de comprobantes necesito para rendir gastos de viaje y a nombre de quién?

**Categoría:** `factual` · **Comportamiento esperado:** `answer`.

**Respuesta esperada — referencia congelada:**

Facturas A o B a nombre de Nubbix S.A.

**Evidencia original:**

### FI01-e1

Documento: [finance_processes.md](../data/corpus/finance_processes.md) · líneas 5–5.
Offsets: `[209, 282)` · SHA-256 del documento: `b8d558ced1f16eb5138f3609488edfb27ac83fa01e70a2764b47ba116f90ae99`.

> - Todos los comprobantes deben ser facturas A o B a nombre de Nubbix S.A.

- [x] Revisión humana realizada: referencia, condiciones y suficiencia de evidencias (confirmación del desarrollador).
- Revisor humano: Desarrollador del proyecto · Fecha: 2026-11-28 (Argentina, UTC−03:00).
- Observaciones: Sin observaciones adicionales. No se solicitaron correcciones.

## FI02

**Pregunta:** ¿Cuál es el máximo diario de almuerzo o cena corporativa durante un viaje?

**Categoría:** `factual` · **Comportamiento esperado:** `answer`.

**Respuesta esperada — referencia congelada:**

$25,000 ARS.

**Evidencia original:**

### FI02-e1

Documento: [finance_processes.md](../data/corpus/finance_processes.md) · líneas 6–6.
Offsets: `[283, 377)` · SHA-256 del documento: `b8d558ced1f16eb5138f3609488edfb27ac83fa01e70a2764b47ba116f90ae99`.

> - El monto máximo diario permitido para almuerzo/cena corporativa en viajes es de $25,000 ARS.

- [x] Revisión humana realizada: referencia, condiciones y suficiencia de evidencias (confirmación del desarrollador).
- Revisor humano: Desarrollador del proyecto · Fecha: 2026-11-28 (Argentina, UTC−03:00).
- Observaciones: Sin observaciones adicionales. No se solicitaron correcciones.

## FI03

**Pregunta:** ¿Dónde y antes de qué día cargo rendiciones? ¿Qué pasa si ingreso el reintegro después del 25?

**Categoría:** `multiple_evidence` · **Comportamiento esperado:** `answer`.

**Respuesta esperada — referencia congelada:**

En ExpenseHub antes del día 25; los ingresados después del 25 pasan al ciclo del mes siguiente.

**Evidencia original:**

### FI03-e1

Documento: [finance_processes.md](../data/corpus/finance_processes.md) · líneas 7–7.
Offsets: `[378, 472)` · SHA-256 del documento: `b8d558ced1f16eb5138f3609488edfb27ac83fa01e70a2764b47ba116f90ae99`.

> - Las rendiciones deben ser cargadas en la plataforma ExpenseHub antes del día 25 de cada mes.

### FI03-e2

Documento: [finance_processes.md](../data/corpus/finance_processes.md) · líneas 8–8.
Offsets: `[473, 569)` · SHA-256 del documento: `b8d558ced1f16eb5138f3609488edfb27ac83fa01e70a2764b47ba116f90ae99`.

> - Reintegros ingresados después del día 25 se procesarán en el ciclo de pagos del mes siguiente.

- [x] Revisión humana realizada: referencia, condiciones y suficiencia de evidencias (confirmación del desarrollador).
- Revisor humano: Desarrollador del proyecto · Fecha: 2026-11-28 (Argentina, UTC−03:00).
- Observaciones: Sin observaciones adicionales. No se solicitaron correcciones.

## FI04

**Pregunta:** Una licencia SaaS cuesta USD 150: ¿qué aprobación alcanza?

**Categoría:** `condition` · **Comportamiento esperado:** `answer`.

**Respuesta esperada — referencia congelada:**

La del Manager directo, por ser menor a USD 200.

**Evidencia original:**

### FI04-e1

Documento: [finance_processes.md](../data/corpus/finance_processes.md) · líneas 11–11.
Offsets: `[618, 743)` · SHA-256 del documento: `b8d558ced1f16eb5138f3609488edfb27ac83fa01e70a2764b47ba116f90ae99`.

> Para compras de software, licencias SaaS o insumos de oficina menores a USD 200, basta con la aprobación del Manager directo.

- [x] Revisión humana realizada: referencia, condiciones y suficiencia de evidencias (confirmación del desarrollador).
- Revisor humano: Desarrollador del proyecto · Fecha: 2026-11-28 (Argentina, UTC−03:00).
- Observaciones: Sin observaciones adicionales. No se solicitaron correcciones.

## FI05

**Pregunta:** Para una compra de USD 2500, ¿qué presupuestos y aprobación se exigen?

**Categoría:** `condition` · **Comportamiento esperado:** `answer`.

**Respuesta esperada — referencia congelada:**

Comparativa de al menos 2 presupuestos y aprobación del CFO.

**Evidencia original:**

### FI05-e1

Documento: [finance_processes.md](../data/corpus/finance_processes.md) · líneas 13–13.
Offsets: `[833, 949)` · SHA-256 del documento: `b8d558ced1f16eb5138f3609488edfb27ac83fa01e70a2764b47ba116f90ae99`.

> Toda compra superior a USD 2000 requiere comparativa de al menos 2 presupuestos de proveedores y aprobación del CFO.

- [x] Revisión humana realizada: referencia, condiciones y suficiencia de evidencias (confirmación del desarrollador).
- Revisor humano: Desarrollador del proyecto · Fecha: 2026-11-28 (Argentina, UTC−03:00).
- Observaciones: Sin observaciones adicionales. No se solicitaron correcciones.

## FI06

**Pregunta:** ¿Cuándo depositan el salario y cuándo puedo descargar el recibo?

**Categoría:** `multiple_evidence` · **Comportamiento esperado:** `answer`.

**Respuesta esperada — referencia congelada:**

El último día hábil del mes; el recibo está en People el primer día hábil del mes posterior.

**Evidencia original:**

### FI06-e1

Documento: [finance_processes.md](../data/corpus/finance_processes.md) · líneas 16–16.
Offsets: `[991, 1144)` · SHA-256 del documento: `b8d558ced1f16eb5138f3609488edfb27ac83fa01e70a2764b47ba116f90ae99`.

> El pago de haberes (sueldos) se efectúa el último día hábil de cada mes calendario mediante transferencia bancaria a la cuenta declarada por el empleado.

### FI06-e2

Documento: [finance_processes.md](../data/corpus/finance_processes.md) · líneas 17–17.
Offsets: `[1145, 1270)` · SHA-256 del documento: `b8d558ced1f16eb5138f3609488edfb27ac83fa01e70a2764b47ba116f90ae99`.

> Los recibos de sueldo digitales están disponibles para descarga en el portal de People el primer día hábil del mes posterior.

- [x] Revisión humana realizada: referencia, condiciones y suficiencia de evidencias (confirmación del desarrollador).
- Revisor humano: Desarrollador del proyecto · Fecha: 2026-11-28 (Argentina, UTC−03:00).
- Observaciones: Sin observaciones adicionales. No se solicitaron correcciones.

## FI07

**Pregunta:** ¿Un curso sin relación con mi función profesional se reintegra?

**Categoría:** `paraphrase` · **Comportamiento esperado:** `answer`.

**Respuesta esperada — referencia congelada:**

No se reembolsan cursos sin relación con la función técnica o profesional.

**Evidencia original:**

### FI07-e1

Documento: [finance_processes.md](../data/corpus/finance_processes.md) · líneas 22–22.
Offsets: `[1688, 1791)` · SHA-256 del documento: `b8d558ced1f16eb5138f3609488edfb27ac83fa01e70a2764b47ba116f90ae99`.

> No se reembolsan cursos que no estén relacionados con la función técnica o profesional del colaborador.

- [x] Revisión humana realizada: referencia, condiciones y suficiencia de evidencias (confirmación del desarrollador).
- Revisor humano: Desarrollador del proyecto · Fecha: 2026-11-28 (Argentina, UTC−03:00).
- Observaciones: Sin observaciones adicionales. No se solicitaron correcciones.

## FI08

**Pregunta:** ¿Qué datos fiscales debe incluir la factura del proveedor y cuánto se guarda?

**Categoría:** `multiple_evidence` · **Comportamiento esperado:** `answer`.

**Respuesta esperada — referencia congelada:**

CUIT, condición frente al IVA y detalle de ítems; archivo digital en Drive de Finance por un mínimo de 10 años.

**Evidencia original:**

### FI08-e1

Documento: [finance_processes.md](../data/corpus/finance_processes.md) · líneas 30–30.
Offsets: `[2313, 2449)` · SHA-256 del documento: `b8d558ced1f16eb5138f3609488edfb27ac83fa01e70a2764b47ba116f90ae99`.

> Todas las facturas emitidas por proveedores a Nubbix S.A. deben incluir CUIT, condición frente al IVA y detalle de los ítems facturados.

### FI08-e2

Documento: [finance_processes.md](../data/corpus/finance_processes.md) · líneas 31–31.
Offsets: `[2450, 2590)` · SHA-256 del documento: `b8d558ced1f16eb5138f3609488edfb27ac83fa01e70a2764b47ba116f90ae99`.

> Los comprobantes se archivan digitalmente en el Google Drive de Finance durante un mínimo de 10 años, según la normativa impositiva vigente.

- [x] Revisión humana realizada: referencia, condiciones y suficiencia de evidencias (confirmación del desarrollador).
- Revisor humano: Desarrollador del proyecto · Fecha: 2026-11-28 (Argentina, UTC−03:00).
- Observaciones: Sin observaciones adicionales. No se solicitaron correcciones.

## MX01

**Pregunta:** ¿Qué cubre el crédito de capacitación de HR y cómo y en qué plazo rindo un curso ante Finance?

**Categoría:** `cross_document` · **Comportamiento esperado:** `answer`.

**Respuesta esperada — referencia congelada:**

USD 500 anuales para cursos, certificaciones y libros de tecnología; factura del curso o certificación en ExpenseHub dentro de 30 días de la compra.

**Evidencia original:**

### MX01-e1

Documento: [hr_policies.md](../data/corpus/hr_policies.md) · líneas 34–34.
Offsets: `[2562, 2732)` · SHA-256 del documento: `1233f34807badbc12fe2666fc3dbb44331fdb56e662fd8bfec9619a1315c78ee`.

> - Crédito de capacitación: USD 500 anuales reembolsables para cursos, certificaciones y libros de tecnología. La rendición del gasto se gestiona con el equipo de Finance.

### MX01-e2

Documento: [finance_processes.md](../data/corpus/finance_processes.md) · líneas 20–20.
Offsets: `[1327, 1508)` · SHA-256 del documento: `b8d558ced1f16eb5138f3609488edfb27ac83fa01e70a2764b47ba116f90ae99`.

> El crédito de capacitación otorgado por People (USD 500 anuales) se rinde cargando la factura del curso o certificación en ExpenseHub, dentro de los 30 días posteriores a la compra.

- [x] Revisión humana realizada: referencia, condiciones y suficiencia de evidencias (confirmación del desarrollador).
- Revisor humano: Desarrollador del proyecto · Fecha: 2026-11-28 (Argentina, UTC−03:00).
- Observaciones: Sin observaciones adicionales. No se solicitaron correcciones.

## MX02

**Pregunta:** Si se rompe mi equipo durante un viaje, ¿cómo consigo uno temporal y qué comprobantes exige el reintegro asociado?

**Categoría:** `cross_document` · **Comportamiento esperado:** `answer`.

**Respuesta esperada — referencia congelada:**

Coordinar el reemplazo temporal con IT; de corresponder reintegro con Finance, con facturas A o B a nombre de Nubbix S.A.

**Evidencia original:**

### MX02-e1

Documento: [it_manual.md](../data/corpus/it_manual.md) · líneas 27–27.
Offsets: `[2049, 2262)` · SHA-256 del documento: `65f92df2e93fdb1777c4c1f8fa74b90e5af777e558cb861d5248ad2204bf2777`.

> Si el incidente ocurre durante un viaje de trabajo, el colaborador puede solicitar un equipo de reemplazo temporal coordinando con IT y, de corresponder, gestionar el reintegro de los gastos asociados con Finance.

### MX02-e2

Documento: [finance_processes.md](../data/corpus/finance_processes.md) · líneas 5–5.
Offsets: `[209, 282)` · SHA-256 del documento: `b8d558ced1f16eb5138f3609488edfb27ac83fa01e70a2764b47ba116f90ae99`.

> - Todos los comprobantes deben ser facturas A o B a nombre de Nubbix S.A.

- [x] Revisión humana realizada: referencia, condiciones y suficiencia de evidencias (confirmación del desarrollador).
- Revisor humano: Desarrollador del proyecto · Fecha: 2026-11-28 (Argentina, UTC−03:00).
- Observaciones: Sin observaciones adicionales. No se solicitaron correcciones.

## MX03

**Pregunta:** ¿Qué estipendio mensual de home office tengo y afecta trabajar remoto al bono por desempeño?

**Categoría:** `cross_document` · **Comportamiento esperado:** `answer`.

**Respuesta esperada — referencia congelada:**

$45,000 ARS mensuales automáticamente en el sueldo; el bono no depende de la modalidad si se cumplen los objetivos acordados con el Manager.

**Evidencia original:**

### MX03-e1

Documento: [hr_policies.md](../data/corpus/hr_policies.md) · líneas 13–13.
Offsets: `[755, 902)` · SHA-256 del documento: `1233f34807badbc12fe2666fc3dbb44331fdb56e662fd8bfec9619a1315c78ee`.

> El estipendio mensual para conectividad e insumos de Home Office es de $45,000 ARS y se liquida automáticamente en el recibo de sueldo de cada mes.

### MX03-e2

Documento: [finance_processes.md](../data/corpus/finance_processes.md) · líneas 26–26.
Offsets: `[1983, 2127)` · SHA-256 del documento: `b8d558ced1f16eb5138f3609488edfb27ac83fa01e70a2764b47ba116f90ae99`.

> El bono no está condicionado a la modalidad de trabajo, presencial u home office, siempre que se cumplan los objetivos acordados con el Manager.

- [x] Revisión humana realizada: referencia, condiciones y suficiencia de evidencias (confirmación del desarrollador).
- Revisor humano: Desarrollador del proyecto · Fecha: 2026-11-28 (Argentina, UTC−03:00).
- Observaciones: Sin observaciones adicionales. No se solicitaron correcciones.

## OO01

**Pregunta:** ¿Cuántas semanas de licencia recibe la persona gestante?

**Categoría:** `out_of_corpus` · **Comportamiento esperado:** `abstain`.

**Respuesta esperada:** abstención; `reference_answer=null`. No hay evidencia etiquetada.
Confirmar la ausencia de respuesta en los tres documentos completos; no inventar políticas.

- [x] Revisión humana realizada: referencia, condiciones y suficiencia de evidencias (confirmación del desarrollador).
- Revisor humano: Desarrollador del proyecto · Fecha: 2026-11-28 (Argentina, UTC−03:00).
- Observaciones: Sin observaciones adicionales. No se solicitaron correcciones.

## OO02

**Pregunta:** ¿Cuál es el nombre de la persona que ocupa el cargo de CISO?

**Categoría:** `out_of_corpus` · **Comportamiento esperado:** `abstain`.

**Respuesta esperada:** abstención; `reference_answer=null`. No hay evidencia etiquetada.
Confirmar la ausencia de respuesta en los tres documentos completos; no inventar políticas.

- [x] Revisión humana realizada: referencia, condiciones y suficiencia de evidencias (confirmación del desarrollador).
- Revisor humano: Desarrollador del proyecto · Fecha: 2026-11-28 (Argentina, UTC−03:00).
- Observaciones: Sin observaciones adicionales. No se solicitaron correcciones.

## OO03

**Pregunta:** ¿Qué tasa de interés cobra Nubbix por préstamos personales a empleados?

**Categoría:** `out_of_corpus` · **Comportamiento esperado:** `abstain`.

**Respuesta esperada:** abstención; `reference_answer=null`. No hay evidencia etiquetada.
Confirmar la ausencia de respuesta en los tres documentos completos; no inventar políticas.

- [x] Revisión humana realizada: referencia, condiciones y suficiencia de evidencias (confirmación del desarrollador).
- Revisor humano: Desarrollador del proyecto · Fecha: 2026-11-28 (Argentina, UTC−03:00).
- Observaciones: Sin observaciones adicionales. No se solicitaron correcciones.
