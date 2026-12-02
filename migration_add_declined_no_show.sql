-- Run this once against your existing dental clinic database to add the
-- 'declined' and 'no_show' values to the appointments.status ENUM.
--
--   mysql -u <user> -p <database_name> < migration_add_declined_no_show.sql
--
-- Safe to run multiple times.

ALTER TABLE appointments
    MODIFY COLUMN status
    ENUM('pending', 'confirmed', 'cancelled', 'treated', 'declined', 'no_show')
    NOT NULL DEFAULT 'pending';
