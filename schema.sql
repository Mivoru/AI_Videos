CREATE TABLE IF NOT EXISTS videos (
    id TEXT PRIMARY KEY,
    topic TEXT NOT NULL,
    status TEXT NOT NULL,
    local_path TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS api_quotas (
    provider_name TEXT PRIMARY KEY,
    daily_limit INTEGER NOT NULL,
    used_today INTEGER DEFAULT 0,
    reset_timestamp DATETIME NOT NULL,
    priority INTEGER DEFAULT 0
);

-- Add priority column if it doesn't exist (for existing databases)
ALTER TABLE api_quotas ADD COLUMN priority INTEGER DEFAULT 0;
