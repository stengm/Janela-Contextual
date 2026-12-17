-- Ciclo 1: Esquema mínimo de 6 tabelas de domínio + tabela auxiliar FTS5
-- Projeto Janela Contextual

PRAGMA foreign_keys = ON;

-- 1. Fontes versionadas (Camada 0 do Arquivo Frio)
CREATE TABLE IF NOT EXISTS sources_versions (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    document_id TEXT NOT NULL,
    source_role TEXT NOT NULL CHECK (source_role IN ('canonico', 'rascunho', 'alternativo')),
    is_archived INTEGER NOT NULL DEFAULT 0 CHECK (is_archived IN (0, 1)),
    project_rev INTEGER NOT NULL,
    doc_rev INTEGER NOT NULL,
    unit_id TEXT NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    content TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    permissions_json TEXT NOT NULL DEFAULT '{}',
    entities_hint_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_sources_project_rev_role
    ON sources_versions (project_id, project_rev, source_role, is_archived);

CREATE INDEX IF NOT EXISTS idx_sources_doc_unit_rev
    ON sources_versions (project_id, document_id, unit_id, project_rev);

-- 2. Registros versionados com 6 propriedades epistêmicas ortogonais
CREATE TABLE IF NOT EXISTS records (
    id TEXT NOT NULL,
    record_rev INTEGER NOT NULL,
    project_id TEXT NOT NULL,
    valid_from_rev INTEGER NOT NULL,
    valid_to_rev INTEGER,
    tipo TEXT NOT NULL CHECK (
        tipo IN (
            'entidade',
            'observacao',
            'evento',
            'regra',
            'proposta',
            'exemplar',
            'ancora_conversacional',
            'oportunidade_retomada'
        )
    ),
    content_json TEXT NOT NULL,
    perspectiva TEXT NOT NULL DEFAULT 'narrador',
    escopo_temporal_json TEXT NOT NULL DEFAULT '{}',
    temperatura TEXT NOT NULL CHECK (temperatura IN ('quente', 'fria')),
    certeza TEXT NOT NULL CHECK (certeza IN ('confirmada', 'provavel', 'incerta', 'contestada')),
    natureza TEXT NOT NULL CHECK (natureza IN ('real', 'hipotetica', 'ficcional', 'experimental')),
    ativacao_json TEXT NOT NULL DEFAULT '["explicita"]',
    validade TEXT NOT NULL CHECK (validade IN ('vigente', 'pendente_revisao', 'obsoleta')),
    autoridade TEXT NOT NULL CHECK (autoridade IN ('usuario', 'documento', 'sistema', 'inferencia')),
    PRIMARY KEY (id, record_rev)
);

CREATE INDEX IF NOT EXISTS idx_records_project_valid
    ON records (project_id, id, valid_from_rev, valid_to_rev);

CREATE INDEX IF NOT EXISTS idx_records_project_tipo
    ON records (project_id, tipo, validade);

-- 3. Âncoras 1:N a partir de records, com status de localização e sustentação independentes
CREATE TABLE IF NOT EXISTS anchors (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    record_id TEXT NOT NULL,
    record_rev INTEGER NOT NULL,
    source_version_id TEXT NOT NULL REFERENCES sources_versions(id),
    project_rev INTEGER NOT NULL,
    valid_from_rev INTEGER NOT NULL,
    valid_to_rev INTEGER,
    quote_exact TEXT NOT NULL,
    prefix_context TEXT NOT NULL DEFAULT '',
    suffix_context TEXT NOT NULL DEFAULT '',
    anchor_status TEXT NOT NULL CHECK (
        anchor_status IN ('resolvida_unica', 'candidata_ambigua', 'nao_encontrada')
    ),
    entailment_status TEXT NOT NULL CHECK (
        entailment_status IN ('sustenta', 'contexto_alterado', 'contradiz', 'nao_verificada')
    ),
    parent_anchor_id TEXT REFERENCES anchors(id),
    FOREIGN KEY (record_id, record_rev) REFERENCES records(id, record_rev)
);

CREATE INDEX IF NOT EXISTS idx_anchors_record_valid
    ON anchors (project_id, record_id, valid_from_rev, valid_to_rev);

CREATE INDEX IF NOT EXISTS idx_anchors_source
    ON anchors (source_version_id);

-- 4. Relações versionadas com IDs tipados globais e suporte a índice reverso
CREATE TABLE IF NOT EXISTS relations (
    id TEXT NOT NULL,
    rel_rev INTEGER NOT NULL DEFAULT 1,
    project_id TEXT NOT NULL,
    origem TEXT NOT NULL,
    destino TEXT NOT NULL,
    tipo TEXT NOT NULL,
    papel TEXT NOT NULL DEFAULT '',
    estado TEXT NOT NULL,
    evidencias_favoraveis_json TEXT NOT NULL DEFAULT '[]',
    evidencias_contrarias_json TEXT NOT NULL DEFAULT '[]',
    coverage_json TEXT NOT NULL DEFAULT '{}',
    source_rev_evaluated INTEGER,
    eval_rev INTEGER NOT NULL DEFAULT 1,
    release_condition_json TEXT NOT NULL DEFAULT '{}',
    valid_from_rev INTEGER NOT NULL,
    valid_to_rev INTEGER,
    supersedes_rel_rev INTEGER,
    PRIMARY KEY (id, rel_rev)
);

CREATE INDEX IF NOT EXISTS idx_relations_reverse
    ON relations (project_id, destino, tipo, estado, valid_from_rev, valid_to_rev);

CREATE INDEX IF NOT EXISTS idx_relations_forward
    ON relations (project_id, origem, tipo, valid_from_rev, valid_to_rev);

-- 5. Decisões humanas estritamente append-only
CREATE TABLE IF NOT EXISTS decisions (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    target_id TEXT NOT NULL,
    target_rev INTEGER NOT NULL DEFAULT 1,
    actor TEXT NOT NULL,
    created_at TEXT NOT NULL,
    project_rev INTEGER NOT NULL,
    action TEXT NOT NULL CHECK (
        action IN (
            'confirmar',
            'explorar_em_revisao_futura',
            'preservar_redacao',
            'rejeitar',
            'adiar',
            'silenciar',
            'encerrar_ideia',
            'resolver_localizacao',
            'resolver_identidade',
            'desfazer'
        )
    ),
    scope TEXT NOT NULL,
    rationale TEXT NOT NULL,
    examined_versions_json TEXT NOT NULL DEFAULT '{}',
    previous_decision_id TEXT REFERENCES decisions(id)
);

CREATE INDEX IF NOT EXISTS idx_decisions_target
    ON decisions (project_id, target_id, project_rev);

-- 6. Registro de auditoria das varreduras e transições
CREATE TABLE IF NOT EXISTS audit_runs (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    project_rev INTEGER NOT NULL,
    authorization TEXT NOT NULL,
    method TEXT NOT NULL,
    budget_json TEXT NOT NULL DEFAULT '{}',
    usage_json TEXT NOT NULL DEFAULT '{}',
    coverage_json TEXT NOT NULL DEFAULT '{}',
    findings_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL
);

-- Tabela auxiliar de busca textual (não faz parte das 6 tabelas de domínio)
CREATE VIRTUAL TABLE IF NOT EXISTS sources_fts USING fts5(
    source_version_id UNINDEXED,
    project_id UNINDEXED,
    project_rev UNINDEXED,
    source_role UNINDEXED,
    unit_id,
    title,
    content
);
