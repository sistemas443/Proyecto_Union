-- ============================================================================
-- Reporte Diario — Clientes y ventas de aves (columna "Otros")
--
-- Guarda el detalle de la venta de aves anotado en cada celda de la columna
-- "Otros": cliente, número de aves vendidas y número de remisión.
--
-- Es aditiva y reversible:
--   DROP TABLE reporte_diario_ventas_aves;
--   DROP TABLE cliente_venta_aves;
-- ============================================================================

CREATE TABLE IF NOT EXISTS cliente_venta_aves (
    id             serial PRIMARY KEY,
    nombre         varchar(150) NOT NULL,
    activo         boolean      NOT NULL DEFAULT true,
    creado_en      timestamptz  NOT NULL DEFAULT now(),
    actualizado_en timestamptz  NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_cliente_venta_aves_nombre
    ON cliente_venta_aves (lower(nombre));

COMMENT ON TABLE  cliente_venta_aves IS 'Catalogo de clientes para la venta de aves registrada en Otros';
COMMENT ON COLUMN cliente_venta_aves.activo IS 'Si es false no se ofrece para ventas nuevas pero se conserva en el historico';

CREATE TABLE IF NOT EXISTS reporte_diario_ventas_aves (
    id             serial PRIMARY KEY,
    id_lote        integer      NOT NULL,
    lote           varchar(50)  NOT NULL,
    fecha          date         NOT NULL,
    id_cliente     integer      NOT NULL REFERENCES cliente_venta_aves (id) ON DELETE RESTRICT,
    aves           integer      NOT NULL CHECK (aves > 0),
    remision       varchar(60),
    registrado_por varchar(120),
    creado_en      timestamptz  NOT NULL DEFAULT now(),
    actualizado_en timestamptz  NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_rd_ventas_aves_lote_fecha
    ON reporte_diario_ventas_aves (id_lote, fecha);
CREATE INDEX IF NOT EXISTS idx_rd_ventas_aves_fecha
    ON reporte_diario_ventas_aves (fecha);
CREATE INDEX IF NOT EXISTS idx_rd_ventas_aves_cliente
    ON reporte_diario_ventas_aves (id_cliente);

COMMENT ON TABLE  reporte_diario_ventas_aves IS 'Detalle de venta de aves registrado en la columna Otros del Reporte Diario';
COMMENT ON COLUMN reporte_diario_ventas_aves.aves IS 'Numero de aves vendidas en esta linea';
COMMENT ON COLUMN reporte_diario_ventas_aves.remision IS 'Numero de remision de la venta';
