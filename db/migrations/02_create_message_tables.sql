USE `campus_trading_platform`;

SET NAMES utf8mb4;
SET time_zone = '+00:00';

CREATE TABLE IF NOT EXISTS `conversations` (
    `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    `product_id` BIGINT UNSIGNED NOT NULL,
    `buyer_id` BIGINT UNSIGNED NOT NULL,
    `seller_id` BIGINT UNSIGNED NOT NULL,

    `created_at` DATETIME(3) NOT NULL
        DEFAULT CURRENT_TIMESTAMP(3),

    `updated_at` DATETIME(3) NOT NULL
        DEFAULT CURRENT_TIMESTAMP(3)
        ON UPDATE CURRENT_TIMESTAMP(3),

    PRIMARY KEY (`id`),

    UNIQUE KEY `uk_conversations_product_buyer`
        (`product_id`, `buyer_id`),

    KEY `idx_conversations_buyer`
        (`buyer_id`, `updated_at`, `id`),

    KEY `idx_conversations_seller`
        (`seller_id`, `updated_at`, `id`),

    CONSTRAINT `fk_conversations_product`
        FOREIGN KEY (`product_id`)
        REFERENCES `products` (`id`)
        ON DELETE RESTRICT ON UPDATE RESTRICT,

    CONSTRAINT `fk_conversations_buyer`
        FOREIGN KEY (`buyer_id`)
        REFERENCES `users` (`id`)
        ON DELETE RESTRICT ON UPDATE RESTRICT,

    CONSTRAINT `fk_conversations_seller`
        FOREIGN KEY (`seller_id`)
        REFERENCES `users` (`id`)
        ON DELETE RESTRICT ON UPDATE RESTRICT,

    CONSTRAINT `chk_conversations_participants`
        CHECK (`buyer_id` <> `seller_id`)

) ENGINE=InnoDB
  DEFAULT CHARSET=utf8mb4
  COLLATE=utf8mb4_0900_ai_ci
  COMMENT='二手商品私信会话表';


CREATE TABLE IF NOT EXISTS `messages` (
    `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    `conversation_id` BIGINT UNSIGNED NOT NULL,
    `sender_id` BIGINT UNSIGNED NOT NULL,
    `content` VARCHAR(2000) NOT NULL,

    `read_at` DATETIME(3) NULL DEFAULT NULL,

    `created_at` DATETIME(3) NOT NULL
        DEFAULT CURRENT_TIMESTAMP(3),

    PRIMARY KEY (`id`),

    KEY `idx_messages_conversation`
        (`conversation_id`, `id`),

    KEY `idx_messages_unread`
        (`conversation_id`, `read_at`, `sender_id`),

    KEY `idx_messages_sender`
        (`sender_id`),

    CONSTRAINT `fk_messages_conversation`
        FOREIGN KEY (`conversation_id`)
        REFERENCES `conversations` (`id`)
        ON DELETE RESTRICT ON UPDATE RESTRICT,

    CONSTRAINT `fk_messages_sender`
        FOREIGN KEY (`sender_id`)
        REFERENCES `users` (`id`)
        ON DELETE RESTRICT ON UPDATE RESTRICT,

    CONSTRAINT `chk_messages_content`
        CHECK (CHAR_LENGTH(TRIM(`content`)) > 0)

) ENGINE=InnoDB
  DEFAULT CHARSET=utf8mb4
  COLLATE=utf8mb4_0900_ai_ci
  COMMENT='站内私信消息表';