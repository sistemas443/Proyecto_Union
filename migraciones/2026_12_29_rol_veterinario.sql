-- ============================================================================
-- Rol Veterinario: acceso de solo lectura a los modulos de Produccion
--
-- El nombre se reconoce sin distinguir mayusculas/minusculas. Si el rol ya
-- existe (creado desde Usuarios), esta migracion no hace cambios.
-- Reversible:
--   DELETE FROM roles WHERE lower(trim(nombre)) = 'veterinario';
--   (solo si ningun usuario lo esta usando)
-- ============================================================================

INSERT INTO roles (nombre, descripcion)
SELECT 'Veterinario', 'Acceso de solo lectura a los módulos de Producción'
WHERE NOT EXISTS (
    SELECT 1 FROM roles WHERE lower(trim(nombre)) = 'veterinario'
);
