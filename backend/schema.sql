-- Prometheus.AI local schema — squad setup data, keyed by Firebase UID.
-- Run with: mysql -u root prometheus_ai < schema.sql

-- squad_type='own' is capped at one row per account via the generated
-- own_uid column below (NULL for opposition rows, so those are unrestricted —
-- an account can have any number of opposition teams in its library).
CREATE TABLE IF NOT EXISTS squads (
  id            INT AUTO_INCREMENT PRIMARY KEY,
  firebase_uid  VARCHAR(128) NOT NULL,
  squad_type    ENUM('own', 'opposition') NOT NULL DEFAULT 'own',
  team_name     VARCHAR(100) NOT NULL,
  own_uid       VARCHAR(128) GENERATED ALWAYS AS (CASE WHEN squad_type = 'own' THEN firebase_uid END) STORED,
  created_at    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY uniq_own_per_uid (own_uid),
  KEY idx_firebase_uid (firebase_uid)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS players (
  id                INT AUTO_INCREMENT PRIMARY KEY,
  squad_id          INT NOT NULL,
  slot_number       TINYINT NOT NULL,
  name              VARCHAR(100) NOT NULL,
  role              ENUM('Batter', 'Bowler', 'All-Rounder', 'Wicketkeeper-Batter') NOT NULL,
  is_captain        BOOLEAN NOT NULL DEFAULT FALSE,
  is_vice_captain   BOOLEAN NOT NULL DEFAULT FALSE,
  is_wicketkeeper   BOOLEAN NOT NULL DEFAULT FALSE,
  injury_status     ENUM('Fit', 'Injured', 'Doubtful') NOT NULL DEFAULT 'Fit',
  replacement_name  VARCHAR(100) NULL,
  coach_note        TEXT NULL,
  photo_url         VARCHAR(500) NULL,
  matched_player_name VARCHAR(150) NULL,
  is_foreign        BOOLEAN NOT NULL DEFAULT FALSE,
  in_starting_xi    BOOLEAN NOT NULL DEFAULT FALSE,
  xi_order          TINYINT NULL,
  is_impact_player  BOOLEAN NOT NULL DEFAULT FALSE,
  FOREIGN KEY (squad_id) REFERENCES squads(id) ON DELETE CASCADE,
  UNIQUE KEY uniq_slot_per_squad (squad_id, slot_number)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Which opposition-library team is currently shown in the workspace,
-- per account. NULL/absent row means nothing picked yet.
CREATE TABLE IF NOT EXISTS opposition_selection (
  firebase_uid  VARCHAR(128) NOT NULL PRIMARY KEY,
  squad_id      INT NULL,
  FOREIGN KEY (squad_id) REFERENCES squads(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
