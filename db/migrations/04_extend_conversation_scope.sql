USE `campus_trading_platform`;

-- Run after 02/03. Existing conversation IDs, messages and images stay unchanged.
-- Skip only if both scope columns exist (fresh init or previously applied migration).
SET @scope_columns = (
    SELECT COUNT(*) FROM information_schema.columns
    WHERE table_schema = DATABASE() AND table_name = 'conversations'
      AND column_name IN ('lost_found_id', 'errand_id')
);
SET @migration_sql = IF(@scope_columns = 2, 'SELECT ''Conversation scope already exists'' AS result',
'ALTER TABLE `conversations`
    DROP FOREIGN KEY `fk_conversations_product`,
    MODIFY COLUMN `product_id` BIGINT UNSIGNED NULL,
    ADD COLUMN `lost_found_id` BIGINT UNSIGNED NULL AFTER `product_id`,
    ADD COLUMN `errand_id` BIGINT UNSIGNED NULL AFTER `lost_found_id`,
    ADD UNIQUE KEY `uk_conversations_lost_found_buyer` (`lost_found_id`, `buyer_id`),
    ADD UNIQUE KEY `uk_conversations_errand` (`errand_id`),
    ADD CONSTRAINT `fk_conversations_product_scope` FOREIGN KEY (`product_id`)
        REFERENCES `products` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
    ADD CONSTRAINT `fk_conversations_lost_found` FOREIGN KEY (`lost_found_id`)
        REFERENCES `lost_found_items` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
    ADD CONSTRAINT `fk_conversations_errand` FOREIGN KEY (`errand_id`)
        REFERENCES `errands` (`id`) ON DELETE RESTRICT ON UPDATE RESTRICT,
    ADD CONSTRAINT `chk_conversations_subject` CHECK (
        ((`product_id` IS NOT NULL) + (`lost_found_id` IS NOT NULL)
        + (`errand_id` IS NOT NULL)) = 1
    )'
);
PREPARE scope_migration FROM @migration_sql;
EXECUTE scope_migration;
DEALLOCATE PREPARE scope_migration;

SHOW CREATE TABLE `conversations`;
