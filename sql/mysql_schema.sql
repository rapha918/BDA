DROP DATABASE IF EXISTS online_retail;
CREATE DATABASE online_retail
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;
USE online_retail;


CREATE TABLE countries (
    country_id INT         NOT NULL AUTO_INCREMENT,
    name       VARCHAR(60) NOT NULL,
    CONSTRAINT pk_countries PRIMARY KEY (country_id),
    CONSTRAINT uq_countries_name UNIQUE (name)
) ENGINE=InnoDB;


CREATE TABLE locations (
    location_id INT           NOT NULL AUTO_INCREMENT,
    country_id  INT           NOT NULL,
    city        VARCHAR(100)  NOT NULL,
    latitude    DECIMAL(9,6)  NULL,
    longitude   DECIMAL(9,6)  NULL,
    coordinates POINT        NOT NULL SRID 0,
    CONSTRAINT pk_locations PRIMARY KEY (location_id),
    CONSTRAINT uq_locations_country_city UNIQUE (country_id, city),
    CONSTRAINT fk_locations_country FOREIGN KEY (country_id)
        REFERENCES countries (country_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT ck_locations_lat CHECK (latitude  IS NULL OR latitude  BETWEEN  -90 AND  90),
    CONSTRAINT ck_locations_lon CHECK (longitude IS NULL OR longitude BETWEEN -180 AND 180)
) ENGINE=InnoDB;

CREATE TRIGGER trg_locations_coordinates_insert
BEFORE INSERT ON locations
FOR EACH ROW
SET NEW.coordinates = POINT(COALESCE(NEW.longitude, 0), COALESCE(NEW.latitude, 0));

CREATE TRIGGER trg_locations_coordinates_update
BEFORE UPDATE ON locations
FOR EACH ROW
SET NEW.coordinates = POINT(COALESCE(NEW.longitude, 0), COALESCE(NEW.latitude, 0));


CREATE TABLE users (
    user_id     INT          NOT NULL,
    name        VARCHAR(100) NOT NULL,
    location_id INT          NOT NULL,
    CONSTRAINT pk_users PRIMARY KEY (user_id),
    CONSTRAINT fk_users_location FOREIGN KEY (location_id)
        REFERENCES locations (location_id)
        ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;


CREATE TABLE products (
    stock_code    VARCHAR(20)   NOT NULL,
    description   VARCHAR(255)  NOT NULL,
    current_price DECIMAL(10,2) NOT NULL,
    stock         INT           NOT NULL DEFAULT 0,
    CONSTRAINT pk_products PRIMARY KEY (stock_code),
    CONSTRAINT ck_products_price CHECK (current_price > 0),
    CONSTRAINT ck_products_stock CHECK (stock >= 0)
) ENGINE=InnoDB;


CREATE TABLE orders (
    order_id     INT           NOT NULL AUTO_INCREMENT,
    user_id      INT           NOT NULL,
    country_id   INT           NOT NULL,
    order_date   DATETIME      NOT NULL,
    canceled     BOOLEAN       NOT NULL DEFAULT FALSE,
    total_amount DECIMAL(12,2) NOT NULL,
    total_items  INT           NOT NULL,
    CONSTRAINT pk_orders PRIMARY KEY (order_id),
    CONSTRAINT fk_orders_user    FOREIGN KEY (user_id)
        REFERENCES users (user_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_orders_country FOREIGN KEY (country_id)
        REFERENCES countries (country_id)
        ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;


CREATE TABLE invoices (
    invoice_no   VARCHAR(20)   NOT NULL,
    order_id     INT           NOT NULL,
    invoice_date DATETIME      NOT NULL,
    total_amount DECIMAL(12,2) NOT NULL,
    CONSTRAINT pk_invoices PRIMARY KEY (invoice_no),
    CONSTRAINT uq_invoices_order UNIQUE (order_id),
    CONSTRAINT fk_invoices_order FOREIGN KEY (order_id)
        REFERENCES orders (order_id)
        ON UPDATE CASCADE ON DELETE CASCADE
) ENGINE=InnoDB;


CREATE TABLE order_lines (
    line_id    INT           NOT NULL AUTO_INCREMENT,
    order_id   INT           NOT NULL,
    stock_code VARCHAR(20)   NOT NULL,
    quantity   INT           NOT NULL,
    unit_price DECIMAL(10,2) NOT NULL,
    CONSTRAINT pk_order_lines PRIMARY KEY (line_id),
    CONSTRAINT fk_lines_order   FOREIGN KEY (order_id)
        REFERENCES orders (order_id)
        ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT fk_lines_product FOREIGN KEY (stock_code)
        REFERENCES products (stock_code)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT ck_lines_quantity CHECK (quantity <> 0),
    CONSTRAINT ck_lines_price    CHECK (unit_price > 0)
) ENGINE=InnoDB;
