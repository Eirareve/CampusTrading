-- ============================================================================
-- 校园交易平台 —— 数据库初始化与约束自动验证脚本
-- 用途：验证 MySQL 版本、UTC 时区、字符集、10 张表数据、CHECK 约束、外键约束、
--       私信与附件级联规则及跑腿并发接单原子 UPDATE；所有写入测试均会回滚，不污染数据。
-- ============================================================================

USE `campus_trading_platform`;
SET NAMES utf8mb4;

-- 1. 基础环境核验（版本 / 时区 / 字符集 / SQL 模式）
SELECT
  VERSION()                  AS mysql_version,
  @@global.time_zone         AS global_tz,
  @@session.time_zone        AS session_tz,
  @@character_set_server     AS server_charset,
  @@collation_server         AS server_collation,
  UTC_TIMESTAMP(3)           AS utc_now_ms;

-- 2. 10 张业务表及当前行数核验
SELECT 'users'              AS table_name, COUNT(*) AS row_count FROM `users`
UNION ALL SELECT 'product_categories', COUNT(*) FROM `product_categories`
UNION ALL SELECT 'products',           COUNT(*) FROM `products`
UNION ALL SELECT 'product_images',     COUNT(*) FROM `product_images`
UNION ALL SELECT 'lost_found_items',   COUNT(*) FROM `lost_found_items`
UNION ALL SELECT 'errands',            COUNT(*) FROM `errands`
UNION ALL SELECT 'admin_audit_logs',   COUNT(*) FROM `admin_audit_logs`
UNION ALL SELECT 'conversations',      COUNT(*) FROM `conversations`
UNION ALL SELECT 'messages',           COUNT(*) FROM `messages`
UNION ALL SELECT 'message_images',     COUNT(*) FROM `message_images`;

-- 3. 约束生效性与并发抢单原子 SQL 自动化测试（执行完毕自动清理）
DROP PROCEDURE IF EXISTS `_verify_campus_db_constraints`;

DELIMITER //
CREATE PROCEDURE `_verify_campus_db_constraints`()
BEGIN
  DECLARE v_err_code INT DEFAULT 0;
  DECLARE v_rows INT DEFAULT 0;
  DECLARE v_tmp_errand_id BIGINT UNSIGNED DEFAULT 0;
  DECLARE v_tmp_prod_id BIGINT UNSIGNED DEFAULT 0;
  DECLARE v_tmp_conv_id BIGINT UNSIGNED DEFAULT 0;
  DECLARE v_tmp_msg_id BIGINT UNSIGNED DEFAULT 0;
  DECLARE v_img_left INT DEFAULT 0;

  -- 捕获常见约束错误码（3819=CHECK约束, 1451=外键RESTRICT, 1062=唯一索引冲突）
  DECLARE CONTINUE HANDLER FOR 3819 SET v_err_code = 3819;
  DECLARE CONTINUE HANDLER FOR 1451 SET v_err_code = 1451;
  DECLARE CONTINUE HANDLER FOR 1062 SET v_err_code = 1062;

  -- 使用 MEMORY 引擎，保证事务 ROLLBACK 回滚业务表写入时不会清空测试报告记录
  DROP TEMPORARY TABLE IF EXISTS `_verify_results`;
  CREATE TEMPORARY TABLE `_verify_results` (
    `test_case` VARCHAR(80) NOT NULL,
    `expected`  VARCHAR(40) NOT NULL,
    `actual`    VARCHAR(40) NOT NULL,
    `status`    VARCHAR(10) NOT NULL
  ) ENGINE=MEMORY;

  -- 用例 1：服务端全局时区必须为 +00:00
  INSERT INTO `_verify_results` VALUES (
    'global_time_zone_is_utc',
    '+00:00',
    @@global.time_zone,
    IF(@@global.time_zone = '+00:00', 'PASS', 'FAIL')
  );

  START TRANSACTION;

  -- 用例 2：users 唯一索引（重复 username 拦截）
  SET v_err_code = 0;
  INSERT INTO `users` (`username`, `password_hash`, `nickname`, `phone`)
  VALUES ('lin_stu', 'dummy_hash', '重复用户', '13900009991');
  INSERT INTO `_verify_results` VALUES (
    'uk_users_username_blocks_duplicate',
    'ERR_1062',
    CONCAT('ERR_', v_err_code),
    IF(v_err_code = 1062, 'PASS', 'FAIL')
  );

  -- 用例 3：users 封禁一致性 CHECK（is_active=0 但 banned_at=NULL 必须拦截）
  SET v_err_code = 0;
  INSERT INTO `users` (`username`, `password_hash`, `nickname`, `phone`, `is_active`, `banned_at`)
  VALUES ('bad_ban_user', 'dummy_hash', '非法封禁', '13900009992', 0, NULL);
  INSERT INTO `_verify_results` VALUES (
    'chk_users_ban_consistency',
    'ERR_3819',
    CONCAT('ERR_', v_err_code),
    IF(v_err_code = 3819, 'PASS', 'FAIL')
  );

  -- 用例 4：products 价格必须 > 0（price_cents=0 必须拦截）
  SET v_err_code = 0;
  INSERT INTO `products` (`seller_id`, `category_id`, `title`, `price_cents`, `description`, `contact_info`)
  VALUES (2, 1, '零元非法商品', 0, '测试', '13800000002');
  INSERT INTO `_verify_results` VALUES (
    'chk_products_price_pos',
    'ERR_3819',
    CONCAT('ERR_', v_err_code),
    IF(v_err_code = 3819, 'PASS', 'FAIL')
  );

  -- 用例 5：product_images 文件大小上限 5MB CHECK
  SET v_err_code = 0;
  INSERT INTO `product_images` (`product_id`, `image_url`, `file_size_bytes`, `mime_type`, `sort_order`)
  VALUES (101, '/static/uploads/products/too_big.jpg', 5242881, 'image/jpeg', 6);
  INSERT INTO `_verify_results` VALUES (
    'chk_product_images_size_max_5mb',
    'ERR_3819',
    CONCAT('ERR_', v_err_code),
    IF(v_err_code = 3819, 'PASS', 'FAIL')
  );

  -- 用例 6：lost_found_items 类型与状态组合 CHECK（lost 不允许 unclaimed）
  SET v_err_code = 0;
  INSERT INTO `lost_found_items` (`publisher_id`, `item_type`, `item_name`, `location`, `contact_info`, `description`, `status`)
  VALUES (2, 'lost', '非法状态测试', '一教', '13800000002', '测试', 'unclaimed');
  INSERT INTO `_verify_results` VALUES (
    'chk_lf_type_status',
    'ERR_3819',
    CONCAT('ERR_', v_err_code),
    IF(v_err_code = 3819, 'PASS', 'FAIL')
  );

  -- 用例 7：errands 禁止自接单 CHECK（accepter_id = publisher_id 必须拦截）
  SET v_err_code = 0;
  INSERT INTO `errands` (`publisher_id`, `accepter_id`, `start_location`, `end_location`, `fee_cents`, `item_desc`, `contact_info`, `status`, `accepted_at`)
  VALUES (2, 2, '北门', '宿舍', 500, '自接单测试', '13800000002', 'in_progress', UTC_TIMESTAMP(3));
  INSERT INTO `_verify_results` VALUES (
    'chk_errands_no_self_accept',
    'ERR_3819',
    CONCAT('ERR_', v_err_code),
    IF(v_err_code = 3819, 'PASS', 'FAIL')
  );

  -- 用例 8：外键 ON DELETE RESTRICT（删除已发布商品的用户必须被拒绝）
  SET v_err_code = 0;
  DELETE FROM `users` WHERE `id` = 2;
  INSERT INTO `_verify_results` VALUES (
    'fk_on_delete_restrict_blocks_physical_delete',
    'ERR_1451',
    CONCAT('ERR_', v_err_code),
    IF(v_err_code = 1451, 'PASS', 'FAIL')
  );

  -- 用例 9 & 10：跑腿并发抢单原子 UPDATE（事务内新建临时待接单任务，首次成功 affected=1，二次抢单冲突 affected=0，测试后统一回滚）
    INSERT INTO `errands` (`publisher_id`, `start_location`, `end_location`, `fee_cents`, `item_desc`, `contact_info`, `status`)
    VALUES (3, '校门口快递驿站', '二栋宿舍楼下', 500, '临时并发抢单校验任务', '13800000003', 'pending');
    SET v_tmp_errand_id = LAST_INSERT_ID();

    UPDATE `errands`
    SET `accepter_id` = 4,
        `status`      = 'in_progress',
        `accepted_at` = UTC_TIMESTAMP(3)
    WHERE `id` = v_tmp_errand_id
      AND `is_deleted` = 0
      AND `moderation_status` = 'normal'
      AND `status` = 'pending'
      AND `accepter_id` IS NULL
      AND `publisher_id` <> 4;
    SET v_rows = ROW_COUNT();
    INSERT INTO `_verify_results` VALUES (
      'errand_atomic_accept_first_wins',
      'affected=1',
      CONCAT('affected=', v_rows),
      IF(v_rows = 1, 'PASS', 'FAIL')
    );

    -- 模拟另一名用户（id=2）并发抢同一单
    UPDATE `errands`
    SET `accepter_id` = 2,
        `status`      = 'in_progress',
        `accepted_at` = UTC_TIMESTAMP(3)
    WHERE `id` = v_tmp_errand_id
      AND `is_deleted` = 0
      AND `moderation_status` = 'normal'
      AND `status` = 'pending'
      AND `accepter_id` IS NULL
      AND `publisher_id` <> 2;
    SET v_rows = ROW_COUNT();
    INSERT INTO `_verify_results` VALUES (
      'errand_atomic_accept_second_conflicts',
      'affected=0',
      CONCAT('affected=', v_rows),
      IF(v_rows = 0, 'PASS', 'FAIL')
    );

  -- 用例 11：lost_found_items 图片字段成对出现 CHECK（仅有 image_data 无 content_type 必须拦截）
  SET v_err_code = 0;
  INSERT INTO `lost_found_items` (`publisher_id`, `item_type`, `item_name`, `location`, `contact_info`, `description`, `status`, `image_data`)
  VALUES (2, 'lost', '缺失MIME测试', '图书馆', '13800000002', '测试', 'searching', 0xFFD8FFE0);
  INSERT INTO `_verify_results` VALUES (
    'chk_lost_found_image_blocks_missing_mime',
    'ERR_3819',
    CONCAT('ERR_', v_err_code),
    IF(v_err_code = 3819, 'PASS', 'FAIL')
  );

  -- 事务内创建临时商品用于隔离验证私信表约束（回滚后自动清理，不影响既有业务数据）
  INSERT INTO `products` (`seller_id`, `category_id`, `title`, `price_cents`, `description`, `contact_info`)
  VALUES (2, 1, '临时私信校验商品', 100, '校验后自动回滚', '13800000002');
  SET v_tmp_prod_id = LAST_INSERT_ID();

  -- 用例 12：conversations 禁止自己联系自己 CHECK（buyer_id = seller_id 必须拦截）
  SET v_err_code = 0;
  INSERT INTO `conversations` (`product_id`, `buyer_id`, `seller_id`)
  VALUES (v_tmp_prod_id, 2, 2);
  INSERT INTO `_verify_results` VALUES (
    'chk_conversations_no_self_chat',
    'ERR_3819',
    CONCAT('ERR_', v_err_code),
    IF(v_err_code = 3819, 'PASS', 'FAIL')
  );

  -- 用例 13：conversations 跨业务对象互斥 CHECK（同时绑定商品和失物必须拦截）
  SET v_err_code = 0;
  INSERT INTO `conversations` (`product_id`, `lost_found_id`, `buyer_id`, `seller_id`)
  VALUES (v_tmp_prod_id, 201, 3, 2);
  INSERT INTO `_verify_results` VALUES (
    'chk_conversations_single_subject',
    'ERR_3819',
    CONCAT('ERR_', v_err_code),
    IF(v_err_code = 3819, 'PASS', 'FAIL')
  );

  -- 用例 14：conversations 同商品同买家唯一约束（重复创建必须拦截）
  INSERT INTO `conversations` (`product_id`, `buyer_id`, `seller_id`)
  VALUES (v_tmp_prod_id, 3, 2);
  SET v_tmp_conv_id = LAST_INSERT_ID();
  SET v_err_code = 0;
  INSERT INTO `conversations` (`product_id`, `buyer_id`, `seller_id`)
  VALUES (v_tmp_prod_id, 3, 2);
  INSERT INTO `_verify_results` VALUES (
    'uk_conversations_product_buyer_blocks_duplicate',
    'ERR_1062',
    CONCAT('ERR_', v_err_code),
    IF(v_err_code = 1062, 'PASS', 'FAIL')
  );

  -- 用例 15：messages 消息内容不可为空白 CHECK
  SET v_err_code = 0;
  INSERT INTO `messages` (`conversation_id`, `sender_id`, `content`)
  VALUES (v_tmp_conv_id, 3, '   ');
  INSERT INTO `_verify_results` VALUES (
    'chk_messages_content_blocks_blank',
    'ERR_3819',
    CONCAT('ERR_', v_err_code),
    IF(v_err_code = 3819, 'PASS', 'FAIL')
  );

  -- 用例 16：message_images 外键 ON DELETE CASCADE（删除消息时自动清理图片附件）
  INSERT INTO `messages` (`conversation_id`, `sender_id`, `content`)
  VALUES (v_tmp_conv_id, 3, '[图片]');
  SET v_tmp_msg_id = LAST_INSERT_ID();
  INSERT INTO `message_images` (`message_id`, `data`)
  VALUES (v_tmp_msg_id, 0xFFD8FFE0);
  DELETE FROM `messages` WHERE `id` = v_tmp_msg_id;
  SELECT COUNT(*) INTO v_img_left FROM `message_images` WHERE `message_id` = v_tmp_msg_id;
  INSERT INTO `_verify_results` VALUES (
    'fk_message_images_cascade_delete',
    'remaining=0',
    CONCAT('remaining=', v_img_left),
    IF(v_img_left = 0, 'PASS', 'FAIL')
  );
  ROLLBACK;

  SELECT * FROM `_verify_results`;
  DROP TEMPORARY TABLE IF EXISTS `_verify_results`;
END //
DELIMITER ;

CALL `_verify_campus_db_constraints`();
DROP PROCEDURE IF EXISTS `_verify_campus_db_constraints`;
