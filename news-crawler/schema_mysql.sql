-- MySQL schema for the cyberattack news crawler
CREATE TABLE IF NOT EXISTS cyberattack_articles (
    id            INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    source        VARCHAR(100)  NOT NULL,              -- news outlet, e.g. BBC News
    title         VARCHAR(500)  NOT NULL,
    url           VARCHAR(1000) NOT NULL,
    url_hash      CHAR(64)      NOT NULL UNIQUE,       -- SHA-256 of url (dedupe)
    title_key     VARCHAR(500)  NOT NULL,              -- normalised title (cross-feed dedupe)
    organisation  VARCHAR(255)  NULL,                  -- company / organisation attacked
    published_at  DATETIME      NULL,
    collected_at  DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_title_key (title_key(255)),
    KEY idx_org (organisation),
    KEY idx_published (published_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
