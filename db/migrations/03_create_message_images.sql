USE `campus_trading_platform`;

SET NAMES utf8mb4;

CREATE TABLE IF NOT EXISTS `message_images` (
    `message_id` BIGINT UNSIGNED NOT NULL,
    `data` MEDIUMBLOB NOT NULL,
    PRIMARY KEY (`message_id`),
    CONSTRAINT `fk_message_images_message` FOREIGN KEY (`message_id`)
        REFERENCES `messages` (`id`) ON DELETE CASCADE ON UPDATE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
  COMMENT='站内私信图片附件（仅会话参与者可读取）';
