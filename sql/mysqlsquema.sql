
CREATE DATABASE online_retail;

USE online_retail;

CREATE TABLE Customers (
    CustomerID INT PRIMARY KEY
);

CREATE TABLE Countries (
    CountryID INT AUTO_INCREMENT PRIMARY KEY,
    Country VARCHAR(100) NOT NULL UNIQUE
);

CREATE TABLE Products (
    StockCode VARCHAR(20) PRIMARY KEY,
    Description VARCHAR(255)
);

CREATE TABLE Request (
    InvoiceNo VARCHAR(20) PRIMARY KEY,
    CustomerID INT NOT NULL,
    InvoiceDate DATETIME NOT NULL,
    CountryID INT NOT NULL,

    FOREIGN KEY (CustomerID)
        REFERENCES Customers(CustomerID),

    FOREIGN KEY (CountryID)
        REFERENCES Countries(CountryID)
);

CREATE TABLE `Order` (
    OrderID INT AUTO_INCREMENT PRIMARY KEY,
    InvoiceNo VARCHAR(20) NOT NULL,
    StockCode VARCHAR(20) NOT NULL,
    Quantity INT NOT NULL,
    UnitPrice DECIMAL(10,2) NOT NULL,

    FOREIGN KEY (InvoiceNo)
        REFERENCES Request(InvoiceNo),

    FOREIGN KEY (StockCode)
        REFERENCES Products(StockCode)
);
