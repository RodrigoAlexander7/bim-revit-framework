"""Capa de aplicación: casos de uso y puertos.

``service.KipuService`` orquesta el dominio (fachada de casos de uso). ``ports`` define las
interfaces que la infraestructura implementa (repositorio de proyectos, lector de
presupuestos, generador de texto). ``narrative`` aplica la política de IA verificada.
Solo depende del dominio.
"""
