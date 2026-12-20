USE `campus_trading_platform`;

SET @has_type = (
    SELECT COUNT(*) FROM information_schema.columns
    WHERE table_schema = DATABASE() AND table_name = 'lost_found_items'
      AND column_name = 'image_content_type'
);
SET @has_data = (
    SELECT COUNT(*) FROM information_schema.columns
    WHERE table_schema = DATABASE() AND table_name = 'lost_found_items'
      AND column_name = 'image_data'
);
SET @sql = IF(@has_type = 0,
    'ALTER TABLE `lost_found_items` ADD COLUMN `image_content_type` VARCHAR(32) NULL',
    'SELECT ''image_content_type exists'' AS result');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;
SET @sql = IF(@has_data = 0,
    'ALTER TABLE `lost_found_items` ADD COLUMN `image_data` MEDIUMBLOB NULL',
    'SELECT ''image_data exists'' AS result');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;
SET @has_check = (
    SELECT COUNT(*) FROM information_schema.table_constraints
    WHERE table_schema = DATABASE() AND table_name = 'lost_found_items'
      AND constraint_name = 'chk_lost_found_image' AND constraint_type = 'CHECK'
);
SET @sql = IF(@has_check = 0,
    'ALTER TABLE `lost_found_items` ADD CONSTRAINT `chk_lost_found_image` CHECK (
      (`image_data` IS NULL AND `image_content_type` IS NULL)
      OR (`image_data` IS NOT NULL AND `image_content_type` IS NOT NULL
          AND `image_content_type` IN (''image/jpeg'', ''image/png'', ''image/webp'')))',
    'SELECT ''chk_lost_found_image exists'' AS result');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

SHOW CREATE TABLE `lost_found_items`;
