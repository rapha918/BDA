# Document Model — MongoDB

## 1. Collections

The MongoDB model consists of three collections:

- `customers`: Stores customer information, including customer ID and name.
- `products`: Stores product information, including description and stock.
- `orders`: Stores order information, including customer details, country, date, invoice information and embedded order items.

## 2. Document Relationships

- **Customers – Orders:** Each order embeds the customer's ID and name. The `customer_id` allows the customer to be associated with the corresponding document in the `customers` collection.
- **Products – Orders:** Each embedded order item stores the product's stock code and description. The `stock_code` allows the product to be associated with the corresponding document in the `products` collection.
- **Orders – Items:** Order items are embedded within the `orders` document using an array.
- **Orders – Invoices:** Invoice information is embedded within the corresponding order, avoiding a separate collection for a one-to-one relationship.

## 3. Collection Structure

### Customers

```text
customers
 ├── _id: Integer
 └── name: String
```

### Products

```text
products
 ├── _id: String (stock_code)
 ├── description: String
 └── stock: Integer
```

### Orders

```text
orders
 ├── _id: String (order_id)
 ├── order_date: Date
 ├── canceled: Boolean
 ├── country: String
 ├── customer: Object
 │    ├── customer_id: Integer
 │    └── name: String
 ├── items: Array
 │    ├── stock_code: String
 │    ├── description: String
 │    ├── quantity: Integer
 │    └── unit_price: Decimal128
 ├── invoice: Object
 │    ├── code: String
 │    └── created_at: Date
 ├── total_items: Integer
 └── total_amount: Decimal128
```

## 4. Document Model Diagram

### Relational Schema — MySQL

```mermaid
erDiagram
    USERS ||--o{ ORDERS : "1 to N"
    COUNTRIES ||--o{ ORDERS : "1 to N"
    ORDERS ||--|{ ORDER_LINES : "1 to N"
    PRODUCTS ||--o{ ORDER_LINES : "1 to N"
    ORDERS ||--|| INVOICES : "1 to 1"

    USERS {
        int user_id PK
        string name
    }

    COUNTRIES {
        int country_id PK
        string name UK
    }

    ORDERS {
        int order_id PK
        int user_id FK
        int country_id FK
        datetime order_date
        boolean canceled
        decimal total_amount
        int total_items
    }

    ORDER_LINES {
        int line_id PK
        int order_id FK
        string stock_code FK
        int quantity
        decimal unit_price
    }

    PRODUCTS {
        string stock_code PK
        string description
        int stock
    }

    INVOICES {
        int order_id FK, UK
        string invoice_no PK
        datetime invoice_date
        decimal total_amount
    }