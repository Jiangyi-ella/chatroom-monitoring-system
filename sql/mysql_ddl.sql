-- MySQL 8.0 DDL for monitor system

CREATE TABLE IF NOT EXISTS tasks (
    id BIGINT PRIMARY KEY AUTO_INCREMENT,
    task_type ENUM('TEXT', 'AUDIO', 'IMAGE', 'REPORT') NOT NULL,
    status ENUM('PENDING', 'RUNNING', 'DONE', 'FAILED') NOT NULL DEFAULT 'PENDING',
    error_message VARCHAR(500) NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_tasks_type_created (task_type, created_at),
    INDEX idx_tasks_status_created (status, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS audit_results (
    id BIGINT PRIMARY KEY AUTO_INCREMENT,
    task_id BIGINT NOT NULL,
    source_type ENUM('text', 'audio') NOT NULL,
    input_text TEXT NOT NULL,
    normalized_text TEXT NULL,
    category VARCHAR(50) NULL,
    is_rumor TINYINT(1) NULL,
    confidence DECIMAL(5,4) NULL,
    raw_model_output JSON NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_audit_task FOREIGN KEY (task_id) REFERENCES tasks(id) ON DELETE CASCADE,
    INDEX idx_audit_task_created (task_id, created_at),
    INDEX idx_audit_category (category)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS media_security (
    id BIGINT PRIMARY KEY AUTO_INCREMENT,
    task_id BIGINT NOT NULL,
    media_type ENUM('audio', 'image') NOT NULL,
    deepfake_score DECIMAL(5,4) NULL,
    nsfw_score DECIMAL(5,4) NULL,
    yolo_objects JSON NULL,
    alert_level ENUM('LOW', 'MEDIUM', 'HIGH') NULL,
    raw_model_output JSON NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_media_task FOREIGN KEY (task_id) REFERENCES tasks(id) ON DELETE CASCADE,
    INDEX idx_media_type_created (media_type, created_at),
    INDEX idx_media_alert (alert_level)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS daily_reports (
    id BIGINT PRIMARY KEY AUTO_INCREMENT,
    report_date DATE NOT NULL,
    markdown_content MEDIUMTEXT NOT NULL,
    markdown_path VARCHAR(255) NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uk_report_date (report_date),
    INDEX idx_report_created (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
