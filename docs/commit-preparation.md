# Preparación del commit final

No se realizó staging, commit ni push. Ejecutar manualmente tras revisar el diff.
El [listado exacto](final-commit-files.txt) incluye todos los cambios pendientes desde
la base `02ad22e`, los tres originales autorizados y la documentación final.
La [revisión humana](golden-review.md) fue confirmada por el desarrollador para las
30 preguntas y los tres negativos, el 2026-11-28 (Argentina), sin correcciones.
Los snapshots históricos se conservan como evidencia de su fecha original.

Ver [informe final](final-delivery.md) y [controles](documentation-validation.json).
El listado excluye `.env`, entornos, índices, checkpoints y reportes locales completos.
Cambiar archivos después del control requiere revisar nuevamente el listado y el diff.

## Staging selectivo y validación — ejecutar manualmente

```powershell
$ErrorActionPreference = 'Stop'
Set-Location 'C:\Users\Matias\henry\nubbix-assist'
git status --short
git diff --check
if ($LASTEXITCODE -ne 0) { throw 'Corregir whitespace antes del staging' }
$alreadyStaged = @(git diff --cached --name-only)
if ($LASTEXITCODE -ne 0 -or $alreadyStaged.Count -ne 0) { throw 'Revisar staging existente antes de continuar' }
$expected = @(Get-Content docs/final-commit-files.txt | Sort-Object -Unique)
git add --pathspec-from-file=docs/final-commit-files.txt
if ($LASTEXITCODE -ne 0) { throw 'Falló el staging selectivo' }
$actual = @(git diff --cached --name-only | Sort-Object -Unique)
if ($LASTEXITCODE -ne 0) { throw 'No se pudo leer el staging' }
if (Compare-Object -ReferenceObject $expected -DifferenceObject $actual) { throw 'Staging distinto del listado revisado' }
if ($actual | Where-Object { $_ -match '(^|/)(\.env($|\.(?!example$))|\.venv|venv|env|checkpoint\.json)(/|$)|^(data/indexes|data/evaluation-reports|indexes|storage|chroma)/|\.(sqlite3?|db|faiss)$' }) { throw 'Artefacto local o secreto en staging' }
git diff --cached --check
if ($LASTEXITCODE -ne 0) { throw 'Falló git diff --cached --check' }
git diff --cached --stat
git diff --cached
git status --short
```

Revisar el diff completo: deben estar los tres documentos del corpus y las
correcciones anteriores del evaluador, scripts y tests. No usar `git add -A`.
`git diff --cached` permite revisar lo que realmente publicará Git; detenerse ante
archivos adicionales, credenciales o cambios posteriores no revisados.

## Commit y push — solo después de revisar el staging

```powershell
Set-Location 'C:\Users\Matias\henry\nubbix-assist'
$branch = git branch --show-current
if ($LASTEXITCODE -ne 0 -or $branch -ne 'main') { throw 'Se esperaba la rama main' }
$origin = git remote get-url origin
if ($LASTEXITCODE -ne 0 -or $origin -ne 'https://github.com/Cold30/nubbix-assist.git') { throw 'Revisar remoto origin' }
git commit -m 'feat: finalize RAG evaluation and project delivery'
if ($LASTEXITCODE -ne 0) { throw 'Falló el commit; no ejecutar push' }
git show --stat --oneline HEAD
git status --short
git push origin main
if ($LASTEXITCODE -ne 0) { throw 'Falló el push; revisar sin usar --force' }
git status --short --branch
```

No se ejecutaron estos comandos de escritura. No forzar un push rechazado ni
modificar resultados para obtener un estado experimental `complete=true`.
