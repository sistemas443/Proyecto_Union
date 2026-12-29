# Proyecto Unión

Aplicación Flask + PostgreSQL para la gestión avícola.

## Servidor local

- Activar el entorno virtual (PowerShell): `.\venv\Scripts\activate`
- Activar el entorno virtual (Git Bash): `source venv/Scripts/activate`
- Arrancar: `python app.py`

## Almacenamiento central de archivos

Todos los archivos que suben o generan los usuarios (fotos, firmas, documentos,
expedientes, videos, respaldos de ajustes y cargas masivas) se guardan fuera del
código en una carpeta persistente configurable con la variable de entorno
`AVICOLA_ARCHIVOS_DIR`. Si no se define, se usa una carpeta hermana del proyecto
llamada `avicola_archivos` (por ejemplo `/home/sistemas/avicola_archivos` en el
servidor de producción o `Documents/avicola_archivos` en desarrollo).

```
avicola_archivos/
  uploads/        fotos de equipos, firmas, documentos de TH, digestivo, etc.
  expedientes/    CONTROL DE EXPEDIENTES (CORNARE)/...
  necropsias/     fotos de necropsias
  respaldos/      respaldos de ajustes de costos y cargas masivas
```

- En la base de datos solo se guardan las rutas relativas; el contenido físico
  vive en el almacén central.
- Los archivos de `uploads/` se sirven mediante la ruta autenticada
  `/archivos/...`.
- El despliegue (`git reset --hard`) ya no borra archivos de usuarios porque
  viven fuera del repositorio.
- Respaldar periódicamente `AVICOLA_ARCHIVOS_DIR` y las bases `data_vargas`,
  `master_ga` y `master_sst`.
- Los scripts de migración de datos de una sola vez fueron retirados del
  proyecto; quedan en el historial de Git si se necesitan como referencia.

## Servidor SSH

- Reiniciar servicio: `sudo systemctl restart avicola`
- Ver estado: `systemctl status avicola`
- Túnel a PostgreSQL:
  `ssh -i "$env:USERPROFILE\.ssh\sanmartin" -L 5432:127.0.0.1:5432 sistemas@136.114.241.97 -N`
