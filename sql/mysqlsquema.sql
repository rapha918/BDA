-- Online Retail - Relational Schema


CREATE DATABASE IF NOT EXISTS online_retail;

USE online_retail;

-- drop tables 
DROP TABLE IF EXISTS invoice_lines;
DROP TABLE IF EXISTS invoices;
DROP TABLE IF EXISTS products;
DROP TABLE IF EXISTS customers;
DROP TABLE IF EXISTS countries;

-- countries ( country_id, name )
CREATE TABLE countries (
    country_id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(50) NOT NULL UNIQUE
);

-- customers ( customer_id )
CREATE TABLE customers (
    customer_id INT PRIMARY KEY
);

-- products ( stock_code, description, stock )
CREATE TABLE products (
    stock_code VARCHAR(12) PRIMARY KEY,
    description VARCHAR(255) NOT NULL,
    stock INT NOT NULL,

    CHECK (stock >= 0)
);

-- invoices ( invoice_no, customer_id -> customers, country_id -> countries, invoice_date )
CREATE TABLE invoices (
    invoice_no VARCHAR(10) PRIMARY KEY,
    customer_id INT NOT NULL,
    country_id INT NOT NULL,
    invoice_date DATETIME NOT NULL,

    FOREIGN KEY (customer_id)
        REFERENCES customers(customer_id),

    FOREIGN KEY (country_id)
        REFERENCES countries(country_id)
);

-- invoice_lines ( line_id, invoice_no -> invoices, stock_code -> products, quantity, unit_price )
CREATE TABLE invoice_lines (
    line_id INT AUTO_INCREMENT PRIMARY KEY,
    invoice_no VARCHAR(10) NOT NULL,
    stock_code VARCHAR(12) NOT NULL,
    quantity INT NOT NULL,
    unit_price DECIMAL(10,2) NOT NULL,

    FOREIGN KEY (invoice_no)
        REFERENCES invoices(invoice_no)
        ON DELETE CASCADE,

    FOREIGN KEY (stock_code)
        REFERENCES products(stock_code),

    CHECK (quantity > 0),
    CHECK (unit_price > 0)
);