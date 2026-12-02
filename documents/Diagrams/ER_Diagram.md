### ER diagram (Conceptual Diagram)

```mermaid
erDiagram
    USERS ||--o{ ORDERS : makes
    COUNTRIES ||--o{ ORDERS : associated_with
    ORDERS ||--|{ ORDER_LINES : contains
    PRODUCTS ||--o{ ORDER_LINES : referenced_by
    ORDERS ||--|| INVOICES : generates
    LOCATIONS ||--o{ USERS : identifies
    COUNTRIES ||--|{ LOCATIONS : contains
    

    USERS {
        string user_id PK
        string name
    }

    COUNTRIES {
        string country_id PK
        string name
    }

    ORDERS {
        string order_id PK
        datetime order_date
        boolean canceled
        decimal total_amount
        int total_items
    }

    ORDER_LINES {
        string line_id PK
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
        string invoice_no PK
        datetime invoice_date
        decimal total_amount
    }

    LOCATIONS {
        int location_id PK
        string city
        decimal latitude
        decimal longitude
    }
```
