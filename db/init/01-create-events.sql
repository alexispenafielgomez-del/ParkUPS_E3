
CREATE TABLE IF NOT EXISTS eventos (
    id BIGSERIAL PRIMARY KEY,
    id_evento VARCHAR(100) NOT NULL UNIQUE,
    garita_id VARCHAR(100) NOT NULL,
    placa VARCHAR(20) NOT NULL,
    tipo_vehiculo VARCHAR(50) NOT NULL,
    zona_id VARCHAR(10) NOT NULL,
    tipo_evento VARCHAR(20) NOT NULL,
    timestamp_evento TEXT NOT NULL,
    resultado VARCHAR(20) NOT NULL,
    motivo TEXT,
    registrado_en TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_eventos_registrado
ON eventos (registrado_en DESC);

CREATE INDEX IF NOT EXISTS idx_eventos_zona
ON eventos (zona_id);
