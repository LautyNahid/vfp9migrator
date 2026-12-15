# `vfp-migrator` (`vfpmig`)

Herramienta CLI y metodología reproducible para analizar proyectos legados en **Visual FoxPro 9**, migrar sus datos hacia **PostgreSQL 16** con reconciliación verificable y asistir la traducción de un *vertical slice* a **Next.js + TypeScript**.

## Estructura del repositorio

| Ruta | Propósito |
|---|---|
| `specs/` | Fuente de verdad del proyecto (constitución, especificaciones, plan técnico, roadmap y JSON Schemas). |
| `tooling/` | Motor en Python 3.12 (`vfpmig`): `analyzer`, `migrator`, `harness`, `validator` y `common`. |
| `web/` | Aplicación destino en Next.js + TypeScript (desacoplada de `tooling/`, conectada vía PostgreSQL). |
| `prompts/` | Plantillas de prompts versionadas por etapa para el harness de IA. |
| `fixtures/` | Tablas DBF sintéticas y extractos pequeños para pruebas reproducibles offline. |
| `golden/` | Casos de referencia (*golden files*) para validación funcional. |
| `docs/` | Bitácoras de sprint, métricas y runbook operativo. |
| `docker-compose.yml` | Infraestructura local con PostgreSQL 16 y Adminer. |
| `verify.ps1` | Script de verificación local (lint, typecheck y tests). |

## Inicio rápido (Windows PowerShell)

1. Levantar la infraestructura local de base de datos:

```powershell
docker compose up -d
```

2. Crear el entorno virtual de Python 3.12 e instalar el paquete en modo editable con dependencias de desarrollo:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e "tooling[dev]"
```

3. Verificar la CLI `vfpmig`:

```powershell
vfpmig --version
vfpmig --help
```

4. Instalar dependencias de `web/` (cuando corresponda verificar TypeScript y ESLint):

```powershell
Push-Location web
npm install
Pop-Location
```

5. Ejecutar la verificación local completa:

```powershell
powershell -ExecutionPolicy Bypass -File verify.ps1
```

## Documentación y especificaciones

- Constitución y principios del proyecto: [`specs/00-constitucion.md`](specs/00-constitucion.md)
- Plan técnico y contratos: [`specs/05-plan-tecnico.md`](specs/05-plan-tecnico.md)
- Registro de evidencia y bitácoras: [`docs/README.md`](docs/README.md)
