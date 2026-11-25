# Ecosistema Forense de Costos BIM 5D

Plataforma de presupuestación BIM 5D con **auditoría autónoma** e **ingeniería de valor**, diseñada para el **Reto 3**. Conecta modelos de Revit y planos CAD 2D en tiempo real con un motor determinista de presupuestos y un sistema multi-agente de IA.

## Propuesta de Valor

Resuelve los tres problemas críticos que el software comercial de metrados no cubre adecuadamente:

1. **Costear lo no modelado en 3D:** inferencia automática de *partidas fantasma* (encofrado, acero por cuantía, tarrajeo, curado, mermas, eliminación de excedentes).
2. **Detectar inconsistencias 2D vs. 3D:** cruce automático entre planos CAD (`DXF/DWG`) y la proyección del modelo Revit.
3. **Trazabilidad forense e Ingeniería de Valor:** *Git de Presupuestos* con cálculo 100% determinista (cero alucinaciones matemáticas) y optimización multi-objetivo bidireccional.

## Arquitectura General

```mermaid
flowchart LR
    Revit["Revit (Plugin C# .NET)"] <-->|API / WebSocket| Backend["Backend FastAPI + Motor Determinista"]
    CAD["Planos CAD (DXF/DWG)"] -->|Parser 2D| Backend
    Backend <--> IA["Sistema Multi-Agente IA (RAG / Clasificación / Diff)"]
    Backend <--> APUs[("Base de APUs + Reglamento de Metrados")]
    Backend <--> Opt["Motor de Optimización (What-If)"]
    Backend <-->|Tiempo Real| Web["Web App (Dashboard, Alertas, Diff, Escenarios)"]
```

## Índice de Documentación

| Documento | Contenido |
| :--- | :--- |
| [arquitectura-modulos.md](./arquitectura-modulos.md) | Especificación resumida de los 4 módulos del sistema. |
| [equipo-y-roles.md](./equipo-y-roles.md) | Responsabilidades por perfil (Software, Civil, Arquitectura, Industrial) y defensa ante el jurado. |
| [guion-demo.md](./guion-demo.md) | Coreografía de la sustentación en vivo (4 minutos) y requisitos del modelo de prueba. |
