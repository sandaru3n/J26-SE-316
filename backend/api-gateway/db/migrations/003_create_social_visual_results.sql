-- Saved C3 social visual analysis results. Images are not stored; the JSON keeps the evidence and scores.
CREATE TABLE IF NOT EXISTS social_visual_results (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    result_id        VARCHAR(64) NOT NULL UNIQUE,
    user_id          UUID NOT NULL REFERENCES users (id) ON DELETE RESTRICT,
    platform         VARCHAR(40) NOT NULL,
    post_text        TEXT NOT NULL DEFAULT '',
    embedded_url     TEXT,
    source_url       TEXT,
    risk_level       VARCHAR(20),
    risk_score       INTEGER,
    detected_threat  VARCHAR(160),
    detected_brand   VARCHAR(160),
    conclusion       TEXT,
    result           JSONB NOT NULL,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS social_visual_results_user_created_idx
    ON social_visual_results (user_id, created_at DESC);

CREATE INDEX IF NOT EXISTS social_visual_results_created_idx
    ON social_visual_results (created_at DESC);
