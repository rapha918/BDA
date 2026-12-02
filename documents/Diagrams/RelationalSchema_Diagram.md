### Relational Schema — MySQL

```mermaid
erDiagram
    USERS ||--o{ ORDERS : "1 to N"
    COUNTRIES ||--o{ ORDERS : "1 to N"
    ORDERS ||--|{ ORDER_LINES : "1 to N"
    PRODUCTS ||--o{ ORDER_LINES : "1 to N"
    ORDERS ||--|| INVOICES : "1 to 1"
    COUNTRIES ||--o{ LOCATIONS : "1 to N"
    LOCATIONS ||--o{ USERS : "1 to N"

    USERS {
        int user_id PK
        string name
        int location_id FK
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
        string product_id FK
        int quantity
        decimal unit_price
    }

    PRODUCTS {
        string product_id PK
        string description
        decimal current_price
        int stock
    }

    INVOICES {
        int order_id FK, UK
        string invoice_no PK
        datetime invoice_date
        decimal total_amount
    }

    LOCATIONS {
        int location_id PK
        string city
        decimal latitude
        decimal longitude
        int country_id FK
    }
```