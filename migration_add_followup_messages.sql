-- Migration: add post-treatment AI follow-up messages.
-- Safe to run multiple times.

USE dental_clinic_db;

CREATE TABLE IF NOT EXISTS follow_up_messages (
    id INT AUTO_INCREMENT PRIMARY KEY,
    appointment_id INT NOT NULL,
    message TEXT NOT NULL,
    status ENUM('draft','sent') DEFAULT 'draft',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    sent_at TIMESTAMP NULL,
    UNIQUE KEY uniq_appointment (appointment_id),
    FOREIGN KEY (appointment_id) REFERENCES appointments(id) ON DELETE CASCADE
);
