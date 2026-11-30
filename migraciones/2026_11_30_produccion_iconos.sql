-- ============================================================================
-- Iconos personalizados de los encabezados de Produccion
--
-- Solo el rol Superadmin puede modificarlos. Si no hay fila para un modulo,
-- se usa el icono definido en el codigo (Font Awesome).
--
-- La miniatura se genera al subir la imagen y se incrusta en el HTML para que
-- el encabezado no tenga que pedir el icono por separado.
--
-- Reversible:
--   DROP TABLE produccion_iconos;
-- ============================================================================

CREATE TABLE IF NOT EXISTS produccion_iconos (
    clave            varchar(60) PRIMARY KEY,
    icono_data       bytea,
    icono_mime       varchar(60),
    icono_nombre     varchar(160),
    icono_thumb      bytea,
    icono_thumb_mime varchar(60),
    actualizado_en   timestamptz NOT NULL DEFAULT now(),
    actualizado_por  integer
);

COMMENT ON TABLE produccion_iconos IS
    'Iconos personalizados de los encabezados del modulo de Produccion';
COMMENT ON COLUMN produccion_iconos.clave IS
    'Clave del encabezado, por ejemplo lotes o grafico_general';
