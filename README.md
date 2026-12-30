# Radar de bolsa
Página personal con el resumen de la última sesión, un radar de empresas nicho y recomendaciones de estudio.

- `data/datos.json`: precios y titulares. Lo escribe GitHub cada mañana.
- `data/radar.json`: las empresas nicho que mejor pasan los filtros. Lo renueva `scripts/buscar.py` cada tres días.
- `data/analisis.json`: las fichas y el resumen escrito. Se cambian a mano, con fecha.

Al revisar las fichas, actualiza `fecha` y `base` (último cierre usado) para volver a contar el resultado desde ahí.
No es asesoramiento financiero.
